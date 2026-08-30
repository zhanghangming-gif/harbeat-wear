#ifndef FLOW_RING_HAPTIC_DRIVER_H_
#define FLOW_RING_HAPTIC_DRIVER_H_

enum haptic_feedback {
	HAPTIC_FEEDBACK_ARMED,
	HAPTIC_FEEDBACK_SUCCESS,
	HAPTIC_FEEDBACK_UNKNOWN,
	HAPTIC_FEEDBACK_FAILURE,
};

int haptic_driver_init(void);
void haptic_driver_play(enum haptic_feedback feedback);

#endif /* FLOW_RING_HAPTIC_DRIVER_H_ */
