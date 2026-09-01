import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import cbor2


GATEWAY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GATEWAY_DIR))

from audio_client import AudioEngineError  # noqa: E402
from ble_gateway_core import BleEventProcessor  # noqa: E402
from ble_protocol import decode_event, decode_status  # noqa: E402
from flow_ring_gateway import BleGateway  # noqa: E402


class FakeAudio:
    def __init__(self):
        self.effects = []
        self.error = None
        self.ready = True
        self.status_calls = 0

    def trigger_effect(self, effect):
        if self.error:
            raise AudioEngineError(self.error)
        self.effects.append(effect)
        return {"ok": True, "effect": effect, "action": "one_shot"}

    def ring_status(self):
        self.status_calls += 1
        return {
            "ok": True,
            "ring_audio_ready": self.ready,
            "missing_effects": [] if self.ready else ["gesture_punch_forward"],
        }


def event_bytes(event_id=1, gesture="punch_forward", boot_id="0123456789abcdef"):
    return cbor2.dumps(
        {
            "v": 1,
            "kind": "gesture_event",
            "boot_id": boot_id,
            "event_id": event_id,
            "gesture": gesture,
            "confidence_q8": 210,
            "battery_pct": 77,
            "uptime_ms": 12345,
            "future_field": "ignored",
        }
    )


class BleProtocolTests(unittest.TestCase):
    def test_event_and_status_decode(self):
        event = decode_event(event_bytes(42, "swipe_side"))
        self.assertEqual(event.event_id, 42)
        self.assertEqual(event.gesture, "swipe_side")
        status = decode_status(
            cbor2.dumps({"v": 1, "kind": "ring_status", "battery_pct": 77})
        )
        self.assertEqual(status["battery_pct"], 77)

    def test_missing_and_out_of_range_fields_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "protocol_error"):
            decode_event(cbor2.dumps({"v": 1, "kind": "gesture_event"}))
        payload = cbor2.loads(event_bytes())
        payload["confidence_q8"] = 256
        with self.assertRaisesRegex(ValueError, "protocol_error"):
            decode_event(cbor2.dumps(payload))


class BleProcessorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.config = {
            "audio_socket": "/unused",
            "audio_timeout_seconds": 0.25,
            "state_path": str(Path(self.temp.name) / "ring.json"),
            "dedupe_cache_size": 128,
            "banks": {
                "performance": {
                    "punch_forward": "snare_impact",
                    "flick_up": "air_horn",
                    "swipe_side": "beat_stutter",
                    "wrist_roll": "bass_drop",
                },
                "dj": {
                    "punch_forward": "bass_drop",
                    "flick_up": "whoosh",
                    "swipe_side": "scratch",
                    "wrist_roll": "spinback",
                },
            },
        }
        self.audio = FakeAudio()
        self.processor = BleEventProcessor(self.config, self.audio)

    def tearDown(self):
        self.temp.cleanup()

    def ack(self, data):
        return cbor2.loads(data)

    def test_success_ack_requires_audio_acceptance(self):
        reply = self.ack(
            self.processor.handle_event("AA:BB:CC:DD:EE:FF", decode_event(event_bytes()))
        )
        self.assertEqual(reply["status"], "accepted")
        self.assertEqual(reply["audio_key"], "snare_impact")
        self.assertEqual(self.audio.effects, ["snare_impact"])
        self.assertEqual(self.audio.status_calls, 0)
        self.assertTrue(self.processor.status["ring_audio_ready"])

    def test_audio_failure_is_rejected(self):
        self.audio.error = "audio_not_ready"
        reply = self.ack(
            self.processor.handle_event("AA:BB:CC:DD:EE:FF", decode_event(event_bytes()))
        )
        self.assertEqual(reply["status"], "rejected")
        self.assertEqual(reply["error"], "audio_not_ready")
        self.assertFalse(self.processor.status["ring_audio_ready"])

    def test_duplicate_is_accepted_without_second_play(self):
        event = decode_event(event_bytes())
        self.processor.handle_event("AA:BB:CC:DD:EE:FF", event)
        reply = self.ack(self.processor.handle_event("AA:BB:CC:DD:EE:FF", event))
        self.assertEqual(reply["status"], "accepted")
        self.assertEqual(reply["error"], "duplicate")
        self.assertEqual(len(self.audio.effects), 1)

    def test_identity_and_boot_id_are_part_of_dedupe_key(self):
        self.processor.handle_event("AA:BB:CC:DD:EE:FF", decode_event(event_bytes()))
        self.processor.handle_event("11:22:33:44:55:66", decode_event(event_bytes()))
        self.processor.handle_event(
            "AA:BB:CC:DD:EE:FF", decode_event(event_bytes(boot_id="fedcba9876543210"))
        )
        self.assertEqual(len(self.audio.effects), 3)

    def test_bank_is_persisted_and_applied(self):
        response = self.processor.control_response({"cmd": "set_bank", "bank": "dj"})
        self.assertTrue(response["ok"])
        self.processor.handle_event(
            "AA:BB:CC:DD:EE:FF", decode_event(event_bytes(2, "flick_up"))
        )
        self.assertEqual(self.audio.effects[-1], "whoosh")
        self.assertEqual(json.loads(Path(self.config["state_path"]).read_text())["bank"], "dj")


class BleDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_identity_is_used_without_scanning(self):
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "ring-device.json"
            state_path.write_text(
                json.dumps({"schema_version": 1, "device_id": "AA:BB:CC:DD:EE:FF"}),
                encoding="utf-8",
            )
            gateway = BleGateway(
                {"device_state_path": str(state_path), "scan_timeout_seconds": 0.01},
                processor=object(),
            )
            with patch(
                "flow_ring_gateway.BleakScanner.discover",
                new=AsyncMock(side_effect=AssertionError("bonded reconnect must not scan")),
            ):
                self.assertEqual(await gateway.find_ring(), "AA:BB:CC:DD:EE:FF")


if __name__ == "__main__":
    unittest.main()
