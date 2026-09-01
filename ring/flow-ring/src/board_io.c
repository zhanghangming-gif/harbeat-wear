#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/atomic.h>

#include <flow_ring/board_io.h>

LOG_MODULE_REGISTER(board_io, LOG_LEVEL_INF);

#define BUTTON_NODE DT_ALIAS(sw0)
#define LED_NODE DT_ALIAS(led0)
#define TOUCH_PRESS_DEBOUNCE_MS 40U
#define TOUCH_RELEASE_CLASSIFY_DEBOUNCE_MS 15U
#define TOUCH_RELEASE_REARM_MS 150U

static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(BUTTON_NODE, gpios);
static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(LED_NODE, gpios);
static struct gpio_callback button_callback;
static struct k_work_delayable button_debounce_work;
static struct k_work_delayable release_rearm_work;
static struct k_work_delayable led_off_work;
static atomic_t stable_pressed;
static atomic_t release_rearm_blocked;
static atomic_t last_release_cycle;
static atomic_t press_count;
static atomic_t release_count;
static board_io_touch_handler_t touch_handler;

static void release_rearm_handler(struct k_work *work)
{
	int pressed;

	ARG_UNUSED(work);
	pressed = gpio_pin_get_dt(&button);
	if (pressed < 0) {
		LOG_ERR("button rearm read failed err=%d", pressed);
		(void)k_work_reschedule(&release_rearm_work, K_MSEC(TOUCH_RELEASE_REARM_MS));
		return;
	}

	atomic_clear(&release_rearm_blocked);
	if (pressed != 0 && atomic_get(&stable_pressed) == 0) {
		/* A new touch may start during the 150 ms release lockout. If it is
		 * still held when rearming becomes legal, debounce it from here so the
		 * user does not need to release and press again. */
		(void)k_work_reschedule(&button_debounce_work,
					K_MSEC(TOUCH_PRESS_DEBOUNCE_MS));
	}
}

static void led_off_handler(struct k_work *work)
{
	ARG_UNUSED(work);
	(void)gpio_pin_set_dt(&led, 0);
}

void board_io_led_pulse(uint32_t duration_ms)
{
	if (duration_ms == 0U) {
		return;
	}

	(void)gpio_pin_set_dt(&led, 1);
	(void)k_work_reschedule(&led_off_work, K_MSEC(duration_ms));
}

void board_io_led_set(bool enabled)
{
	(void)gpio_pin_set_dt(&led, enabled ? 1 : 0);
}

static void button_debounce_handler(struct k_work *work)
{
	int pressed;

	ARG_UNUSED(work);
	pressed = gpio_pin_get_dt(&button);
	if (pressed < 0) {
		LOG_ERR("button read failed err=%d", pressed);
		return;
	}

	if ((pressed != 0) == (atomic_get(&stable_pressed) != 0)) {
		return;
	}

	atomic_set(&stable_pressed, pressed != 0);
	if (pressed != 0) {
		uint32_t count = (uint32_t)atomic_inc(&press_count) + 1U;

		LOG_INF("touch active source=user_button count=%u debounce_ms=%u", count,
			TOUCH_PRESS_DEBOUNCE_MS);
		board_io_led_pulse(80U);
	} else {
		uint32_t count = (uint32_t)atomic_inc(&release_count) + 1U;

		LOG_INF("touch released source=user_button count=%u classify_debounce_ms=%u rearm_ms=%u",
			count, TOUCH_RELEASE_CLASSIFY_DEBOUNCE_MS, TOUCH_RELEASE_REARM_MS);
	}

	if (touch_handler != NULL) {
		touch_handler(pressed != 0);
	}
}

void board_io_set_touch_handler(board_io_touch_handler_t handler)
{
	touch_handler = handler;
}

static void button_isr(const struct device *port, struct gpio_callback *callback,
		       gpio_port_pins_t pins)
{
	int pressed;

	ARG_UNUSED(port);
	ARG_UNUSED(callback);
	ARG_UNUSED(pins);

	pressed = gpio_pin_get_dt(&button);
	if (pressed >= 0) {
		if (pressed == 0) {
			atomic_set(&last_release_cycle, (atomic_val_t)k_cycle_get_32());
			atomic_set(&release_rearm_blocked, 1);
			(void)k_work_reschedule(&release_rearm_work,
						K_MSEC(TOUCH_RELEASE_REARM_MS));
			(void)k_work_reschedule(&button_debounce_work,
						K_MSEC(TOUCH_RELEASE_CLASSIFY_DEBOUNCE_MS));
		} else if (atomic_get(&release_rearm_blocked) == 0) {
			(void)k_work_reschedule(&button_debounce_work,
						K_MSEC(TOUCH_PRESS_DEBOUNCE_MS));
		}
	}
}

int board_io_init(void)
{
	int err;

	if (!gpio_is_ready_dt(&button) || !gpio_is_ready_dt(&led)) {
		return -ENODEV;
	}

	k_work_init_delayable(&button_debounce_work, button_debounce_handler);
	k_work_init_delayable(&release_rearm_work, release_rearm_handler);
	k_work_init_delayable(&led_off_work, led_off_handler);

	err = gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE);
	if (err != 0) {
		return err;
	}

	err = gpio_pin_configure_dt(&button, GPIO_INPUT);
	if (err != 0) {
		return err;
	}

	gpio_init_callback(&button_callback, button_isr, BIT(button.pin));
	err = gpio_add_callback(button.port, &button_callback);
	if (err != 0) {
		return err;
	}

	err = gpio_pin_interrupt_configure_dt(&button, GPIO_INT_EDGE_BOTH);
	if (err != 0) {
		return err;
	}

	atomic_set(&stable_pressed, gpio_pin_get_dt(&button) > 0);
	atomic_clear(&release_rearm_blocked);
	atomic_clear(&last_release_cycle);
	LOG_INF("ready button=%s pin=%u led=%s pin=%u", button.port->name, button.pin,
		led.port->name, led.pin);
	return 0;
}

uint32_t board_io_last_release_cycle(void)
{
	return (uint32_t)atomic_get(&last_release_cycle);
}

void board_io_get_stats(struct board_io_stats *stats)
{
	if (stats == NULL) {
		return;
	}

	stats->button_pressed = atomic_get(&stable_pressed) != 0;
	stats->press_count = (uint32_t)atomic_get(&press_count);
	stats->release_count = (uint32_t)atomic_get(&release_count);
}
