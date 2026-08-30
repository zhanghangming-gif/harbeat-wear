#include <errno.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include <flow_ring/gesture_engine.h>
#include <flow_ring/gesture_profile.h>

LOG_MODULE_REGISTER(gesture_engine, LOG_LEVEL_INF);

#define MAX_SAMPLES 256U
#define BASELINE_SAMPLES 8U

struct sample_stats {
	int64_t accel_peak[3];
	int64_t gyro_peak[3];
	int64_t gyro_angle_x_mdeg;
	int64_t linear_impact;
};

static struct imu_sample samples[MAX_SAMPLES];
static uint16_t sample_count;
static bool collecting;
static struct k_mutex lock;

static int64_t accel_value(const struct imu_sample *sample, int axis)
{
	switch (axis) {
	case 0:
		return (int64_t)sample->accel_x_mps2_whole * 1000000LL + sample->accel_x_mps2_micro;
	case 1:
		return (int64_t)sample->accel_y_mps2_whole * 1000000LL + sample->accel_y_mps2_micro;
	default:
		return (int64_t)sample->accel_z_mps2_whole * 1000000LL + sample->accel_z_mps2_micro;
	}
}

static int64_t gyro_value(const struct imu_sample *sample, int axis)
{
	switch (axis) {
	case 0:
		return (int64_t)sample->gyro_x_dps_whole * 1000000LL + sample->gyro_x_dps_micro;
	case 1:
		return (int64_t)sample->gyro_y_dps_whole * 1000000LL + sample->gyro_y_dps_micro;
	default:
		return (int64_t)sample->gyro_z_dps_whole * 1000000LL + sample->gyro_z_dps_micro;
	}
}

static int64_t abs64(int64_t value)
{
	return value < 0 ? -value : value;
}

static int64_t isqrt64(int64_t value)
{
	int64_t low = 0;
	int64_t high = 2000000000LL;
	while (low < high) {
		int64_t mid = low + (high - low + 1) / 2;
		if (mid <= value / mid) {
			low = mid;
		} else {
			high = mid - 1;
		}
	}
	return low;
}

static void compute_stats(struct sample_stats *stats)
{
	int64_t accel_base[3] = {0};
	int64_t gyro_base[3] = {0};
	uint16_t baseline = sample_count < BASELINE_SAMPLES ? sample_count : BASELINE_SAMPLES;

	for (uint16_t i = 0; i < baseline; i++) {
		for (int axis = 0; axis < 3; axis++) {
			accel_base[axis] += accel_value(&samples[i], axis);
			gyro_base[axis] += gyro_value(&samples[i], axis);
		}
	}
	for (int axis = 0; axis < 3; axis++) {
		accel_base[axis] /= baseline;
		gyro_base[axis] /= baseline;
	}

	for (uint16_t i = 0; i < sample_count; i++) {
		int64_t accel_delta[3];
		int64_t gyro_delta[3];
		int64_t linear_sq = 0;

		for (int axis = 0; axis < 3; axis++) {
			accel_delta[axis] = accel_value(&samples[i], axis) - accel_base[axis];
			gyro_delta[axis] = gyro_value(&samples[i], axis) - gyro_base[axis];
			if (abs64(accel_delta[axis]) > stats->accel_peak[axis]) {
				stats->accel_peak[axis] = abs64(accel_delta[axis]);
			}
			if (abs64(gyro_delta[axis]) > stats->gyro_peak[axis]) {
				stats->gyro_peak[axis] = abs64(gyro_delta[axis]);
			}
			linear_sq += accel_delta[axis] * accel_delta[axis];
		}
		/* sqrt is avoided; compare the squared impact to a squared threshold. */
		if (linear_sq > stats->linear_impact * stats->linear_impact) {
			stats->linear_impact = isqrt64(linear_sq);
		}

		if (i > 0U) {
			uint64_t dt_us = samples[i].timestamp_us - samples[i - 1U].timestamp_us;
			int64_t rate_udps = gyro_delta[0];
			stats->gyro_angle_x_mdeg += abs64(rate_udps) * (int64_t)dt_us / 1000000LL / 1000LL;
		}
	}
}

void gesture_engine_init(void)
{
	k_mutex_init(&lock);
	sample_count = 0U;
	collecting = false;
}

void gesture_engine_start(void)
{
	k_mutex_lock(&lock, K_FOREVER);
	sample_count = 0U;
	collecting = true;
	k_mutex_unlock(&lock);
}

void gesture_engine_push(const struct imu_sample *sample)
{
	if (sample == NULL) {
		return;
	}
	k_mutex_lock(&lock, K_FOREVER);
	if (collecting && sample_count < MAX_SAMPLES) {
		samples[sample_count++] = *sample;
	}
	k_mutex_unlock(&lock);
}

int gesture_engine_classify(enum ring_gesture *gesture, uint8_t *confidence_q8,
			    uint16_t *count)
{
	struct sample_stats stats = {0};
	int best = -1;
	int64_t best_score = 0;
	int64_t second_score = 0;

	if (gesture == NULL || confidence_q8 == NULL) {
		return -EINVAL;
	}
	k_mutex_lock(&lock, K_FOREVER);
	collecting = false;
	if (sample_count < FLOW_RING_GESTURE_MINIMUM_SAMPLES) {
		if (count != NULL) {
			*count = sample_count;
		}
		k_mutex_unlock(&lock);
		return -EAGAIN;
	}
	compute_stats(&stats);
	if (count != NULL) {
		*count = sample_count;
	}

	/* Scores are intentionally integer and inexpensive for the nRF54L15. */
	int64_t punch = stats.accel_peak[0] / 1000000LL * 40 + stats.accel_peak[0] / 100000LL;
	int64_t flick = stats.accel_peak[2] / 1000000LL * 35 + stats.gyro_peak[1] / 1000000LL * 2;
	int64_t swipe = stats.accel_peak[1] / 1000000LL * 45 - stats.accel_peak[0] / 1000000LL * 10;
	int64_t roll = stats.gyro_angle_x_mdeg / 1000LL * 8 - stats.linear_impact / 1000000LL * 2;
	int64_t scores[4] = {punch, flick, swipe, roll};
	for (int i = 0; i < 4; i++) {
		if (scores[i] > best_score) {
			second_score = best_score;
			best_score = scores[i];
			best = i;
		} else if (scores[i] > second_score) {
			second_score = scores[i];
		}
	}

	/* Require a meaningful motion and separation from the runner-up. */
	if (best < 0 || best_score < FLOW_RING_GESTURE_MINIMUM_SCORE ||
	    best_score - second_score < FLOW_RING_GESTURE_MINIMUM_MARGIN) {
		*confidence_q8 = 0U;
		k_mutex_unlock(&lock);
		return -ENODATA;
	}
	*gesture = (enum ring_gesture)best;
	int64_t confidence = (best_score - second_score) * 255LL / best_score;
	*confidence_q8 = (uint8_t)(confidence > 255 ? 255 : confidence);
	LOG_INF("classified gesture=%s confidence=%u samples=%u peaks=%lld,%lld,%lld gyro_x_angle_mdeg=%lld",
		ring_gesture_name(*gesture), *confidence_q8, sample_count,
		stats.accel_peak[0], stats.accel_peak[1], stats.accel_peak[2], stats.gyro_angle_x_mdeg);
	k_mutex_unlock(&lock);
	return 0;
}
