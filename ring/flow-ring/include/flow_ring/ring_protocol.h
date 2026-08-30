#ifndef FLOW_RING_PROTOCOL_H_
#define FLOW_RING_PROTOCOL_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define RING_PROTOCOL_VERSION 1U
#define RING_BOOT_ID_HEX_LEN 16U
#define RING_EVENT_MAX_ENCODED_SIZE 192U
#define RING_ACK_MAX_ENCODED_SIZE 128U
#define RING_STATUS_MAX_ENCODED_SIZE 256U
#define RING_CONFIG_MAX_ENCODED_SIZE 256U

enum ring_gesture {
	RING_GESTURE_PUNCH_FORWARD,
	RING_GESTURE_FLICK_UP,
	RING_GESTURE_SWIPE_SIDE,
	RING_GESTURE_WRIST_ROLL,
};

struct ring_gesture_event {
	char boot_id[RING_BOOT_ID_HEX_LEN + 1U];
	uint32_t event_id;
	enum ring_gesture gesture;
	uint8_t confidence_q8;
	uint8_t battery_pct;
	uint64_t uptime_ms;
};

struct ring_ack {
	char boot_id[RING_BOOT_ID_HEX_LEN + 1U];
	uint32_t event_id;
	bool accepted;
	char audio_key[32];
	char error[24];
};

struct ring_status {
	const char *firmware_version;
	uint8_t gesture_profile_version;
	uint8_t battery_pct;
	const char *state;
	const char *last_error;
	uint32_t dropped_samples;
};

struct ring_config {
	uint8_t gesture_profile_version;
	uint8_t sensitivity;
	bool raw_imu_enabled;
};

const char *ring_gesture_name(enum ring_gesture gesture);
int ring_protocol_encode_event(const struct ring_gesture_event *event,
			       uint8_t *buffer, size_t capacity, size_t *encoded_len);
int ring_protocol_decode_ack(const uint8_t *buffer, size_t length,
			     struct ring_ack *ack);
int ring_protocol_encode_status(const struct ring_status *status,
				uint8_t *buffer, size_t capacity, size_t *encoded_len);
int ring_protocol_encode_config(const struct ring_config *config,
				uint8_t *buffer, size_t capacity, size_t *encoded_len);
int ring_protocol_decode_config(const uint8_t *buffer, size_t length,
				struct ring_config *config);

#endif /* FLOW_RING_PROTOCOL_H_ */
