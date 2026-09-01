#include <zephyr/ztest.h>

#include <flow_ring/app_state.h>

static uint32_t send_event(struct app_state_context *context,
			   enum app_state_event_type type, bool ble_ready)
{
	const struct app_state_event event = {
		.type = type,
		.ble_ready = ble_ready,
	};

	return app_state_handle(context, &event);
}

static void assert_actions(uint32_t actual, uint32_t expected)
{
	zassert_equal(actual, expected, "actions 0x%x, expected 0x%x", actual, expected);
}

ZTEST(app_state, test_disconnected_touch_fails_and_locks_until_release)
{
	struct app_state_context context;

	app_state_init(&context);
	assert_actions(send_event(&context, APP_STATE_EVENT_TOUCH_ACTIVE, false),
		       APP_ACTION_FEEDBACK_FAILURE);
	zassert_equal(context.state, APP_STATE_LOCKED);
	assert_actions(send_event(&context, APP_STATE_EVENT_GESTURE_DETECTED, true),
		       APP_ACTION_NONE);
	assert_actions(send_event(&context, APP_STATE_EVENT_TOUCH_RELEASED, false),
		       APP_ACTION_CLEAR_PENDING);
	zassert_equal(context.state, APP_STATE_IDLE);
}

ZTEST(app_state, test_accepted_event_locks_and_allows_only_one_event_per_touch)
{
	struct app_state_context context;

	app_state_init(&context);
	assert_actions(send_event(&context, APP_STATE_EVENT_TOUCH_ACTIVE, true),
		       APP_ACTION_FEEDBACK_ARMED | APP_ACTION_START_GESTURE_TIMER);
	assert_actions(send_event(&context, APP_STATE_EVENT_GESTURE_DETECTED, false),
		       APP_ACTION_CANCEL_GESTURE_TIMER | APP_ACTION_SEND_EVENT |
		       APP_ACTION_START_ACK_TIMER);
	zassert_equal(context.state, APP_STATE_EVENT_PENDING);
	assert_actions(send_event(&context, APP_STATE_EVENT_ACK_ACCEPTED, false),
		       APP_ACTION_FEEDBACK_SUCCESS | APP_ACTION_CANCEL_ACK_TIMER |
		       APP_ACTION_CLEAR_PENDING);
	zassert_equal(context.state, APP_STATE_LOCKED);
	assert_actions(send_event(&context, APP_STATE_EVENT_GESTURE_DETECTED, true),
		       APP_ACTION_NONE);
	assert_actions(send_event(&context, APP_STATE_EVENT_TOUCH_RELEASED, false),
		       APP_ACTION_CLEAR_PENDING);
	zassert_equal(context.state, APP_STATE_IDLE);
}

ZTEST(app_state, test_release_before_ack_returns_directly_to_idle)
{
	struct app_state_context context;

	app_state_init(&context);
	(void)send_event(&context, APP_STATE_EVENT_TOUCH_ACTIVE, true);
	(void)send_event(&context, APP_STATE_EVENT_GESTURE_DETECTED, false);
	zassert_equal(context.state, APP_STATE_EVENT_PENDING);
	assert_actions(send_event(&context, APP_STATE_EVENT_TOUCH_RELEASED, false),
		       APP_ACTION_NONE);
	assert_actions(send_event(&context, APP_STATE_EVENT_ACK_ACCEPTED, false),
		       APP_ACTION_FEEDBACK_SUCCESS | APP_ACTION_CANCEL_ACK_TIMER |
		       APP_ACTION_CLEAR_PENDING);
	zassert_equal(context.state, APP_STATE_IDLE);
}

ZTEST(app_state, test_indication_is_retried_once)
{
	struct app_state_context context;

	app_state_init(&context);
	(void)send_event(&context, APP_STATE_EVENT_TOUCH_ACTIVE, true);
	(void)send_event(&context, APP_STATE_EVENT_GESTURE_DETECTED, false);
	assert_actions(send_event(&context, APP_STATE_EVENT_INDICATION_FAILED, false),
		       APP_ACTION_RETRY_EVENT);
	zassert_equal(context.indication_retries, 1U);
	assert_actions(send_event(&context, APP_STATE_EVENT_INDICATION_FAILED, false),
		       APP_ACTION_FEEDBACK_FAILURE | APP_ACTION_CANCEL_ACK_TIMER |
		       APP_ACTION_CLEAR_PENDING);
	zassert_equal(context.state, APP_STATE_LOCKED);
}

ZTEST(app_state, test_ack_timeout_fails_and_clears_pending)
{
	struct app_state_context context;

	app_state_init(&context);
	(void)send_event(&context, APP_STATE_EVENT_TOUCH_ACTIVE, true);
	(void)send_event(&context, APP_STATE_EVENT_GESTURE_DETECTED, false);
	assert_actions(send_event(&context, APP_STATE_EVENT_ACK_TIMEOUT, false),
		       APP_ACTION_FEEDBACK_FAILURE | APP_ACTION_CANCEL_ACK_TIMER |
		       APP_ACTION_CLEAR_PENDING);
	zassert_equal(context.state, APP_STATE_LOCKED);
}

ZTEST(app_state, test_rejected_ack_fails_and_clears_pending)
{
	struct app_state_context context;

	app_state_init(&context);
	(void)send_event(&context, APP_STATE_EVENT_TOUCH_ACTIVE, true);
	(void)send_event(&context, APP_STATE_EVENT_GESTURE_DETECTED, false);
	assert_actions(send_event(&context, APP_STATE_EVENT_ACK_REJECTED, false),
		       APP_ACTION_FEEDBACK_FAILURE | APP_ACTION_CANCEL_ACK_TIMER |
		       APP_ACTION_CLEAR_PENDING);
	zassert_equal(context.state, APP_STATE_LOCKED);
}

ZTEST(app_state, test_disconnect_during_pending_fails_without_replay)
{
	struct app_state_context context;

	app_state_init(&context);
	(void)send_event(&context, APP_STATE_EVENT_TOUCH_ACTIVE, true);
	(void)send_event(&context, APP_STATE_EVENT_GESTURE_DETECTED, false);
	assert_actions(send_event(&context, APP_STATE_EVENT_BLE_DISCONNECTED, false),
		       APP_ACTION_FEEDBACK_FAILURE | APP_ACTION_CANCEL_ACK_TIMER |
		       APP_ACTION_CLEAR_PENDING);
	zassert_equal(context.state, APP_STATE_LOCKED);
}

ZTEST(app_state, test_unknown_gesture_does_not_send_event)
{
	struct app_state_context context;

	app_state_init(&context);
	(void)send_event(&context, APP_STATE_EVENT_TOUCH_ACTIVE, true);
	assert_actions(send_event(&context, APP_STATE_EVENT_GESTURE_TIMEOUT, false),
		       APP_ACTION_CANCEL_GESTURE_TIMER | APP_ACTION_FEEDBACK_UNKNOWN);
	zassert_equal(context.state, APP_STATE_LOCKED);
}

ZTEST_SUITE(app_state, NULL, NULL, NULL, NULL, NULL);
