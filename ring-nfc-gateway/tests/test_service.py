from flow_ring_nfc.service import NfcGateway


class FakeRingClient:
    def status(self):
        return {"ok": True, "connected": True, "battery_pct": 72}


def make_gateway(tmp_path):
    gateway = NfcGateway(
        {
            "registry_path": str(tmp_path / "rings.json"),
            "event_log_path": str(tmp_path / "events.jsonl"),
            "ring_gateway_socket": str(tmp_path / "ring.sock"),
            "control_socket": str(tmp_path / "nfc.sock"),
            "reader_port": str(tmp_path / "ttyACM*"),
        }
    )
    gateway.ring_client = FakeRingClient()
    return gateway


def test_enrollment_then_scan_returns_registered_and_live_data(tmp_path):
    gateway = make_gateway(tmp_path)
    response = gateway.control_response(
        {
            "cmd": "arm_enrollment",
            "ring_id": "RING-0001",
            "display_name": "Flow Ring 01",
            "ble_identity_address": "F0:10:00:94:15:9E",
            "timeout_seconds": 60,
        }
    )
    assert response["ok"] is True

    event = gateway.handle_uid(
        "04A1B2C3D4E5F6", raw_hex="3034413142324333", encoding="ascii_hex"
    )
    assert event["enrollment"] == "completed"
    assert event["known"] is True
    assert event["ring_id"] == "RING-0001"
    assert event["ring"]["live"]["battery_pct"] == 72

    assert gateway.control_response({"cmd": "get_ring", "ring_id": "RING-0001"})[
        "ring"
    ]["tag_uid"] == "04A1B2C3D4E5F6"


def test_unknown_tag_is_logged_but_not_enrolled(tmp_path):
    gateway = make_gateway(tmp_path)
    event = gateway.handle_uid("04A1B2C3", raw_hex="00", encoding="binary")
    assert event["known"] is False
    assert event["ring_id"] is None
    assert gateway.control_response({"cmd": "list_rings"})["rings"] == []


def test_same_uid_is_debounced(tmp_path):
    gateway = make_gateway(tmp_path)
    assert gateway.handle_uid("04A1B2C3", raw_hex="00", encoding="binary") is not None
    assert gateway.handle_uid("04A1B2C3", raw_hex="00", encoding="binary") is None


def test_second_enrollment_does_not_replace_first(tmp_path):
    gateway = make_gateway(tmp_path)
    first = gateway.control_response({"cmd": "arm_enrollment", "ring_id": "RING-0001"})
    second = gateway.control_response({"cmd": "arm_enrollment", "ring_id": "RING-0002"})
    assert first["ok"] is True
    assert second == {
        "ok": False,
        "error": "enrollment_already_armed",
        "ring_id": "RING-0001",
    }
