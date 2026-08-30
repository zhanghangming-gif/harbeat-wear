#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include <flow_ring/battery_monitor.h>

LOG_MODULE_REGISTER(battery_monitor, LOG_LEVEL_INF);

#define BATTERY_ADC_NODE DT_PATH(zephyr_user)
#define BATTERY_DIVIDER_RATIO 2

static const struct adc_dt_spec battery_adc =
	ADC_DT_SPEC_GET_BY_NAME(BATTERY_ADC_NODE, battery);
static K_MUTEX_DEFINE(stats_lock);
static struct battery_monitor_stats monitor_stats;

int battery_monitor_init(void)
{
	int err;

	if (!adc_is_ready_dt(&battery_adc)) {
		return -ENODEV;
	}

	err = adc_channel_setup_dt(&battery_adc);
	if (err != 0) {
		return err;
	}

	LOG_INF("ready device=%s channel=%u divider_ratio=%u", battery_adc.dev->name,
		battery_adc.channel_id, BATTERY_DIVIDER_RATIO);
	return 0;
}

int battery_monitor_read(struct battery_reading *reading)
{
	struct adc_sequence sequence = { 0 };
	int32_t millivolts;
	int16_t raw;
	int err;

	if (reading == NULL) {
		return -EINVAL;
	}

	err = adc_sequence_init_dt(&battery_adc, &sequence);
	if (err != 0) {
		k_mutex_lock(&stats_lock, K_FOREVER);
		monitor_stats.read_failures++;
		k_mutex_unlock(&stats_lock);
		return err;
	}
	sequence.buffer = &raw;
	sequence.buffer_size = sizeof(raw);

	err = adc_read_dt(&battery_adc, &sequence);
	if (err != 0) {
		k_mutex_lock(&stats_lock, K_FOREVER);
		monitor_stats.read_failures++;
		k_mutex_unlock(&stats_lock);
		return err;
	}

	millivolts = raw;
	err = adc_raw_to_millivolts_dt(&battery_adc, &millivolts);
	if (err != 0) {
		k_mutex_lock(&stats_lock, K_FOREVER);
		monitor_stats.read_failures++;
		k_mutex_unlock(&stats_lock);
		return err;
	}

	reading->raw = raw;
	reading->divider_mv = millivolts;
	reading->battery_mv = millivolts * BATTERY_DIVIDER_RATIO;

	k_mutex_lock(&stats_lock, K_FOREVER);
	monitor_stats.latest = *reading;
	monitor_stats.read_count++;
	k_mutex_unlock(&stats_lock);
	return 0;
}

void battery_monitor_get_stats(struct battery_monitor_stats *stats)
{
	if (stats == NULL) {
		return;
	}

	k_mutex_lock(&stats_lock, K_FOREVER);
	*stats = monitor_stats;
	k_mutex_unlock(&stats_lock);
}

uint8_t battery_monitor_percent(int32_t battery_mv)
{
	/* Provisional linear development-board estimate; replace with a measured discharge curve. */
	if (battery_mv <= 3300) {
		return 0U;
	}
	if (battery_mv >= 4200) {
		return 100U;
	}
	return (uint8_t)(((battery_mv - 3300) * 100) / 900);
}
