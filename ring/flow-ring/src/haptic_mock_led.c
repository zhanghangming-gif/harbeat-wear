#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include <flow_ring/board_io.h>
#include <flow_ring/haptic_driver.h>

LOG_MODULE_REGISTER(haptic_mock_led, LOG_LEVEL_INF);

static struct k_work_delayable pattern_work;
static uint8_t transitions_remaining;
static uint16_t on_ms;
static uint16_t off_ms;
static bool led_on;

static void pattern_handler(struct k_work *work)
{
	ARG_UNUSED(work);
	if (transitions_remaining == 0U) {
		board_io_led_set(false);
		return;
	}

	led_on = !led_on;
	board_io_led_set(led_on);
	transitions_remaining--;
	(void)k_work_reschedule(&pattern_work, K_MSEC(led_on ? on_ms : off_ms));
}

int haptic_driver_init(void)
{
	k_work_init_delayable(&pattern_work, pattern_handler);
	return 0;
}

void haptic_driver_play(enum haptic_feedback feedback)
{
	uint8_t pulses;

	switch (feedback) {
	case HAPTIC_FEEDBACK_ARMED:
		pulses = 1U;
		on_ms = 40U;
		off_ms = 40U;
		break;
	case HAPTIC_FEEDBACK_SUCCESS:
		pulses = 1U;
		on_ms = 150U;
		off_ms = 50U;
		break;
	case HAPTIC_FEEDBACK_UNKNOWN:
		pulses = 2U;
		on_ms = 50U;
		off_ms = 70U;
		break;
	case HAPTIC_FEEDBACK_FAILURE:
	default:
		pulses = 3U;
		on_ms = 40U;
		off_ms = 45U;
		break;
	}

	(void)k_work_cancel_delayable(&pattern_work);
	led_on = false;
	board_io_led_set(false);
	transitions_remaining = pulses * 2U;
	LOG_INF("feedback=%d pulses=%u", feedback, pulses);
	(void)k_work_reschedule(&pattern_work, K_NO_WAIT);
}
