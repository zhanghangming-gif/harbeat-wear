#ifndef FLOW_RING_BLE_H_
#define FLOW_RING_BLE_H_

#include <stdbool.h>
#include <stdint.h>

#include <flow_ring/ring_protocol.h>

enum ring_ble_event_type {
	RING_BLE_EVENT_CONNECTED,
	RING_BLE_EVENT_DISCONNECTED,
	RING_BLE_EVENT_INDICATION_CONFIRMED,
	RING_BLE_EVENT_INDICATION_FAILED,
	RING_BLE_EVENT_ACK,
};

struct ring_ble_event {
	enum ring_ble_event_type type;
	struct ring_ack ack;
};

typedef void (*ring_ble_event_handler_t)(const struct ring_ble_event *event);

int ring_ble_init(ring_ble_event_handler_t handler);
bool ring_ble_is_ready(void);
int ring_ble_send_gesture(enum ring_gesture gesture, uint8_t confidence_q8,
			  uint8_t battery_pct, struct ring_gesture_event *sent_event);
int ring_ble_retry_pending(void);
void ring_ble_clear_pending(void);
void ring_ble_update_status(const struct ring_status *status);
void ring_ble_update_battery(uint8_t battery_pct);
const char *ring_ble_device_name(void);
const char *ring_ble_boot_id(void);

#endif /* FLOW_RING_BLE_H_ */
