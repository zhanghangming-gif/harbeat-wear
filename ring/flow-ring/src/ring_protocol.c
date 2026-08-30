#include <errno.h>
#include <string.h>

#include <zcbor_common.h>
#include <zcbor_decode.h>
#include <zcbor_encode.h>

#include <flow_ring/ring_protocol.h>

#define ZCBOR_BACKUPS 4

static bool text_equals(const struct zcbor_string *text, const char *literal)
{
	size_t len = strlen(literal);

	return text->len == len && memcmp(text->value, literal, len) == 0;
}

static int copy_text(char *destination, size_t capacity, const struct zcbor_string *text)
{
	if (text->len >= capacity) {
		return -EMSGSIZE;
	}
	memcpy(destination, text->value, text->len);
	destination[text->len] = '\0';
	return 0;
}

static bool put_text(zcbor_state_t *state, const char *text)
{
	return zcbor_tstr_encode_ptr(state, text, strlen(text));
}

static int finish_encode(zcbor_state_t *states, uint8_t *buffer, size_t capacity,
			 size_t *encoded_len, bool ok)
{
	if (!ok) {
		return zcbor_peek_error(states) == ZCBOR_ERR_NO_PAYLOAD ? -ENOSPC : -EBADMSG;
	}
	*encoded_len = (size_t)(states[0].payload - buffer);
	return *encoded_len <= capacity ? 0 : -ENOSPC;
}

const char *ring_gesture_name(enum ring_gesture gesture)
{
	switch (gesture) {
	case RING_GESTURE_PUNCH_FORWARD:
		return "punch_forward";
	case RING_GESTURE_FLICK_UP:
		return "flick_up";
	case RING_GESTURE_SWIPE_SIDE:
		return "swipe_side";
	case RING_GESTURE_WRIST_ROLL:
		return "wrist_roll";
	default:
		return NULL;
	}
}

int ring_protocol_encode_event(const struct ring_gesture_event *event,
			       uint8_t *buffer, size_t capacity, size_t *encoded_len)
{
	zcbor_state_t states[ZCBOR_BACKUPS];
	const char *gesture;
	bool ok;

	if (event == NULL || buffer == NULL || encoded_len == NULL || event->event_id == 0U ||
	    strlen(event->boot_id) != RING_BOOT_ID_HEX_LEN || event->battery_pct > 100U) {
		return -EINVAL;
	}
	gesture = ring_gesture_name(event->gesture);
	if (gesture == NULL) {
		return -EINVAL;
	}

	zcbor_new_encode_state(states, ZCBOR_BACKUPS, buffer, capacity, 0);
	ok = zcbor_map_start_encode(states, 16) &&
	     zcbor_tstr_put_lit(states, "v") && zcbor_uint32_put(states, RING_PROTOCOL_VERSION) &&
	     zcbor_tstr_put_lit(states, "kind") && put_text(states, "gesture_event") &&
	     zcbor_tstr_put_lit(states, "boot_id") && put_text(states, event->boot_id) &&
	     zcbor_tstr_put_lit(states, "event_id") && zcbor_uint32_put(states, event->event_id) &&
	     zcbor_tstr_put_lit(states, "gesture") && put_text(states, gesture) &&
	     zcbor_tstr_put_lit(states, "confidence_q8") &&
	     zcbor_uint32_put(states, event->confidence_q8) &&
	     zcbor_tstr_put_lit(states, "battery_pct") &&
	     zcbor_uint32_put(states, event->battery_pct) &&
	     zcbor_tstr_put_lit(states, "uptime_ms") && zcbor_uint64_put(states, event->uptime_ms) &&
	     zcbor_map_end_encode(states, 16);
	return finish_encode(states, buffer, capacity, encoded_len, ok);
}

static int decode_nullable_text(zcbor_state_t *states, char *destination, size_t capacity)
{
	struct zcbor_string text;

	if (states[0].payload < states[0].payload_end && states[0].payload[0] == 0xf6U) {
		if (!zcbor_nil_expect(states, NULL)) {
			return -EBADMSG;
		}
		destination[0] = '\0';
		return 0;
	}
	if (!zcbor_tstr_decode(states, &text)) {
		return -EBADMSG;
	}
	return copy_text(destination, capacity, &text);
}

int ring_protocol_decode_ack(const uint8_t *buffer, size_t length, struct ring_ack *ack)
{
	zcbor_state_t states[ZCBOR_BACKUPS];
	bool found_v = false, found_kind = false, found_boot = false;
	bool found_event = false, found_status = false;
	uint32_t version = 0U;
	struct zcbor_string key;

	if (buffer == NULL || ack == NULL || length == 0U || length > RING_ACK_MAX_ENCODED_SIZE) {
		return -EINVAL;
	}
	memset(ack, 0, sizeof(*ack));
	zcbor_new_decode_state(states, ZCBOR_BACKUPS, buffer, length, 1, NULL, 0);
	if (!zcbor_map_start_decode(states)) {
		return -EBADMSG;
	}
	while (zcbor_tstr_decode(states, &key)) {
		if (text_equals(&key, "v")) {
			found_v = zcbor_uint32_decode(states, &version);
		} else if (text_equals(&key, "kind")) {
			struct zcbor_string value;
			found_kind = zcbor_tstr_decode(states, &value) &&
				     text_equals(&value, "gesture_ack");
		} else if (text_equals(&key, "boot_id")) {
			struct zcbor_string value;
			found_boot = zcbor_tstr_decode(states, &value) &&
				     copy_text(ack->boot_id, sizeof(ack->boot_id), &value) == 0;
		} else if (text_equals(&key, "event_id")) {
			found_event = zcbor_uint32_decode(states, &ack->event_id);
		} else if (text_equals(&key, "status")) {
			struct zcbor_string value;
			if (!zcbor_tstr_decode(states, &value)) {
				return -EBADMSG;
			}
			if (text_equals(&value, "accepted")) {
				ack->accepted = true;
				found_status = true;
			} else if (text_equals(&value, "rejected")) {
				ack->accepted = false;
				found_status = true;
			} else {
				return -EINVAL;
			}
		} else if (text_equals(&key, "audio_key")) {
			if (decode_nullable_text(states, ack->audio_key, sizeof(ack->audio_key)) != 0) {
				return -EBADMSG;
			}
		} else if (text_equals(&key, "error")) {
			if (decode_nullable_text(states, ack->error, sizeof(ack->error)) != 0) {
				return -EBADMSG;
			}
		} else if (!zcbor_any_skip(states, NULL)) {
			return -EBADMSG;
		}
	}
	if (!zcbor_map_end_decode(states) || states[0].payload != states[0].payload_end) {
		return -EBADMSG;
	}
	if (!found_v || version != RING_PROTOCOL_VERSION || !found_kind || !found_boot ||
	    strlen(ack->boot_id) != RING_BOOT_ID_HEX_LEN || !found_event || ack->event_id == 0U ||
	    !found_status) {
		return -EINVAL;
	}
	return 0;
}

int ring_protocol_encode_status(const struct ring_status *status,
				uint8_t *buffer, size_t capacity, size_t *encoded_len)
{
	zcbor_state_t states[ZCBOR_BACKUPS];
	bool ok;

	if (status == NULL || buffer == NULL || encoded_len == NULL ||
	    status->firmware_version == NULL || status->state == NULL || status->battery_pct > 100U) {
		return -EINVAL;
	}
	zcbor_new_encode_state(states, ZCBOR_BACKUPS, buffer, capacity, 0);
	ok = zcbor_map_start_encode(states, 14) &&
	     zcbor_tstr_put_lit(states, "v") && zcbor_uint32_put(states, RING_PROTOCOL_VERSION) &&
	     zcbor_tstr_put_lit(states, "kind") && put_text(states, "ring_status") &&
	     zcbor_tstr_put_lit(states, "firmware_version") &&
	     put_text(states, status->firmware_version) &&
	     zcbor_tstr_put_lit(states, "gesture_profile_version") &&
	     zcbor_uint32_put(states, status->gesture_profile_version) &&
	     zcbor_tstr_put_lit(states, "battery_pct") &&
	     zcbor_uint32_put(states, status->battery_pct) &&
	     zcbor_tstr_put_lit(states, "state") && put_text(states, status->state) &&
	     zcbor_tstr_put_lit(states, "last_error") &&
	     (status->last_error == NULL ? zcbor_nil_put(states, NULL) :
				       put_text(states, status->last_error)) &&
	     zcbor_tstr_put_lit(states, "dropped_samples") &&
	     zcbor_uint32_put(states, status->dropped_samples) &&
	     zcbor_map_end_encode(states, 14);
	return finish_encode(states, buffer, capacity, encoded_len, ok);
}

int ring_protocol_encode_config(const struct ring_config *config,
				uint8_t *buffer, size_t capacity, size_t *encoded_len)
{
	zcbor_state_t states[ZCBOR_BACKUPS];
	bool ok;

	if (config == NULL || buffer == NULL || encoded_len == NULL || config->sensitivity < 1U ||
	    config->sensitivity > 3U) {
		return -EINVAL;
	}
	zcbor_new_encode_state(states, ZCBOR_BACKUPS, buffer, capacity, 0);
	ok = zcbor_map_start_encode(states, 10) &&
	     zcbor_tstr_put_lit(states, "v") && zcbor_uint32_put(states, RING_PROTOCOL_VERSION) &&
	     zcbor_tstr_put_lit(states, "kind") && put_text(states, "ring_config") &&
	     zcbor_tstr_put_lit(states, "gesture_profile_version") &&
	     zcbor_uint32_put(states, config->gesture_profile_version) &&
	     zcbor_tstr_put_lit(states, "sensitivity") &&
	     zcbor_uint32_put(states, config->sensitivity) &&
	     zcbor_tstr_put_lit(states, "raw_imu_enabled") &&
	     zcbor_bool_put(states, config->raw_imu_enabled) &&
	     zcbor_map_end_encode(states, 10);
	return finish_encode(states, buffer, capacity, encoded_len, ok);
}

int ring_protocol_decode_config(const uint8_t *buffer, size_t length, struct ring_config *config)
{
	zcbor_state_t states[ZCBOR_BACKUPS];
	bool found_v = false, found_kind = false, found_profile = false;
	bool found_sensitivity = false, found_raw = false;
	uint32_t version = 0U, profile = 0U, sensitivity = 0U;
	struct zcbor_string key;

	if (buffer == NULL || config == NULL || length == 0U || length > RING_CONFIG_MAX_ENCODED_SIZE) {
		return -EINVAL;
	}
	zcbor_new_decode_state(states, ZCBOR_BACKUPS, buffer, length, 1, NULL, 0);
	if (!zcbor_map_start_decode(states)) {
		return -EBADMSG;
	}
	while (zcbor_tstr_decode(states, &key)) {
		if (text_equals(&key, "v")) {
			found_v = zcbor_uint32_decode(states, &version);
		} else if (text_equals(&key, "kind")) {
			struct zcbor_string value;
			found_kind = zcbor_tstr_decode(states, &value) && text_equals(&value, "ring_config");
		} else if (text_equals(&key, "gesture_profile_version")) {
			found_profile = zcbor_uint32_decode(states, &profile);
		} else if (text_equals(&key, "sensitivity")) {
			found_sensitivity = zcbor_uint32_decode(states, &sensitivity);
		} else if (text_equals(&key, "raw_imu_enabled")) {
			found_raw = zcbor_bool_decode(states, &config->raw_imu_enabled);
		} else if (!zcbor_any_skip(states, NULL)) {
			return -EBADMSG;
		}
	}
	if (!zcbor_map_end_decode(states) || states[0].payload != states[0].payload_end) {
		return -EBADMSG;
	}
	if (!found_v || version != RING_PROTOCOL_VERSION || !found_kind || !found_profile ||
	    profile > UINT8_MAX || !found_sensitivity || sensitivity < 1U || sensitivity > 3U ||
	    !found_raw) {
		return -EINVAL;
	}
	config->gesture_profile_version = (uint8_t)profile;
	config->sensitivity = (uint8_t)sensitivity;
	return 0;
}
