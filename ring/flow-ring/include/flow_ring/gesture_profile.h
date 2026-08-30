#ifndef FLOW_RING_GESTURE_PROFILE_H_
#define FLOW_RING_GESTURE_PROFILE_H_

/*
 * Version 1 is the currently deployed integer heuristic. It is intentionally
 * distinct from profiles/gesture_profile_v2.json, which remains an offline
 * tuning candidate and has not met Gate 2 validation thresholds.
 */
#define FLOW_RING_GESTURE_PROFILE_VERSION 1U
#define FLOW_RING_GESTURE_MINIMUM_SAMPLES 20U
#define FLOW_RING_GESTURE_MINIMUM_SCORE 80LL
#define FLOW_RING_GESTURE_MINIMUM_MARGIN 12LL

#endif /* FLOW_RING_GESTURE_PROFILE_H_ */
