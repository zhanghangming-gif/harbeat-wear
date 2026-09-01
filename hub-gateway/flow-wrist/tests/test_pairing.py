from flow_wear_gateway.pairing import PairingCandidate, reconnect_delay, select_candidate
from flow_wear_gateway.protocol.ble_v1 import FLOW_SERVICE_UUID


def test_pairing_selects_strongest_eligible_wrist() -> None:
    candidates = [
        PairingCandidate("/wrong", "OTHER", "01", -5, (FLOW_SERVICE_UUID,)),
        PairingCandidate("/weak", "FLOW-WRIST-0001", "02", -70, (FLOW_SERVICE_UUID,)),
        PairingCandidate("/strong", "FLOW-WRIST-0002", "03", -40, (FLOW_SERVICE_UUID,)),
    ]
    assert select_candidate(candidates).object_path == "/strong"  # type: ignore[union-attr]


def test_reconnect_backoff_is_capped() -> None:
    assert [reconnect_delay(i, jitter=False) for i in range(7)] == [1, 2, 4, 8, 15, 15, 15]

