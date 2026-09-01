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
#define UNKNOWN_LABEL 4U

struct sample_stats {
	int64_t accel_peak[3];
	int64_t accel_pos_peak[3];
	int64_t accel_energy[3];
	int64_t gyro_peak[3];
	int64_t gyro_angle[3];
	int64_t gyro_signed_angle[3];
	int64_t accel_norm_peak;
	int64_t gyro_norm_peak;
	int64_t accel_end_energy;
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

static int64_t share_q10(int64_t value, int64_t total)
{
	return total > 0 ? value * FLOW_RING_GESTURE_Q / total : 0;
}

static void compute_stats(struct sample_stats *stats)
{
	int64_t accel_base[3] = {0};
	int64_t gyro_base[3] = {0};
	int64_t accel_filtered[3] = {0};
	int64_t gyro_filtered[3] = {0};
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
		int64_t accel_norm_sq = 0;
		int64_t gyro_norm_sq = 0;
		uint64_t dt_us = i > 0U ? samples[i].timestamp_us - samples[i - 1U].timestamp_us : 0U;

		for (int axis = 0; axis < 3; axis++) {
			int64_t accel_delta = accel_value(&samples[i], axis) - accel_base[axis];
			int64_t gyro_delta = gyro_value(&samples[i], axis) - gyro_base[axis];
			if (i == 0U) {
				accel_filtered[axis] = accel_delta;
				gyro_filtered[axis] = gyro_delta;
			} else {
				/* The generated directional profile low-pass alpha is exactly 0.25. */
				accel_filtered[axis] += (accel_delta - accel_filtered[axis]) / 4LL;
				gyro_filtered[axis] += (gyro_delta - gyro_filtered[axis]) / 4LL;
			}
			stats->accel_peak[axis] = MAX(stats->accel_peak[axis], abs64(accel_filtered[axis]));
			stats->accel_pos_peak[axis] = MAX(stats->accel_pos_peak[axis], accel_filtered[axis]);
			stats->gyro_peak[axis] = MAX(stats->gyro_peak[axis], abs64(gyro_filtered[axis]));
			stats->accel_energy[axis] += accel_filtered[axis] * accel_filtered[axis];
			if (i > 0U) {
				stats->gyro_angle[axis] += abs64(gyro_filtered[axis]) * (int64_t)dt_us;
				stats->gyro_signed_angle[axis] += gyro_filtered[axis] * (int64_t)dt_us;
			}
			accel_norm_sq += accel_filtered[axis] * accel_filtered[axis];
			gyro_norm_sq += gyro_filtered[axis] * gyro_filtered[axis];
		}
		/* Square root is monotonic. Keep the largest squared norm while
		 * scanning and take one root per sensor after the loop instead of two
		 * integer square roots for every IMU sample. This is bit-for-bit
		 * equivalent for the peak features and completeness gates. */
		stats->accel_norm_peak = MAX(stats->accel_norm_peak, accel_norm_sq);
		stats->gyro_norm_peak = MAX(stats->gyro_norm_peak, gyro_norm_sq);
		if (i >= (sample_count * 4U) / 5U) {
			stats->accel_end_energy += accel_norm_sq;
		}
	}
	stats->accel_norm_peak = isqrt64(stats->accel_norm_peak);
	stats->gyro_norm_peak = isqrt64(stats->gyro_norm_peak);
}

static void normalized_features_q10(const struct sample_stats *stats,
				    int32_t output[FLOW_RING_GESTURE_FEATURE_COUNT])
{
	int64_t raw[FLOW_RING_GESTURE_FEATURE_COUNT];
	int64_t accel_peak_total = 0;
	int64_t accel_energy_total = 0;
	int64_t gyro_peak_total = 0;
	int64_t gyro_angle_total = 0;

	for (int axis = 0; axis < 3; axis++) {
		accel_peak_total += stats->accel_peak[axis];
		accel_energy_total += stats->accel_energy[axis];
		gyro_peak_total += stats->gyro_peak[axis];
		gyro_angle_total += stats->gyro_angle[axis];
	}
	raw[0] = (int64_t)(samples[sample_count - 1U].timestamp_us - samples[0].timestamp_us) * FLOW_RING_GESTURE_Q / 1000LL;
	for (int axis = 0; axis < 3; axis++) {
		raw[1 + axis] = share_q10(stats->accel_peak[axis], accel_peak_total);
		raw[4 + axis] = share_q10(stats->accel_energy[axis], accel_energy_total);
		raw[7 + axis] = share_q10(stats->gyro_peak[axis], gyro_peak_total);
		raw[10 + axis] = share_q10(stats->gyro_angle[axis], gyro_angle_total);
		raw[13 + axis] = stats->gyro_angle[axis] > 0
			? stats->gyro_signed_angle[axis] * FLOW_RING_GESTURE_Q / stats->gyro_angle[axis]
			: 0;
	}
	/* accel is micro-m/s^2; gyro is micro-rad/s. Convert to mg and mdps. */
	raw[16] = stats->accel_norm_peak * FLOW_RING_GESTURE_Q * 100LL / 980665LL;
	raw[17] = stats->gyro_norm_peak * FLOW_RING_GESTURE_Q * 57296LL / 1000000LL;

	for (int index = 0; index < FLOW_RING_GESTURE_FEATURE_COUNT; index++) {
		output[index] = (int32_t)((raw[index] - flow_ring_feature_center_q10[index]) *
			FLOW_RING_GESTURE_Q / flow_ring_feature_scale_q10[index]);
	}
}

static int64_t prototype_distance(const int32_t features[FLOW_RING_GESTURE_FEATURE_COUNT],
				  int prototype)
{
	int64_t result = 0;
	for (int feature = 0; feature < FLOW_RING_GESTURE_FEATURE_COUNT; feature++) {
		int64_t delta = (int64_t)features[feature] - flow_ring_prototype_q10[prototype][feature];
		result += delta * delta;
	}
	return result;
}

#if FLOW_RING_GESTURE_PROFILE_VERSION >= 6U
static bool flick_is_complete(const int32_t features[FLOW_RING_GESTURE_FEATURE_COUNT])
{
	int best = -1;
	int64_t best_distance = INT64_MAX;

	for (int prototype = 0; prototype < FLOW_RING_FLICK_COMPLETION_PROTOTYPE_COUNT;
	     prototype++) {
		int64_t distance = 0;
		for (int feature = 0; feature < FLOW_RING_GESTURE_FEATURE_COUNT; feature++) {
			int64_t delta = (int64_t)features[feature] -
				flow_ring_flick_completion_prototype_q10[prototype][feature];
			distance += delta * delta;
		}
		if (distance < best_distance) {
			best_distance = distance;
			best = prototype;
		}
	}
	return best >= 0 && flow_ring_flick_completion_label[best] != 0U;
}
#endif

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
	int32_t features[FLOW_RING_GESTURE_FEATURE_COUNT];
	int best = -1;
	int64_t best_distance = INT64_MAX;
	int64_t second_distance = INT64_MAX;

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
	normalized_features_q10(&stats, features);
	if (count != NULL) {
		*count = sample_count;
	}

	for (int prototype = 0; prototype < FLOW_RING_GESTURE_PROTOTYPE_COUNT; prototype++) {
		int64_t distance = prototype_distance(features, prototype);
		if (distance < best_distance) {
			second_distance = best_distance;
			best_distance = distance;
			best = prototype;
		} else if (distance < second_distance) {
			second_distance = distance;
		}
	}
	if (best < 0 || flow_ring_prototype_label[best] == UNKNOWN_LABEL) {
		*confidence_q8 = 0U;
		k_mutex_unlock(&lock);
		return -ENODATA;
	}

	uint8_t label = flow_ring_prototype_label[best];
	int64_t gyro_norm_mdps = stats.gyro_norm_peak * 57296LL / 1000000LL;
	int64_t accel_norm_mg = stats.accel_norm_peak * 100LL / 980665LL;
#if FLOW_RING_GESTURE_PROFILE_VERSION >= 6U
	int64_t accel_total_energy = stats.accel_energy[0] + stats.accel_energy[1] +
				     stats.accel_energy[2];
	int64_t accel_end_energy_q10 = accel_total_energy > 0
		? stats.accel_end_energy * FLOW_RING_GESTURE_Q / accel_total_energy
		: 0;
#else
	int64_t accel_pos_z_mg = stats.accel_pos_peak[2] * 100LL / 980665LL;
#endif
	int64_t gyro_z_angle_mdeg = stats.gyro_angle[2] * 57296LL / 1000000000000LL;
	int64_t gyro_x_signed_angle_mdeg = stats.gyro_signed_angle[0] * 57296LL /
					       1000000000000LL;
	int64_t duration_ms = (int64_t)(samples[sample_count - 1U].timestamp_us -
					 samples[0].timestamp_us) / 1000LL;
	bool incomplete = (label == RING_GESTURE_PUNCH_FORWARD &&
	     (gyro_norm_mdps < FLOW_RING_PUNCH_MIN_GYRO_NORM_MDPS ||
	      duration_ms < FLOW_RING_PUNCH_MIN_DURATION_MS ||
	      gyro_x_signed_angle_mdeg > FLOW_RING_PUNCH_MAX_GYRO_X_SIGNED_ANGLE_MDEG)) ||
	    (label == RING_GESTURE_WRIST_ROLL &&
	     accel_norm_mg < FLOW_RING_ROLL_MIN_LINEAR_IMPACT_MG);
#if FLOW_RING_GESTURE_PROFILE_VERSION >= 6U
	incomplete = incomplete || (label == RING_GESTURE_FLICK_UP &&
	     !flick_is_complete(features)) ||
	    (label == RING_GESTURE_SWIPE_SIDE &&
	     (gyro_z_angle_mdeg < FLOW_RING_SWIPE_MIN_GYRO_Z_ANGLE_MDEG ||
	      accel_end_energy_q10 < FLOW_RING_SWIPE_MIN_ACCEL_END_ENERGY_Q10));
#else
	incomplete = incomplete || (label == RING_GESTURE_FLICK_UP &&
	     (accel_pos_z_mg < FLOW_RING_FLICK_MIN_ACCEL_Z_MG ||
	      duration_ms < FLOW_RING_FLICK_MIN_DURATION_MS)) ||
	    (label == RING_GESTURE_SWIPE_SIDE &&
	     gyro_z_angle_mdeg < FLOW_RING_SWIPE_MIN_GYRO_Z_ANGLE_MDEG);
#endif
	if (incomplete) {
		*confidence_q8 = 0U;
		k_mutex_unlock(&lock);
		return -ENODATA;
	}

	*gesture = (enum ring_gesture)label;
	int64_t confidence = second_distance > 0
		? (second_distance - best_distance) * 255LL / second_distance
		: 255LL;
	*confidence_q8 = (uint8_t)CLAMP(confidence, 0LL, 255LL);
	LOG_INF("classified gesture=%s confidence=%u samples=%u profile=v%u distance=%lld",
		ring_gesture_name(*gesture), *confidence_q8, sample_count,
		FLOW_RING_GESTURE_PROFILE_VERSION, best_distance);
	k_mutex_unlock(&lock);
	return 0;
}
