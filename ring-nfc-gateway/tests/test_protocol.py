import pytest

from flow_ring_nfc.protocol import parse_reader_record, validate_ring_id


@pytest.mark.parametrize(
    ("raw", "expected", "encoding"),
    [
        (b"UID=04:A1:B2:C3:D4:E5:F6\r\n", "04A1B2C3D4E5F6", "ascii_hex"),
        (b"04A1B2C3\n", "04A1B2C3", "ascii_hex"),
        (b"CARD ID: 1234567890\r\n", "499602D2", "ascii_decimal"),
        (bytes.fromhex("04 A1 B2 C3 D4 E5 F6"), "04A1B2C3D4E5F6", "binary"),
    ],
)
def test_parse_reader_record(raw, expected, encoding):
    record = parse_reader_record(raw)
    assert record.tag_uid == expected
    assert record.encoding == encoding


def test_invalid_uid_is_rejected():
    with pytest.raises(ValueError):
        parse_reader_record(b"hello\n")


def test_ring_id_contract():
    assert validate_ring_id("ring-0001") == "RING-0001"
    with pytest.raises(ValueError):
        validate_ring_id("ring-1")
