#include <errno.h>
#include <string.h>

#include <zcbor_decode.h>
#include <zcbor_encode.h>
#include <zephyr/ztest.h>

#include <flow_ring/ring_protocol.h>

#define TEST_BACKUPS 4

static bool put_text(zcbor_state_t *states, const char *text)
{
	return zcbor_tstr_encode_ptr(states, text, strlen(text));
}

static bool text_equals(const struct zcbor_string *text, const char *literal)
{
	return text->len == strlen(literal) &&
	       memcmp(text->value, literal, text->len) == 0;
}

static size_t encode_ack(uint8_t *buffer, size_t capacity, bool include_event_id,
			 bool include_unknown, const char *status)
{
	zcbor_state_t states[TEST_BACKUPS];
	bool ok;

	zcbor_new_encode_state(states, TEST_BACKUPS, buffer, capacity, 0);
	ok = zcbor_map_start_encode(states, 16) &&
	     zcbor_tstr_put_lit(states, "v") && zcbor_uint32_put(states, 1U) &&
	     zcbor_tstr_put_lit(states, "kind") && put_text(states, "gesture_ack") &&
	     zcbor_tstr_put_lit(states, "boot_id") && put_text(states, "0123456789abcdef");
	if (include_event_id) {
		ok = ok && zcbor_tstr_put_lit(states, "event_id") &&
		     zcbor_uint32_put(states, 42U);
	}
	ok = ok && zcbor_tstr_put_lit(states, "status") && put_text(states, status) &&
	     zcbor_tstr_put_lit(states, "audio_key") && put_text(states, "hit_01") &&
	     zcbor_tstr_put_lit(states, "error") && zcbor_nil_put(states, NULL);
	if (include_unknown) {
		ok = ok && zcbor_tstr_put_lit(states, "future_field") &&
		     zcbor_uint32_put(states, 99U);
	}
	ok = ok && zcbor_map_end_encode(states, 16);
	zassert_true(ok, "test ACK encoding failed");
	return (size_t)(states[0].payload - buffer);
}

static size_t encode_config(uint8_t *buffer, size_t capacity, uint32_t sensitivity,
			    bool include_raw)
{
	zcbor_state_t states[TEST_BACKUPS];
	bool ok;

	zcbor_new_encode_state(states, TEST_BACKUPS, buffer, capacity, 0);
	ok = zcbor_map_start_encode(states, 10) &&
	     zcbor_tstr_put_lit(states, "v") && zcbor_uint32_put(states, 1U) &&
	     zcbor_tstr_put_lit(states, "kind") && put_text(states, "ring_config") &&
	     zcbor_tstr_put_lit(states, "gesture_profile_version") &&
	     zcbor_uint32_put(states, 1U) &&
	     zcbor_tstr_put_lit(states, "sensitivity") &&
	     zcbor_uint32_put(states, sensitivity);
	if (include_raw) {
		ok = ok && zcbor_tstr_put_lit(states, "raw_imu_enabled") &&
		     zcbor_bool_put(states, true);
	}
	ok = ok && zcbor_map_end_encode(states, 10);
	zassert_true(ok, "test config encoding failed");
	return (size_t)(states[0].payload - buffer);
}

ZTEST(ring_protocol, test_event_contains_v1_required_fields)
{
	const struct ring_gesture_event event = {
		.boot_id = "0123456789abcdef",
		.event_id = 42U,
		.gesture = RING_GESTURE_PUNCH_FORWARD,
		.confidence_q8 = 200U,
		.battery_pct = 87U,
		.uptime_ms = 1234U,
	};
	uint8_t encoded[RING_EVENT_MAX_ENCODED_SIZE];
	size_t encoded_len = 0U;
	zcbor_state_t states[TEST_BACKUPS];
	struct zcbor_string key;
	bool found_v = false, found_kind = false, found_boot = false;
	bool found_event = false, found_gesture = false, found_confidence = false;
	bool found_battery = false, found_uptime = false;
	uint32_t value32;
	uint64_t value64;

	zassert_ok(ring_protocol_encode_event(&event, encoded, sizeof(encoded), &encoded_len));
	zassert_true(encoded_len > 0U && encoded_len <= sizeof(encoded));

	/* Validate the map semantically. Both definite and indefinite CBOR maps are valid. */
	zcbor_new_decode_state(states, TEST_BACKUPS, encoded, encoded_len, 1, NULL, 0);
	zassert_true(zcbor_map_start_decode(states));
	while (zcbor_tstr_decode(states, &key)) {
		if (text_equals(&key, "v")) {
			found_v = zcbor_uint32_decode(states, &value32) && value32 == 1U;
		} else if (text_equals(&key, "kind")) {
			struct zcbor_string value;
			found_kind = zcbor_tstr_decode(states, &value) &&
				     text_equals(&value, "gesture_event");
		} else if (text_equals(&key, "boot_id")) {
			struct zcbor_string value;
			found_boot = zcbor_tstr_decode(states, &value) &&
				     text_equals(&value, "0123456789abcdef");
		} else if (text_equals(&key, "event_id")) {
			found_event = zcbor_uint32_decode(states, &value32) && value32 == 42U;
		} else if (text_equals(&key, "gesture")) {
			struct zcbor_string value;
			found_gesture = zcbor_tstr_decode(states, &value) &&
					text_equals(&value, "punch_forward");
		} else if (text_equals(&key, "confidence_q8")) {
			found_confidence = zcbor_uint32_decode(states, &value32) && value32 == 200U;
		} else if (text_equals(&key, "battery_pct")) {
			found_battery = zcbor_uint32_decode(states, &value32) && value32 == 87U;
		} else if (text_equals(&key, "uptime_ms")) {
			found_uptime = zcbor_uint64_decode(states, &value64) && value64 == 1234U;
		} else {
			zassert_true(zcbor_any_skip(states, NULL));
		}
	}
	zassert_true(zcbor_map_end_decode(states));
	zassert_equal(states[0].payload, states[0].payload_end);
	zassert_true(found_v && found_kind && found_boot && found_event && found_gesture &&
		     found_confidence && found_battery && found_uptime);
}

ZTEST(ring_protocol, test_ack_accepts_unknown_fields)
{
	uint8_t encoded[RING_ACK_MAX_ENCODED_SIZE];
	struct ring_ack ack;
	size_t length = encode_ack(encoded, sizeof(encoded), true, true, "accepted");

	zassert_ok(ring_protocol_decode_ack(encoded, length, &ack));
	zassert_true(ack.accepted);
	zassert_equal(ack.event_id, 42U);
	zassert_str_equal(ack.boot_id, "0123456789abcdef");
	zassert_str_equal(ack.audio_key, "hit_01");
	zassert_str_equal(ack.error, "");
}

ZTEST(ring_protocol, test_ack_rejects_missing_and_invalid_fields)
{
	uint8_t encoded[RING_ACK_MAX_ENCODED_SIZE];
	struct ring_ack ack;
	size_t length = encode_ack(encoded, sizeof(encoded), false, false, "accepted");

	zassert_equal(ring_protocol_decode_ack(encoded, length, &ack), -EINVAL);
	length = encode_ack(encoded, sizeof(encoded), true, false, "maybe");
	zassert_equal(ring_protocol_decode_ack(encoded, length, &ack), -EINVAL);
}

ZTEST(ring_protocol, test_config_round_trip_and_validation)
{
	const struct ring_config source = {
		.gesture_profile_version = 1U,
		.sensitivity = 2U,
		.raw_imu_enabled = true,
	};
	struct ring_config decoded = { 0 };
	uint8_t encoded[RING_CONFIG_MAX_ENCODED_SIZE];
	size_t length = 0U;

	zassert_ok(ring_protocol_encode_config(&source, encoded, sizeof(encoded), &length));
	zassert_ok(ring_protocol_decode_config(encoded, length, &decoded));
	zassert_equal(decoded.gesture_profile_version, source.gesture_profile_version);
	zassert_equal(decoded.sensitivity, source.sensitivity);
	zassert_equal(decoded.raw_imu_enabled, source.raw_imu_enabled);

	length = encode_config(encoded, sizeof(encoded), 4U, true);
	zassert_equal(ring_protocol_decode_config(encoded, length, &decoded), -EINVAL);
	length = encode_config(encoded, sizeof(encoded), 2U, false);
	zassert_equal(ring_protocol_decode_config(encoded, length, &decoded), -EINVAL);
}

ZTEST_SUITE(ring_protocol, NULL, NULL, NULL, NULL, NULL);
