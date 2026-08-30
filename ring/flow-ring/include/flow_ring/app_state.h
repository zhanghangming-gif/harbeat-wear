#ifndef FLOW_RING_APP_STATE_H_
#define FLOW_RING_APP_STATE_H_

#include <stdbool.h>
#include <stdint.h>

enum app_state_id {
	APP_STATE_IDLE,
	APP_STATE_ARMED,
	APP_STATE_EVENT_PENDING,
	APP_STATE_LOCKED,
};

enum app_state_event_type {
	APP_STATE_EVENT_TOUCH_ACTIVE,
	APP_STATE_EVENT_TOUCH_RELEASED,
	APP_STATE_EVENT_GESTURE_DETECTED,
	APP_STATE_EVENT_GESTURE_TIMEOUT,
	APP_STATE_EVENT_INDICATION_FAILED,
	APP_STATE_EVENT_ACK_ACCEPTED,
	APP_STATE_EVENT_ACK_REJECTED,
	APP_STATE_EVENT_ACK_TIMEOUT,
	APP_STATE_EVENT_BLE_DISCONNECTED,
};

enum app_state_action {
	APP_ACTION_NONE = 0,
	APP_ACTION_FEEDBACK_ARMED = 1U << 0,
	APP_ACTION_FEEDBACK_SUCCESS = 1U << 1,
	APP_ACTION_FEEDBACK_UNKNOWN = 1U << 2,
	APP_ACTION_FEEDBACK_FAILURE = 1U << 3,
	APP_ACTION_START_GESTURE_TIMER = 1U << 4,
	APP_ACTION_CANCEL_GESTURE_TIMER = 1U << 5,
	APP_ACTION_SEND_EVENT = 1U << 6,
	APP_ACTION_RETRY_EVENT = 1U << 7,
	APP_ACTION_START_ACK_TIMER = 1U << 8,
	APP_ACTION_CANCEL_ACK_TIMER = 1U << 9,
	APP_ACTION_CLEAR_PENDING = 1U << 10,
};

struct app_state_context {
	enum app_state_id state;
	bool touch_active;
	uint8_t indication_retries;
};

struct app_state_event {
	enum app_state_event_type type;
	bool ble_ready;
};

void app_state_init(struct app_state_context *context);
uint32_t app_state_handle(struct app_state_context *context,
			  const struct app_state_event *event);
const char *app_state_name(enum app_state_id state);

#endif /* FLOW_RING_APP_STATE_H_ */
