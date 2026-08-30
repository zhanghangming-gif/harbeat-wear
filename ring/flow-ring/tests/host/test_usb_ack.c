#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>

#include <flow_ring/usb_ack.h>

static void test_accepted_ack(void)
{
	struct usb_ack ack;

	assert(usb_ack_parse("ACK event_id=42 status=accepted audio_key=air_horn", &ack) == 0);
	assert(ack.event_id == 42U);
	assert(ack.accepted);
	assert(ack.error[0] == '\0');
}

static void test_rejected_ack(void)
{
	struct usb_ack ack;

	assert(usb_ack_parse("ACK event_id=7 status=rejected error=audio_missing", &ack) == 0);
	assert(ack.event_id == 7U);
	assert(!ack.accepted);
	assert(strcmp(ack.error, "audio_missing") == 0);
}

static void test_invalid_ack(void)
{
	struct usb_ack ack;

	assert(usb_ack_parse("noise", &ack) == -EINVAL);
	assert(usb_ack_parse("ACK event_id=0 status=accepted", &ack) == -ERANGE);
	assert(usb_ack_parse("ACK event_id=3 status=unknown", &ack) == -EINVAL);
}

int main(void)
{
	test_accepted_ack();
	test_rejected_ack();
	test_invalid_ack();
	puts("Flow Ring host tests passed");
	return 0;
}
