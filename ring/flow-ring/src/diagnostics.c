#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include <flow_ring/battery_monitor.h>
#include <flow_ring/board_io.h>
#include <flow_ring/diagnostics.h>
#include <flow_ring/imu_sampler.h>

LOG_MODULE_REGISTER(diagnostics, LOG_LEVEL_INF);

static int64_t sensor_parts_to_micro(int32_t whole, int32_t micro)
{
	return ((int64_t)whole * 1000000LL) + micro;
}

void diagnostics_log_boot(void)
{
	LOG_INF("boot schema=%d firmware=%s build=development board=%s",
		FLOW_RING_DIAGNOSTIC_SCHEMA_VERSION, FLOW_RING_FIRMWARE_VERSION, CONFIG_BOARD);
}

void diagnostics_log_health(void)
{
	struct board_io_stats io_stats;
	struct imu_sampler_stats imu_stats;
	struct battery_reading battery;
	int battery_err;

	board_io_get_stats(&io_stats);
	imu_sampler_get_stats(&imu_stats);
	battery_err = battery_monitor_read(&battery);

	LOG_INF("health uptime_ms=%lld touch=%u presses=%u releases=%u imu_samples=%u "
		"imu_failures=%u imu_missed=%u ts_regressions=%u trigger_rearms=%u "
		"stall_recoveries=%u rearm_failures=%u latest_ts_us=%llu",
		k_uptime_get(), io_stats.button_pressed, io_stats.press_count,
		io_stats.release_count, imu_stats.sample_count, imu_stats.read_failures,
		imu_stats.missed_deadlines, imu_stats.timestamp_regressions,
		imu_stats.trigger_rearms, imu_stats.stall_recoveries,
		imu_stats.rearm_failures,
		imu_stats.latest.timestamp_us);

	LOG_INF("imu accel_umps2=%lld,%lld,%lld gyro_udps=%lld,%lld,%lld",
		sensor_parts_to_micro(imu_stats.latest.accel_x_mps2_whole,
				      imu_stats.latest.accel_x_mps2_micro),
		sensor_parts_to_micro(imu_stats.latest.accel_y_mps2_whole,
				      imu_stats.latest.accel_y_mps2_micro),
		sensor_parts_to_micro(imu_stats.latest.accel_z_mps2_whole,
				      imu_stats.latest.accel_z_mps2_micro),
		sensor_parts_to_micro(imu_stats.latest.gyro_x_dps_whole,
				      imu_stats.latest.gyro_x_dps_micro),
		sensor_parts_to_micro(imu_stats.latest.gyro_y_dps_whole,
				      imu_stats.latest.gyro_y_dps_micro),
		sensor_parts_to_micro(imu_stats.latest.gyro_z_dps_whole,
				      imu_stats.latest.gyro_z_dps_micro));

	if (battery_err == 0) {
		LOG_INF("battery raw=%d divider_mv=%d battery_mv=%d source=adc_ain7",
			battery.raw, battery.divider_mv, battery.battery_mv);
	} else {
		LOG_ERR("battery read failed err=%d", battery_err);
	}
}
