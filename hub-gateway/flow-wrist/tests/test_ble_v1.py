import cbor2

from flow_wear_gateway.model import MusicState, Phase, Snapshot
from flow_wear_gateway.protocol.ble_v1 import decode_command, encode_catalog, encode_snapshot


def test_decode_frozen_command_vectors() -> None:
    energy = bytes.fromhex(
        "a5617601646b696e6467636f6d6d616e64626964182a626f706a7365745f656e657267796576616c756505"
    )
    style = bytes.fromhex(
        "a5617601646b696e6467636f6d6d616e64626964182b626f70697365745f7374796c656576616c756568627265616b696e67"
    )
    assert (decode_command(energy).command_id, decode_command(energy).value) == (42, 5)
    assert (decode_command(style).command_id, decode_command(style).value) == (43, "breaking")


def test_snapshot_matches_ble_v1_schema() -> None:
    snapshot = Snapshot(
        "8f3a19d04b7c221e",
        18,
        42,
        Phase.ACCEPTED,
        True,
        14000,
        MusicState(3, "hiphop", 96),
        MusicState(5, "hiphop", 108),
    )
    decoded = cbor2.loads(encode_snapshot(snapshot))
    assert decoded["ack_id"] == 42
    assert decoded["phase"] == "accepted"
    assert decoded["target"]["energy"] == 5
    assert len(encode_catalog()) <= 512

