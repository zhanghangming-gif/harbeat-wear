#include <errno.h>

#include <zephyr/ztest.h>

#include <flow_ring/usb_ack.h>

ZTEST(usb_ack, test_accepted_ack)
{
	struct usb_ack ack;

	zassert_ok(usb_ack_parse(
		"ACK event_id=42 status=accepted audio_key=snare_impact", &ack));
	zassert_equal(ack.event_id, 42U);
	zassert_true(ack.accepted);
	zassert_str_equal(ack.error, "");
}

ZTEST(usb_ack, test_rejected_ack_preserves_error)
{
	struct usb_ack ack;

	zassert_ok(usb_ack_parse(
		"ACK event_id=9 status=rejected error=audio_missing", &ack));
	zassert_equal(ack.event_id, 9U);
	zassert_false(ack.accepted);
	zassert_str_equal(ack.error, "audio_missing");
}

ZTEST(usb_ack, test_rejected_without_error_uses_gateway_error)
{
	struct usb_ack ack;

	zassert_ok(usb_ack_parse("ACK event_id=7 status=rejected", &ack));
	zassert_str_equal(ack.error, "gateway_error");
}

ZTEST(usb_ack, test_invalid_or_zero_event_id_is_rejected)
{
	struct usb_ack ack;

	zassert_equal(usb_ack_parse("ACK status=accepted", &ack), -EINVAL);
	zassert_equal(usb_ack_parse("ACK event_id=0 status=accepted", &ack), -ERANGE);
	zassert_equal(usb_ack_parse("ACK event_id=nope status=accepted", &ack), -ERANGE);
}

ZTEST(usb_ack, test_unknown_status_is_rejected)
{
	struct usb_ack ack;

	zassert_equal(usb_ack_parse("ACK event_id=1 status=maybe", &ack), -EINVAL);
}

ZTEST_SUITE(usb_ack, NULL, NULL, NULL, NULL, NULL);
