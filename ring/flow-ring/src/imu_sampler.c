#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/atomic.h>

#include <flow_ring/imu_sampler.h>

LOG_MODULE_REGISTER(imu_sampler, LOG_LEVEL_INF);

#define IMU_NODE DT_ALIAS(imu0)
#define IMU_SAMPLE_RATE_HZ 208U
#define IMU_THREAD_STACK_SIZE \
	COND_CODE_1(CONFIG_FLOW_RING_RAW_IMU_CAPTURE, (4096), (2048))
#define IMU_THREAD_PRIORITY 5

static const struct device *const imu = DEVICE_DT_GET(IMU_NODE);
static K_THREAD_STACK_DEFINE(imu_thread_stack, IMU_THREAD_STACK_SIZE);
static struct k_thread imu_thread_data;
static K_SEM_DEFINE(sample_sem, 0, 1);
static K_MUTEX_DEFINE(stats_lock);
static struct imu_sampler_stats sampler_stats;
static atomic_t missed_deadlines;
static imu_sample_handler_t sample_handler;
static const struct sensor_trigger data_ready_trigger = {
	.type = SENSOR_TRIG_DATA_READY,
	.chan = SENSOR_CHAN_ACCEL_XYZ,
};

static void imu_data_ready_handler(const struct device *dev,
				   const struct sensor_trigger *trigger)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(trigger);
	if (k_sem_count_get(&sample_sem) != 0U) {
		atomic_inc(&missed_deadlines);
	}
	k_sem_give(&sample_sem);
}

static void copy_sensor_value(int32_t *whole, int32_t *micro,
			      const struct sensor_value *value)
{
	*whole = value->val1;
	*micro = value->val2;
}

static void imu_thread(void *arg1, void *arg2, void *arg3)
{
	uint64_t previous_timestamp_us = 0U;

	ARG_UNUSED(arg1);
	ARG_UNUSED(arg2);
	ARG_UNUSED(arg3);

	while (true) {
		struct sensor_value accel[3];
		struct sensor_value gyro[3];
		struct imu_sample sample;
		int err;

		k_sem_take(&sample_sem, K_FOREVER);
		sample.timestamp_us = k_ticks_to_us_floor64(k_uptime_ticks());

		err = sensor_sample_fetch(imu);
		if (err == 0) {
			err = sensor_channel_get(imu, SENSOR_CHAN_ACCEL_XYZ, accel);
		}
		if (err == 0) {
			err = sensor_channel_get(imu, SENSOR_CHAN_GYRO_XYZ, gyro);
		}

		k_mutex_lock(&stats_lock, K_FOREVER);
		if (err != 0) {
			sampler_stats.read_failures++;
			k_mutex_unlock(&stats_lock);
			continue;
		}

		copy_sensor_value(&sample.accel_x_mps2_whole, &sample.accel_x_mps2_micro,
				  &accel[0]);
		copy_sensor_value(&sample.accel_y_mps2_whole, &sample.accel_y_mps2_micro,
				  &accel[1]);
		copy_sensor_value(&sample.accel_z_mps2_whole, &sample.accel_z_mps2_micro,
				  &accel[2]);
		copy_sensor_value(&sample.gyro_x_dps_whole, &sample.gyro_x_dps_micro, &gyro[0]);
		copy_sensor_value(&sample.gyro_y_dps_whole, &sample.gyro_y_dps_micro, &gyro[1]);
		copy_sensor_value(&sample.gyro_z_dps_whole, &sample.gyro_z_dps_micro, &gyro[2]);

		if (sample.timestamp_us <= previous_timestamp_us) {
			sampler_stats.timestamp_regressions++;
		}
		previous_timestamp_us = sample.timestamp_us;
		sampler_stats.latest = sample;
		sampler_stats.sample_count++;
		k_mutex_unlock(&stats_lock);

		if (sample_handler != NULL) {
			sample_handler(&sample);
		}
	}
}

int imu_sampler_init(void)
{
	struct sensor_value odr = {
		.val1 = IMU_SAMPLE_RATE_HZ,
		.val2 = 0,
	};
	int err;

	if (!device_is_ready(imu)) {
		return -ENODEV;
	}

	err = sensor_attr_set(imu, SENSOR_CHAN_ACCEL_XYZ,
			      SENSOR_ATTR_SAMPLING_FREQUENCY, &odr);
	if (err != 0) {
		return err;
	}

	err = sensor_attr_set(imu, SENSOR_CHAN_GYRO_XYZ,
			      SENSOR_ATTR_SAMPLING_FREQUENCY, &odr);
	if (err != 0) {
		return err;
	}

	k_thread_create(&imu_thread_data, imu_thread_stack,
			K_THREAD_STACK_SIZEOF(imu_thread_stack), imu_thread,
			NULL, NULL, NULL, IMU_THREAD_PRIORITY, 0, K_NO_WAIT);
	k_thread_name_set(&imu_thread_data, "imu_sampler");

	err = sensor_trigger_set(imu, &data_ready_trigger, imu_data_ready_handler);
	if (err != 0) {
		k_thread_abort(&imu_thread_data);
		return err;
	}

	LOG_INF("ready device=%s odr_hz=%u trigger=data_ready", imu->name,
		IMU_SAMPLE_RATE_HZ);
	return 0;
}

int imu_sampler_rearm_trigger(void)
{
	k_sem_reset(&sample_sem);
	return sensor_trigger_set(imu, &data_ready_trigger, imu_data_ready_handler);
}

void imu_sampler_set_sample_handler(imu_sample_handler_t handler)
{
	sample_handler = handler;
}

void imu_sampler_get_stats(struct imu_sampler_stats *stats)
{
	if (stats == NULL) {
		return;
	}

	k_mutex_lock(&stats_lock, K_FOREVER);
	*stats = sampler_stats;
	stats->missed_deadlines = (uint32_t)atomic_get(&missed_deadlines);
	k_mutex_unlock(&stats_lock);
}
