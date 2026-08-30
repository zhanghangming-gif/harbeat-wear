#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/printk.h>

#include <flow_ring/imu_sampler.h>
#include <flow_ring/raw_imu_capture.h>

LOG_MODULE_REGISTER(raw_imu_capture, LOG_LEVEL_INF);

#define RAW_CAPTURE_SCHEMA_VERSION 1U
#define RAW_CAPTURE_SAMPLE_RATE_HZ 208U
#define RAW_CAPTURE_MAX_SAMPLES 256U
static struct imu_sample frames[RAW_CAPTURE_MAX_SAMPLES];
static atomic_t capturing;
static uint16_t frame_count;
static uint32_t truncated_samples;
static uint32_t capture_id;
static atomic_t handler_calls;

static void capture_sample(const struct imu_sample *sample)
{
	atomic_inc(&handler_calls);
	if (atomic_get(&capturing) == 0) {
		return;
	}
	if (frame_count >= RAW_CAPTURE_MAX_SAMPLES) {
		truncated_samples++;
		return;
	}

	frames[frame_count++] = *sample;
}

int raw_imu_capture_init(void)
{
	imu_sampler_set_sample_handler(capture_sample);
	LOG_INF("ready schema=%u max_samples=%u sample_rate_hz=%u",
		RAW_CAPTURE_SCHEMA_VERSION, RAW_CAPTURE_MAX_SAMPLES,
		RAW_CAPTURE_SAMPLE_RATE_HZ);
	return 0;
}

void raw_imu_capture_start(void)
{
	int err;

	frame_count = 0U;
	truncated_samples = 0U;
	capture_id++;
	atomic_set(&capturing, 1);
	err = imu_sampler_rearm_trigger();
	if (err != 0) {
		atomic_clear(&capturing);
		LOG_ERR("capture trigger rearm failed err=%d", err);
		return;
	}
	LOG_INF("capture start id=%u", capture_id);
}

void raw_imu_capture_stop_and_dump(void)
{
	uint16_t count;
	uint32_t dropped;
	uint32_t id;
	uint32_t calls;

	if (!atomic_cas(&capturing, 1, 0)) {
		return;
	}
	count = frame_count;
	dropped = truncated_samples;
	id = capture_id;
	calls = (uint32_t)atomic_get(&handler_calls);

	printk("FLOW_RAW_BEGIN,%u,%u,%u,%u\n", RAW_CAPTURE_SCHEMA_VERSION, id,
	       count, RAW_CAPTURE_SAMPLE_RATE_HZ);
	for (uint16_t index = 0U; index < count; index++) {
		const struct imu_sample *frame = &frames[index];

		printk("FLOW_RAW_NATIVE,%llu,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,1\n",
		       (unsigned long long)frame->timestamp_us,
		       frame->accel_x_mps2_whole, frame->accel_x_mps2_micro,
		       frame->accel_y_mps2_whole, frame->accel_y_mps2_micro,
		       frame->accel_z_mps2_whole, frame->accel_z_mps2_micro,
		       frame->gyro_x_dps_whole, frame->gyro_x_dps_micro,
		       frame->gyro_y_dps_whole, frame->gyro_y_dps_micro,
		       frame->gyro_z_dps_whole, frame->gyro_z_dps_micro);
		k_sleep(K_MSEC(10));
	}
	printk("FLOW_RAW_END,%u,%u,%u\n", id, count, dropped);
	LOG_INF("capture dumped id=%u samples=%u truncated=%u handler_calls=%u",
		id, count, dropped, calls);
}
