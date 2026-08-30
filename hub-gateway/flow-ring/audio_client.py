"""Length-prefixed JSON client for the RK3588 Audio Engine."""

import json
import socket
import struct
import time


class AudioEngineError(RuntimeError):
    def __init__(self, code: str, message: str | None = None):
        super().__init__(message or code)
        self.code = code


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    chunks: list[bytes] = []
    remaining = count
    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            raise AudioEngineError("audio_not_ready", "audio socket closed")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


class AudioClient:
    def __init__(self, socket_path: str, timeout_seconds: float = 0.25):
        self.socket_path = socket_path
        self.timeout_seconds = timeout_seconds

    def request(self, payload: dict) -> dict:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        frame = struct.pack(">I", len(body)) + body
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(self.timeout_seconds)
                sock.connect(self.socket_path)
                sock.sendall(frame)
                length = struct.unpack(">I", _recv_exact(sock, 4))[0]
                if length <= 0 or length > 1_048_576:
                    raise AudioEngineError("gateway_error", "invalid audio response length")
                response = json.loads(_recv_exact(sock, length).decode("utf-8"))
        except AudioEngineError:
            raise
        except (OSError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            raise AudioEngineError("audio_not_ready", str(exc)) from exc
        if not isinstance(response, dict):
            raise AudioEngineError("gateway_error", "audio response is not an object")
        return response

    def trigger_effect(self, effect: str) -> dict:
        response = self.request(
            {"cmd": "trigger_effect", "effect": effect, "ts": time.time()}
        )
        if not response.get("ok"):
            error = str(response.get("error") or "audio_not_ready")
            if error in {"sample_missing", "effect_missing", "audio_missing"}:
                error = "audio_missing"
            raise AudioEngineError(error)
        if response.get("action") != "one_shot" or response.get("effect") != effect:
            raise AudioEngineError("gateway_error", "audio engine did not accept one-shot")
        return response

    def ring_status(self) -> dict:
        return self.request({"cmd": "ring_status"})
