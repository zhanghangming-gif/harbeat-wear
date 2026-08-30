#ifndef FLOW_RING_USB_ACK_H_
#define FLOW_RING_USB_ACK_H_

#include <stdbool.h>
#include <stdint.h>

#define USB_ACK_ERROR_MAX 32

struct usb_ack {
	uint32_t event_id;
	bool accepted;
	char error[USB_ACK_ERROR_MAX];
};

int usb_ack_parse(const char *line, struct usb_ack *ack);

#endif /* FLOW_RING_USB_ACK_H_ */
