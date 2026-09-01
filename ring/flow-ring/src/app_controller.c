#include <errno.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/uart.h>

#include <flow_ring/app_controller.h>
#include <flow_ring/battery_monitor.h>
#include <flow_ring/board_io.h>
#include <flow_ring/haptic_driver.h>
#include <flow_ring/gesture_engine.h>
#include <flow_ring/gesture_profile.h>
#include <flow_ring/imu_sampler.h>
#include <flow_ring/ring_ble.h>
#include <flow_ring/usb_ack.h>

LOG_MODULE_REGISTER(app_controller, LOG_LEVEL_INF);

enum controller_event_type {
	CONTROLLER_TOUCH_ACTIVE,
	CONTROLLER_TOUCH_RELEASED,
	CONTROLLER_SIMULATED_GESTURE,
	CONTROLLER_GESTURE_TIMEOUT,
	CONTROLLER_ACK_TIMEOUT,
	CONTROLLER_BLE,
};

struct controller_event {
	enum controller_event_type type;
	struct ring_ble_event ble;
};

K_MSGQ_DEFINE(event_queue, sizeof(struct controller_event), 16, 4);
static struct app_state_context state_context;
static struct k_work_delayable gesture_timeout_work;
static struct k_work_delayable ack_timeout_work;
static struct k_work_delayable simulated_gesture_work;
static struct ring_gesture_event pending_event;
static const char *last_error;
static char last_error_buffer[sizeof(((struct ring_ack *)0)->error)];
static uint32_t usb_event_id;
static enum ring_gesture detected_gesture = RING_GESTURE_PUNCH_FORWARD;
static uint8_t detected_confidence = 255U;
static uint32_t gesture_release_cycle;
static uint32_t last_classify_us;
static char usb_rx_line[96];
static size_t usb_rx_len;
static atomic_t usb_ack_pending;
static struct usb_ack received_usb_ack;
static const struct device *usb_console = DEVICE_DT_GET(DT_CHOSEN(zephyr_console));
static void submit(const struct controller_event *event);

static void usb_uart_isr(const struct device *dev, void *user_data)
{
	unsigned char buffer[16];
	int length;
	ARG_UNUSED(user_data);
	if (!uart_irq_update(dev) || !uart_irq_rx_ready(dev)) {
		return;
	}
	length = uart_fifo_read(dev, buffer, sizeof(buffer));
	for (int i = 0; i < length; i++) {
		unsigned char ch = buffer[i];
		if (ch == '\n' || ch == '\r') {
			if (usb_rx_len > 0U) {
				usb_rx_line[usb_rx_len] = '\0';
				struct usb_ack parsed;
				if (usb_ack_parse(usb_rx_line, &parsed) == 0) {
					received_usb_ack = parsed;
					atomic_set(&usb_ack_pending, 1);
				}
				usb_rx_len = 0U;
			}
		} else if (usb_rx_len + 1U < sizeof(usb_rx_line)) {
			usb_rx_line[usb_rx_len++] = (char)ch;
		} else {
			usb_rx_len = 0U;
		}
	}
}

static void usb_poll_ack(void)
{
	if (!IS_ENABLED(CONFIG_FLOW_RING_USB_BRIDGE) || !device_is_ready(usb_console)) {
		return;
	}
	if (atomic_cas(&usb_ack_pending, 1, 0)) {
		if (received_usb_ack.event_id != pending_event.event_id) {
			LOG_WRN("USB_ACK ignored event_id=%u pending=%u",
				received_usb_ack.event_id, pending_event.event_id);
			return;
		}
		LOG_INF("USB_ACK status=%s event_id=%u via uart interrupt",
			received_usb_ack.accepted ? "accepted" : "rejected",
			received_usb_ack.event_id);
		struct controller_event ack = {
			.type = CONTROLLER_BLE,
			.ble.type = RING_BLE_EVENT_ACK,
			.ble.ack = {
				.event_id = received_usb_ack.event_id,
				.accepted = received_usb_ack.accepted,
			},
		};
		if (!received_usb_ack.accepted) {
			strncpy(ack.ble.ack.error, received_usb_ack.error,
				sizeof(ack.ble.ack.error) - 1U);
		}
		submit(&ack);
	}
}

static void submit(const struct controller_event *event)
{
	if (k_msgq_put(&event_queue, event, K_NO_WAIT) != 0) {
		LOG_ERR("event queue full type=%d", event->type);
	}
}

static void touch_changed(bool pressed)
{
	if (pressed) {
		gesture_engine_start();
		int err = imu_sampler_rearm_trigger();
		if (err != 0) {
			LOG_ERR("gesture trigger rearm failed err=%d", err);
		}
	} else if (!IS_ENABLED(CONFIG_FLOW_RING_GESTURE_SIMULATION)) {
		enum ring_gesture gesture;
		uint8_t confidence;
		uint16_t sample_count;
		uint32_t classify_started = k_cycle_get_32();

		gesture_release_cycle = board_io_last_release_cycle();
		if (gesture_engine_classify(&gesture, &confidence, &sample_count) == 0) {
			last_classify_us = k_cyc_to_us_floor32(k_cycle_get_32() - classify_started);
			detected_gesture = gesture;
			detected_confidence = confidence;
			LOG_INF("gesture result timing classify_us=%u release_to_result_us=%u",
				last_classify_us,
				k_cyc_to_us_floor32(k_cycle_get_32() - gesture_release_cycle));
			const struct controller_event detected = { .type = CONTROLLER_SIMULATED_GESTURE };
			submit(&detected);
		} else {
			last_classify_us = k_cyc_to_us_floor32(k_cycle_get_32() - classify_started);
			LOG_INF("gesture rejected samples=%u classify_us=%u release_to_result_us=%u",
				sample_count, last_classify_us,
				k_cyc_to_us_floor32(k_cycle_get_32() - gesture_release_cycle));
		}
	}
	const struct controller_event event = {
		.type = pressed ? CONTROLLER_TOUCH_ACTIVE : CONTROLLER_TOUCH_RELEASED,
	};

	submit(&event);
}

static void imu_sample_received(const struct imu_sample *sample)
{
	gesture_engine_push(sample);
}

static void ble_changed(const struct ring_ble_event *ble_event)
{
	struct controller_event event = {
		.type = CONTROLLER_BLE,
		.ble = *ble_event,
	};
	submit(&event);
}

static void gesture_timeout_handler(struct k_work *work)
{
	const struct controller_event event = { .type = CONTROLLER_GESTURE_TIMEOUT };
	ARG_UNUSED(work);
	submit(&event);
}

static void ack_timeout_handler(struct k_work *work)
{
	const struct controller_event event = { .type = CONTROLLER_ACK_TIMEOUT };
	ARG_UNUSED(work);
	submit(&event);
}

static void simulated_gesture_handler(struct k_work *work)
{
	const struct controller_event event = { .type = CONTROLLER_SIMULATED_GESTURE };
	ARG_UNUSED(work);
	submit(&event);
}

static uint8_t current_battery_pct(void)
{
	struct battery_monitor_stats stats;
	struct battery_reading reading;

	battery_monitor_get_stats(&stats);
	if (stats.read_count == 0U && battery_monitor_read(&reading) == 0) {
		return battery_monitor_percent(reading.battery_mv);
	}
	return battery_monitor_percent(stats.latest.battery_mv);
}

static void update_ble_status(void)
{
	struct imu_sampler_stats imu_stats;
	struct ring_status status;
	uint8_t battery_pct = current_battery_pct();

	imu_sampler_get_stats(&imu_stats);
	status.firmware_version = FLOW_RING_FIRMWARE_VERSION;
	status.gesture_profile_version = FLOW_RING_GESTURE_PROFILE_VERSION;
	status.battery_pct = battery_pct;
	status.state = app_state_name(state_context.state);
	status.last_error = last_error;
	status.dropped_samples = imu_stats.missed_deadlines;
	ring_ble_update_battery(battery_pct);
	ring_ble_update_status(&status);
}

static void apply_actions(uint32_t actions)
{
	int err;

	if ((actions & APP_ACTION_FEEDBACK_ARMED) != 0U) {
		haptic_driver_play(HAPTIC_FEEDBACK_ARMED);
	}
	if ((actions & APP_ACTION_FEEDBACK_SUCCESS) != 0U) {
		haptic_driver_play(HAPTIC_FEEDBACK_SUCCESS);
		last_error = NULL;
	}
	if ((actions & APP_ACTION_FEEDBACK_UNKNOWN) != 0U) {
		haptic_driver_play(HAPTIC_FEEDBACK_UNKNOWN);
		last_error = "gesture_unknown";
	}
	if ((actions & APP_ACTION_FEEDBACK_FAILURE) != 0U) {
		haptic_driver_play(HAPTIC_FEEDBACK_FAILURE);
		if (last_error == NULL) {
			last_error = "not_ready";
		}
	}
	if ((actions & APP_ACTION_START_GESTURE_TIMER) != 0U) {
		(void)k_work_reschedule(&gesture_timeout_work, K_MSEC(1200));
		if (IS_ENABLED(CONFIG_FLOW_RING_GESTURE_SIMULATION)) {
			(void)k_work_reschedule(&simulated_gesture_work, K_MSEC(300));
		}
	}
	if ((actions & APP_ACTION_CANCEL_GESTURE_TIMER) != 0U) {
		(void)k_work_cancel_delayable(&gesture_timeout_work);
		(void)k_work_cancel_delayable(&simulated_gesture_work);
	}
	if ((actions & APP_ACTION_SEND_EVENT) != 0U) {
		if (IS_ENABLED(CONFIG_FLOW_RING_USB_BRIDGE)) {
			memset(&pending_event, 0, sizeof(pending_event));
			strcpy(pending_event.boot_id, ring_ble_boot_id());
			pending_event.event_id = ++usb_event_id;
			pending_event.gesture = detected_gesture;
			pending_event.battery_pct = current_battery_pct();
			pending_event.confidence_q8 = detected_confidence;
			LOG_INF("USB_EVENT kind=gesture_event boot_id=%s gesture=%s event_id=%u confidence_q8=%u battery_pct=%u gesture_profile_version=%u",
				pending_event.boot_id, ring_gesture_name(pending_event.gesture),
				pending_event.event_id, pending_event.confidence_q8,
				pending_event.battery_pct, FLOW_RING_GESTURE_PROFILE_VERSION);
			err = 0;
		} else {
			err = ring_ble_send_gesture(detected_gesture, detected_confidence,
						    current_battery_pct(), &pending_event);
		}
		if (err != 0) {
			const struct controller_event failed = {
				.type = CONTROLLER_BLE,
				.ble.type = RING_BLE_EVENT_INDICATION_FAILED,
			};
			last_error = "indication_send";
			submit(&failed);
		} else {
			LOG_INF("simulated gesture sent boot_id=%s event_id=%u",
				pending_event.boot_id, pending_event.event_id);
			if (!IS_ENABLED(CONFIG_FLOW_RING_GESTURE_SIMULATION)) {
				LOG_INF("gesture send timing classify_us=%u release_to_indication_us=%u",
					last_classify_us,
					k_cyc_to_us_floor32(k_cycle_get_32() - gesture_release_cycle));
			}
		}
	}
	if ((actions & APP_ACTION_RETRY_EVENT) != 0U) {
		if (ring_ble_retry_pending() != 0) {
			const struct controller_event failed = {
				.type = CONTROLLER_BLE,
				.ble.type = RING_BLE_EVENT_INDICATION_FAILED,
			};
			submit(&failed);
		}
	}
	if ((actions & APP_ACTION_START_ACK_TIMER) != 0U) {
		/* The USB CDC bridge can deliver the host ACK several hundred ms late.
		 * Keep the tighter timeout for the production BLE transport. */
		const uint32_t ack_timeout_ms = IS_ENABLED(CONFIG_FLOW_RING_USB_BRIDGE) ?
			1500U : 500U;
		(void)k_work_reschedule(&ack_timeout_work, K_MSEC(ack_timeout_ms));
	}
	if ((actions & APP_ACTION_CANCEL_ACK_TIMER) != 0U) {
		(void)k_work_cancel_delayable(&ack_timeout_work);
	}
	if ((actions & APP_ACTION_CLEAR_PENDING) != 0U) {
		ring_ble_clear_pending();
		memset(&pending_event, 0, sizeof(pending_event));
	}
	update_ble_status();
}

static void handle_event(const struct controller_event *controller_event)
{
	struct app_state_event event = { 0 };
	uint32_t actions;

	switch (controller_event->type) {
	case CONTROLLER_TOUCH_ACTIVE:
		event.type = APP_STATE_EVENT_TOUCH_ACTIVE;
		event.ble_ready = ring_ble_is_ready() ||
			IS_ENABLED(CONFIG_FLOW_RING_USB_BRIDGE);
		break;
	case CONTROLLER_TOUCH_RELEASED:
		event.type = APP_STATE_EVENT_TOUCH_RELEASED;
		break;
	case CONTROLLER_SIMULATED_GESTURE:
		event.type = APP_STATE_EVENT_GESTURE_DETECTED;
		break;
	case CONTROLLER_GESTURE_TIMEOUT:
		event.type = APP_STATE_EVENT_GESTURE_TIMEOUT;
		break;
	case CONTROLLER_ACK_TIMEOUT:
		last_error = "ack_timeout";
		event.type = APP_STATE_EVENT_ACK_TIMEOUT;
		break;
	case CONTROLLER_BLE:
		switch (controller_event->ble.type) {
		case RING_BLE_EVENT_DISCONNECTED:
			last_error = "disconnected";
			event.type = APP_STATE_EVENT_BLE_DISCONNECTED;
			break;
		case RING_BLE_EVENT_INDICATION_FAILED:
			event.type = APP_STATE_EVENT_INDICATION_FAILED;
			break;
		case RING_BLE_EVENT_ACK:
			if (controller_event->ble.ack.error[0] == '\0') {
				last_error = NULL;
			} else {
				strncpy(last_error_buffer, controller_event->ble.ack.error,
					sizeof(last_error_buffer) - 1U);
				last_error_buffer[sizeof(last_error_buffer) - 1U] = '\0';
				last_error = last_error_buffer;
			}
			event.type = controller_event->ble.ack.accepted ?
				     APP_STATE_EVENT_ACK_ACCEPTED : APP_STATE_EVENT_ACK_REJECTED;
			break;
		case RING_BLE_EVENT_CONNECTED:
		case RING_BLE_EVENT_INDICATION_CONFIRMED:
		default:
			update_ble_status();
			return;
		}
		break;
	default:
		return;
	}

	actions = app_state_handle(&state_context, &event);
	LOG_INF("state=%s event=%d actions=0x%03x", app_state_name(state_context.state),
		event.type, actions);
	apply_actions(actions);
}

int app_controller_init(void)
{
	int err;

	app_state_init(&state_context);
	gesture_engine_init();
	imu_sampler_set_sample_handler(imu_sample_received);
	if (IS_ENABLED(CONFIG_FLOW_RING_USB_BRIDGE) && device_is_ready(usb_console)) {
		uart_irq_callback_user_data_set(usb_console, usb_uart_isr, NULL);
		uart_irq_rx_enable(usb_console);
	}
	k_work_init_delayable(&gesture_timeout_work, gesture_timeout_handler);
	k_work_init_delayable(&ack_timeout_work, ack_timeout_handler);
	k_work_init_delayable(&simulated_gesture_work, simulated_gesture_handler);
	err = haptic_driver_init();
	if (err != 0) {
		return err;
	}
	board_io_set_touch_handler(touch_changed);
	LOG_INF("initializing ring BLE");
	err = ring_ble_init(ble_changed);
	if (err != 0) {
		return err;
	}
	LOG_INF("ring BLE initialized");
	update_ble_status();
	LOG_INF("ready state=idle gesture_simulation=%u device=%s",
		IS_ENABLED(CONFIG_FLOW_RING_GESTURE_SIMULATION), ring_ble_device_name());
	return 0;
}

void app_controller_process(k_timeout_t timeout)
{
	struct controller_event event;
	usb_poll_ack();

	if (k_msgq_get(&event_queue, &event, timeout) == 0) {
		handle_event(&event);
	}
}

enum app_state_id app_controller_state(void)
{
	return state_context.state;
}
