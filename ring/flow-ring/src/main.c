#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include <flow_ring/battery_monitor.h>
#include <flow_ring/app_controller.h>
#include <flow_ring/board_io.h>
#include <flow_ring/diagnostics.h>
#include <flow_ring/imu_sampler.h>
#include <flow_ring/raw_imu_capture.h>
#include <flow_ring/ring_nfc.h>

LOG_MODULE_REGISTER(flow_ring, LOG_LEVEL_INF);

#if defined(CONFIG_FLOW_RING_RAW_IMU_CAPTURE)
static void raw_capture_touch_changed(bool pressed)
{
	if (pressed) {
		raw_imu_capture_start();
	} else {
		raw_imu_capture_stop_and_dump();
	}
}
#endif

int main(void)
{
	int err;

	diagnostics_log_boot();

	err = board_io_init();
	if (err != 0) {
		LOG_ERR("Gate 1A failed: board IO init err=%d", err);
		return err;
	}

	err = battery_monitor_init();
	if (err != 0) {
		LOG_ERR("Gate 1A failed: battery ADC init err=%d", err);
		return err;
	}

	if (IS_ENABLED(CONFIG_FLOW_RING_NFC)) {
		err = ring_nfc_init();
		if (err != 0) {
			LOG_ERR("NFC identity unavailable: err=%d", err);
		} else {
			LOG_INF("NFC identity ready: ring_id=%s", ring_nfc_business_id());
		}
	}

	if (IS_ENABLED(CONFIG_FLOW_RING_RAW_IMU_CAPTURE)) {
		err = raw_imu_capture_init();
		if (err != 0) {
			LOG_ERR("Gate 2 failed: raw IMU capture init err=%d", err);
			return err;
		}
	}

	/* Gate 3 simulation exercises the button/BLE transport and does not need IMU. */
	if (IS_ENABLED(CONFIG_FLOW_RING_GESTURE_SIMULATION)) {
		LOG_INF("Gate 3 simulation: skipping IMU init");
	} else {
		LOG_INF("initializing IMU sampler");
		err = imu_sampler_init();
		if (err != 0) {
			LOG_ERR("Gate 1A failed: IMU init err=%d", err);
			return err;
		}
		LOG_INF("IMU sampler initialized");
	}

#if defined(CONFIG_FLOW_RING_RAW_IMU_CAPTURE)
	board_io_set_touch_handler(raw_capture_touch_changed);
	board_io_led_pulse(200U);
	LOG_INF("Gate 2 running: raw_imu=1 ring_ble=off simulation=0");

	int64_t next_capture_health_ms = k_uptime_get() + 5000;
	while (true) {
		k_sleep(K_MSEC(250));
		if (k_uptime_get() >= next_capture_health_ms) {
			diagnostics_log_health();
			next_capture_health_ms += 5000;
		}
	}
#endif

	LOG_INF("initializing app controller");
	err = app_controller_init();
	if (err != 0) {
		LOG_ERR("Gate 1B failed: app controller init err=%d", err);
		return err;
	}
	LOG_INF("app controller initialized");

	board_io_led_pulse(200U);
	LOG_INF("Gate 1B running: state_machine=on ring_ble=v1 simulation=%u",
		IS_ENABLED(CONFIG_FLOW_RING_GESTURE_SIMULATION));

	int64_t next_health_ms = k_uptime_get() + 5000;
	while (true) {
		app_controller_process(K_MSEC(250));
		if (k_uptime_get() >= next_health_ms) {
			diagnostics_log_health();
			next_health_ms += 5000;
		}
	}
	return 0;
}
