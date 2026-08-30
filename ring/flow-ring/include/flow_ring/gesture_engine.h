#ifndef FLOW_RING_GESTURE_ENGINE_H_
#define FLOW_RING_GESTURE_ENGINE_H_

#include <stdint.h>

#include <flow_ring/imu_sampler.h>
#include <flow_ring/ring_protocol.h>

void gesture_engine_init(void);
void gesture_engine_start(void);
void gesture_engine_push(const struct imu_sample *sample);
int gesture_engine_classify(enum ring_gesture *gesture, uint8_t *confidence_q8,
			    uint16_t *sample_count);

#endif /* FLOW_RING_GESTURE_ENGINE_H_ */
