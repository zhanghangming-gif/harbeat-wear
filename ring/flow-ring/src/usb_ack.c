#include <errno.h>
#include <stdlib.h>
#include <string.h>

#include <flow_ring/usb_ack.h>

static const char *token_value(const char *line, const char *token)
{
	const char *position = strstr(line, token);

	return position == NULL ? NULL : position + strlen(token);
}

int usb_ack_parse(const char *line, struct usb_ack *ack)
{
	const char *event_text;
	const char *status;
	const char *error;
	char *end;
	unsigned long event_id;
	size_t error_length;

	if (line == NULL || ack == NULL || strstr(line, "ACK") == NULL) {
		return -EINVAL;
	}
	memset(ack, 0, sizeof(*ack));
	event_text = token_value(line, "event_id=");
	status = token_value(line, "status=");
	if (event_text == NULL || status == NULL) {
		return -EINVAL;
	}

	errno = 0;
	event_id = strtoul(event_text, &end, 10);
	if (errno != 0 || end == event_text || event_id == 0UL || event_id > UINT32_MAX) {
		return -ERANGE;
	}
	ack->event_id = (uint32_t)event_id;

	if (strncmp(status, "accepted", strlen("accepted")) == 0) {
		ack->accepted = true;
		return 0;
	}
	if (strncmp(status, "rejected", strlen("rejected")) != 0) {
		return -EINVAL;
	}

	ack->accepted = false;
	error = token_value(line, "error=");
	if (error == NULL || *error == '\0') {
		strcpy(ack->error, "gateway_error");
		return 0;
	}
	error_length = strcspn(error, " \t\r\n");
	if (error_length >= sizeof(ack->error)) {
		error_length = sizeof(ack->error) - 1U;
	}
	memcpy(ack->error, error, error_length);
	ack->error[error_length] = '\0';
	return 0;
}
