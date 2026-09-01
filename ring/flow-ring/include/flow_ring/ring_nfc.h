#ifndef FLOW_RING_RING_NFC_H
#define FLOW_RING_RING_NFC_H

#ifdef __cplusplus
extern "C" {
#endif

/** Initialize the read-only Flow Ring NFC identity tag. */
int ring_nfc_init(void);

/** Return the protocol-v1 business identifier encoded in the NDEF record. */
const char *ring_nfc_business_id(void);

#ifdef __cplusplus
}
#endif

#endif /* FLOW_RING_RING_NFC_H */
