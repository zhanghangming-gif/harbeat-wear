from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import time
from pathlib import Path
from typing import Any


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError("gateway disconnected")
        data.extend(chunk)
    return bytes(data)


def request(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(3)
        sock.connect(str(path))
        sock.sendall(struct.pack(">I", len(body)) + body)
        length = struct.unpack(">I", _recv_exact(sock, 4))[0]
        return json.loads(_recv_exact(sock, length).decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Control the Flow Ring NFC gateway")
    parser.add_argument("--socket", type=Path, default=Path("/run/flow-ring-nfc/gateway.sock"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("list")
    get = commands.add_parser("get")
    get.add_argument("ring_id")
    enroll = commands.add_parser("enroll")
    enroll.add_argument("--ring-id", default="RING-0001")
    enroll.add_argument("--name", default="Flow Ring 01")
    enroll.add_argument("--ble-address", default="")
    enroll.add_argument("--timeout", type=int, default=60)
    enroll.add_argument(
        "--no-wait",
        action="store_true",
        help="arm enrollment and return immediately instead of waiting for a tag",
    )
    commands.add_parser("cancel-enroll")
    args = parser.parse_args()

    if args.command == "list":
        payload = {"cmd": "list_rings"}
    elif args.command == "get":
        payload = {"cmd": "get_ring", "ring_id": args.ring_id}
    elif args.command == "enroll":
        payload = {
            "cmd": "arm_enrollment",
            "ring_id": args.ring_id,
            "display_name": args.name,
            "ble_identity_address": args.ble_address,
            "timeout_seconds": args.timeout,
        }
    elif args.command == "cancel-enroll":
        payload = {"cmd": "cancel_enrollment"}
    else:
        payload = {"cmd": "status"}
    baseline_event_id = None
    if args.command == "enroll" and not args.no_wait:
        baseline = request(args.socket, {"cmd": "status"}).get("last_scan")
        if isinstance(baseline, dict):
            baseline_event_id = baseline.get("event_id")
    response = request(args.socket, payload)
    if args.command == "enroll" and response.get("ok") and not args.no_wait:
        wait_seconds = int(response["timeout_seconds"])
        print(
            f"等待 {args.ring_id} 靠近读卡器，最长 {wait_seconds} 秒……",
            file=sys.stderr,
            flush=True,
        )
        deadline = time.monotonic() + wait_seconds
        try:
            while time.monotonic() < deadline:
                time.sleep(0.25)
                current = request(args.socket, {"cmd": "status"})
                event = current.get("last_scan")
                if (
                    isinstance(event, dict)
                    and event.get("event_id") != baseline_event_id
                    and event.get("ring_id") == args.ring_id.upper()
                    and event.get("enrollment") == "completed"
                ):
                    response = {
                        "ok": True,
                        "enrolled": True,
                        "ring_id": event["ring_id"],
                        "tag_uid": event["tag_uid"],
                        "ring": event["ring"],
                    }
                    break
            else:
                request(args.socket, {"cmd": "cancel_enrollment"})
                response = {
                    "ok": False,
                    "error": "enrollment_timeout",
                    "ring_id": args.ring_id.upper(),
                }
        except KeyboardInterrupt:
            request(args.socket, {"cmd": "cancel_enrollment"})
            raise SystemExit("注册已取消") from None
    print(json.dumps(response, ensure_ascii=False, indent=2))
    if not response.get("ok"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
