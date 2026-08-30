#ifndef FLOW_RING_IMU_SAMPLER_H_
#define FLOW_RING_IMU_SAMPLER_H_

#include <stdint.h>

struct imu_sample {
	uint64_t timestamp_us;
	int32_t accel_x_mps2_whole;
	int32_t accel_x_mps2_micro;
	int32_t accel_y_mps2_whole;
	int32_t accel_y_mps2_micro;
	int32_t accel_z_mps2_whole;
	int32_t accel_z_mps2_micro;
	int32_t gyro_x_dps_whole;
	int32_t gyro_x_dps_micro;
	int32_t gyro_y_dps_whole;
	int32_t gyro_y_dps_micro;
	int32_t gyro_z_dps_whole;
	int32_t gyro_z_dps_micro;
};

struct imu_sampler_stats {
	uint32_t sample_count;
	uint32_t read_failures;
	uint32_t missed_deadlines;
	uint32_t timestamp_regressions;
	uint32_t trigger_rearms;
	uint32_t stall_recoveries;
	uint32_t rearm_failures;
	struct imu_sample latest;
};

typedef void (*imu_sample_handler_t)(const struct imu_sample *sample);

int imu_sampler_init(void);
int imu_sampler_rearm_trigger(void);
void imu_sampler_set_sample_handler(imu_sample_handler_t handler);
void imu_sampler_get_stats(struct imu_sampler_stats *stats);

#endif /* FLOW_RING_IMU_SAMPLER_H_ */
