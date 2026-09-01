import json

import pytest

from flow_ring_nfc.registry import RingRegistry


def test_enroll_and_reload(tmp_path):
    path = tmp_path / "rings.json"
    registry = RingRegistry(path)
    record = registry.enroll(
        "RING-0001",
        "04A1B2C3D4E5F6",
        display_name="Flow Ring 01",
        ble_identity_address="f0:10:00:94:15:9e",
    )
    assert record.ble_identity_address == "F0:10:00:94:15:9E"
    assert RingRegistry(path).by_uid("04:a1:b2:c3:d4:e5:f6") == record
    assert json.loads(path.read_text())["schema_version"] == 1


def test_uid_and_ring_id_are_one_to_one(tmp_path):
    registry = RingRegistry(tmp_path / "rings.json")
    registry.enroll("RING-0001", "04A1B2C3")
    with pytest.raises(ValueError, match="tag_uid_already_enrolled"):
        registry.enroll("RING-0002", "04A1B2C3")
    with pytest.raises(ValueError, match="ring_id_already_enrolled"):
        registry.enroll("RING-0001", "04A1B2C4")


def test_ble_identity_address_is_one_to_one(tmp_path):
    registry = RingRegistry(tmp_path / "rings.json")
    registry.enroll("RING-0001", "04A1B2C3", ble_identity_address="F0:10:00:94:15:9E")
    with pytest.raises(ValueError, match="ble_identity_address_already_enrolled"):
        registry.enroll("RING-0002", "04A1B2C4", ble_identity_address="F0:10:00:94:15:9E")
