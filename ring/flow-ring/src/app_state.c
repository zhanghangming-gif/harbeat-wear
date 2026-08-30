#include <stddef.h>

#include <flow_ring/app_state.h>

void app_state_init(struct app_state_context *context)
{
	if (context == NULL) {
		return;
	}
	context->state = APP_STATE_IDLE;
	context->touch_active = false;
	context->indication_retries = 0U;
}

static uint32_t finish_pending(struct app_state_context *context, uint32_t feedback)
{
	context->state = context->touch_active ? APP_STATE_LOCKED : APP_STATE_IDLE;
	context->indication_retries = 0U;
	return feedback | APP_ACTION_CANCEL_ACK_TIMER | APP_ACTION_CLEAR_PENDING;
}

uint32_t app_state_handle(struct app_state_context *context,
			  const struct app_state_event *event)
{
	if (context == NULL || event == NULL) {
		return APP_ACTION_NONE;
	}

	if (event->type == APP_STATE_EVENT_TOUCH_ACTIVE) {
		context->touch_active = true;
	} else if (event->type == APP_STATE_EVENT_TOUCH_RELEASED) {
		context->touch_active = false;
	}

	switch (context->state) {
	case APP_STATE_IDLE:
		if (event->type != APP_STATE_EVENT_TOUCH_ACTIVE) {
			return APP_ACTION_NONE;
		}
		if (!event->ble_ready) {
			context->state = APP_STATE_LOCKED;
			return APP_ACTION_FEEDBACK_FAILURE;
		}
		context->state = APP_STATE_ARMED;
		return APP_ACTION_FEEDBACK_ARMED | APP_ACTION_START_GESTURE_TIMER;

	case APP_STATE_ARMED:
		if (event->type == APP_STATE_EVENT_GESTURE_DETECTED) {
			context->state = APP_STATE_EVENT_PENDING;
			context->indication_retries = 0U;
			return APP_ACTION_CANCEL_GESTURE_TIMER | APP_ACTION_SEND_EVENT |
			       APP_ACTION_START_ACK_TIMER;
		}
		if (event->type == APP_STATE_EVENT_GESTURE_TIMEOUT) {
			context->state = APP_STATE_LOCKED;
			return APP_ACTION_CANCEL_GESTURE_TIMER | APP_ACTION_FEEDBACK_UNKNOWN;
		}
		if (event->type == APP_STATE_EVENT_TOUCH_RELEASED) {
			context->state = APP_STATE_IDLE;
			return APP_ACTION_CANCEL_GESTURE_TIMER | APP_ACTION_FEEDBACK_UNKNOWN;
		}
		if (event->type == APP_STATE_EVENT_BLE_DISCONNECTED) {
			context->state = APP_STATE_LOCKED;
			return APP_ACTION_CANCEL_GESTURE_TIMER | APP_ACTION_FEEDBACK_FAILURE;
		}
		return APP_ACTION_NONE;

	case APP_STATE_EVENT_PENDING:
		if (event->type == APP_STATE_EVENT_INDICATION_FAILED) {
			if (context->indication_retries == 0U) {
				context->indication_retries = 1U;
				return APP_ACTION_RETRY_EVENT;
			}
			return finish_pending(context, APP_ACTION_FEEDBACK_FAILURE);
		}
		if (event->type == APP_STATE_EVENT_ACK_ACCEPTED) {
			return finish_pending(context, APP_ACTION_FEEDBACK_SUCCESS);
		}
		if (event->type == APP_STATE_EVENT_ACK_REJECTED ||
		    event->type == APP_STATE_EVENT_ACK_TIMEOUT ||
		    event->type == APP_STATE_EVENT_BLE_DISCONNECTED) {
			return finish_pending(context, APP_ACTION_FEEDBACK_FAILURE);
		}
		return APP_ACTION_NONE;

	case APP_STATE_LOCKED:
		if (event->type == APP_STATE_EVENT_TOUCH_RELEASED) {
			context->state = APP_STATE_IDLE;
			return APP_ACTION_CLEAR_PENDING;
		}
		return APP_ACTION_NONE;

	default:
		app_state_init(context);
		return APP_ACTION_CLEAR_PENDING;
	}
}

const char *app_state_name(enum app_state_id state)
{
	switch (state) {
	case APP_STATE_IDLE:
		return "idle";
	case APP_STATE_ARMED:
		return "armed";
	case APP_STATE_EVENT_PENDING:
		return "event_pending";
	case APP_STATE_LOCKED:
		return "locked";
	default:
		return "unknown";
	}
}
