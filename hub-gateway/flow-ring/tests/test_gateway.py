import json
from pathlib import Path
import sys
import tempfile
import unittest


GATEWAY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GATEWAY_DIR))

from audio_client import AudioEngineError  # noqa: E402
from ble_gateway_core import BleEventProcessor  # noqa: E402
from protocol import ack_line, parse_usb_event  # noqa: E402
from state_store import BankStore  # noqa: E402
from usb_serial_gateway import UsbGateway, load_config  # noqa: E402


class FakeAudio:
    def __init__(self):
        self.effects = []
        self.error = None

    def trigger_effect(self, effect):
        if self.error:
            raise AudioEngineError(self.error)
        self.effects.append(effect)
        return {"ok": True, "effect": effect, "action": "one_shot"}

    def ring_status(self):
        return {"ok": True, "ring_audio_ready": True, "missing_effects": []}


class ProtocolTests(unittest.TestCase):
    def test_event_parsing_and_ack(self):
        event = parse_usb_event(
            "<inf> app: USB_EVENT kind=gesture_event boot_id=0123456789abcdef "
            "gesture=swipe_side event_id=9 confidence_q8=200 battery_pct=76 "
            "gesture_profile_version=1"
        )
        self.assertEqual(event.gesture, "swipe_side")
        self.assertEqual(event.event_id, 9)
        self.assertEqual(event.boot_id, "0123456789abcdef")
        self.assertEqual(event.gesture_profile_version, 1)
        self.assertEqual(
            ack_line(9, accepted=True, audio_key="beat_stutter"),
            "ACK event_id=9 status=accepted audio_key=beat_stutter\n",
        )

    def test_rejects_out_of_range_event(self):
        with self.assertRaisesRegex(ValueError, "invalid_battery"):
            parse_usb_event(
                "USB_EVENT gesture=flick_up event_id=1 confidence_q8=2 battery_pct=101"
            )


class StoreTests(unittest.TestCase):
    def test_round_trip_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ring.json"
            store = BankStore(path)
            self.assertEqual(store.load(), "performance")
            store.save("dj")
            self.assertEqual(store.load(), "dj")
            path.write_text("not json", encoding="utf-8")
            self.assertEqual(store.load(), "performance")
            self.assertIsNotNone(store.last_error)


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        config = load_config(GATEWAY_DIR / "gateway.json")
        config["state_path"] = str(Path(self.temp.name) / "ring.json")
        config["control_socket"] = str(Path(self.temp.name) / "gateway.sock")
        self.audio = FakeAudio()
        self.gateway = UsbGateway(config, self.audio)
        self.gateway.refresh_audio_status()

    def tearDown(self):
        self.temp.cleanup()

    def event(self, event_id=1, gesture="punch_forward", boot_id="0123456789abcdef"):
        return parse_usb_event(
            f"USB_EVENT boot_id={boot_id} gesture={gesture} event_id={event_id} "
            "confidence_q8=201 battery_pct=75 gesture_profile_version=1"
        )

    def test_audio_success_is_required_before_accepted_ack(self):
        reply = self.gateway.handle_event(self.event())
        self.assertIn("status=accepted", reply)
        self.assertEqual(self.audio.effects, ["snare_impact"])

    def test_audio_failure_returns_rejected(self):
        self.audio.error = "audio_missing"
        reply = self.gateway.handle_event(self.event())
        self.assertIn("status=rejected", reply)
        self.assertIn("error=audio_missing", reply)

    def test_duplicate_does_not_play_twice(self):
        first = self.gateway.handle_event(self.event())
        second = self.gateway.handle_event(self.event())
        self.assertEqual(first, second)
        self.assertEqual(len(self.audio.effects), 1)

    def test_same_event_id_after_ring_reboot_plays_again(self):
        self.gateway.handle_event(self.event(1, boot_id="0123456789abcdef"))
        self.gateway.handle_event(self.event(1, boot_id="fedcba9876543210"))
        self.assertEqual(len(self.audio.effects), 2)

    def test_bank_is_persisted_and_changes_mapping(self):
        response = self.gateway.control_response({"cmd": "set_bank", "bank": "dj"})
        self.assertTrue(response["ok"])
        self.gateway.handle_event(self.event(2, "flick_up"))
        self.assertEqual(self.audio.effects[-1], "whoosh")
        payload = json.loads(Path(self.gateway.config["state_path"]).read_text())
        self.assertEqual(payload["bank"], "dj")

    def test_banks_match_the_product_sound_mapping(self):
        self.assertEqual(
            self.gateway.config["banks"]["performance"],
            {
                "punch_forward": "snare_impact",
                "flick_up": "air_horn",
                "swipe_side": "beat_stutter",
                "wrist_roll": "bass_drop",
            },
        )
        self.assertEqual(
            self.gateway.config["banks"]["dj"],
            {
                "punch_forward": "bass_drop",
                "flick_up": "whoosh",
                "swipe_side": "scratch",
                "wrist_roll": "spinback",
            },
        )

    def test_shared_config_remains_ble_compatible(self):
        self.assertEqual(
            self.gateway.config["device_state_path"],
            "/home/cat/cypher/config/ring-device.json",
        )
        self.assertEqual(
            self.gateway.config["reconnect_schedule_seconds"],
            [1, 2, 4, 8, 10],
        )
        self.assertTrue(self.gateway.config["pair"])

    def test_reconnect_clears_only_the_stale_disconnect_error(self):
        processor = BleEventProcessor(self.gateway.config, self.audio)
        processor.set_connection(connected=False)
        self.assertEqual(processor.status["last_error"], "disconnected")

        processor.set_connection(
            connected=True,
            paired=True,
            device_id="F0:10:00:94:15:9E",
        )
        self.assertIsNone(processor.status["last_error"])

        processor.update_ring_status({"last_error": "disconnected"})
        self.assertIsNone(processor.status["last_error"])

        processor.status["last_error"] = "audio_missing"
        processor.set_connection(connected=True, paired=True)
        self.assertEqual(processor.status["last_error"], "audio_missing")


if __name__ == "__main__":
    unittest.main()
