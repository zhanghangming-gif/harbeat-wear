#include <errno.h>
#include <stddef.h>
#include <stdint.h>

#include <zephyr/logging/log.h>
#include <zephyr/sys/util.h>

#include <nfc_t2t_lib.h>
#include <nfc/ndef/msg.h>
#include <nfc/ndef/text_rec.h>

#include <flow_ring/ring_nfc.h>

LOG_MODULE_REGISTER(ring_nfc, LOG_LEVEL_INF);

#define RING_NFC_NDEF_BUFFER_SIZE 96U

static const char business_id[] = "RING-0001";
static const uint8_t language_code[] = {'e', 'n'};
static const uint8_t identity_payload[] = "FLOW-RING;v=1;ring_id=RING-0001";
static uint8_t ndef_buffer[RING_NFC_NDEF_BUFFER_SIZE];

static void ring_nfc_callback(void *context, nfc_t2t_event_t event,
			      const uint8_t *data, size_t data_length)
{
	ARG_UNUSED(context);
	ARG_UNUSED(data);
	ARG_UNUSED(data_length);

	switch (event) {
	case NFC_T2T_EVENT_FIELD_ON:
		LOG_INF("NFC_FIELD_ON ring_id=%s", business_id);
		break;
	case NFC_T2T_EVENT_FIELD_OFF:
		LOG_INF("NFC_FIELD_OFF ring_id=%s", business_id);
		break;
	case NFC_T2T_EVENT_DATA_READ:
		LOG_INF("NFC_IDENTITY_READ ring_id=%s", business_id);
		break;
	case NFC_T2T_EVENT_STOPPED:
		LOG_WRN("NFC emulation stopped");
		break;
	case NFC_T2T_EVENT_NONE:
	default:
		break;
	}
}

static int identity_message_encode(uint32_t *encoded_length)
{
	int err;

	NFC_NDEF_TEXT_RECORD_DESC_DEF(identity_record,
				      UTF_8,
				      language_code,
				      sizeof(language_code),
				      identity_payload,
				      sizeof(identity_payload) - 1U);
	NFC_NDEF_MSG_DEF(identity_message, 1);

	err = nfc_ndef_msg_record_add(&NFC_NDEF_MSG(identity_message),
				      &NFC_NDEF_TEXT_RECORD_DESC(identity_record));
	if (err != 0) {
		return err;
	}

	return nfc_ndef_msg_encode(&NFC_NDEF_MSG(identity_message), ndef_buffer,
				   encoded_length);
}

int ring_nfc_init(void)
{
	uint8_t nfcid1[10];
	size_t nfcid1_length = sizeof(nfcid1);
	uint32_t encoded_length = sizeof(ndef_buffer);
	int err;

	err = nfc_t2t_setup(ring_nfc_callback, NULL);
	if (err != 0) {
		return err;
	}

	err = identity_message_encode(&encoded_length);
	if (err != 0) {
		LOG_ERR("NDEF identity encode failed: err=%d", err);
		return err;
	}

	err = nfc_t2t_payload_set(ndef_buffer, encoded_length);
	if (err != 0) {
		LOG_ERR("NDEF identity payload failed: err=%d", err);
		return err;
	}

	err = nfc_t2t_parameter_get(NFC_T2T_PARAM_NFCID1, nfcid1, &nfcid1_length);
	if (err == 0) {
		LOG_HEXDUMP_INF(nfcid1, nfcid1_length, "NFCID1");
	} else {
		LOG_WRN("NFCID1 query failed: err=%d", err);
	}

	err = nfc_t2t_emulation_start();
	if (err != 0) {
		LOG_ERR("NFC emulation start failed: err=%d", err);
		return err;
	}

	LOG_INF("NFC-A Type 2 identity enabled: ring_id=%s ndef_bytes=%u",
		business_id, encoded_length);
	return 0;
}

const char *ring_nfc_business_id(void)
{
	return business_id;
}
