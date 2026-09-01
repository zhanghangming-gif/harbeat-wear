from __future__ import annotations

import argparse
import asyncio
import json
import secrets
from pathlib import Path
from typing import Any

from flow_wear_gateway.config import Settings


async def request(
    socket_path: Path, payload: dict[str, Any], *, timeout: float = 3.0
) -> dict[str, Any]:
    reader, writer = await asyncio.open_unix_connection(str(socket_path))
    writer.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
    await writer.drain()
    line = await asyncio.wait_for(reader.readline(), timeout=timeout)
    writer.close()
    await writer.wait_closed()
    response = json.loads(line.decode("utf-8"))
    if not isinstance(response, dict):
        raise RuntimeError("invalid gateway response")
    return response


def main() -> None:
    parser = argparse.ArgumentParser(description="Flow Wear Gateway control tool")
    parser.add_argument("--socket", type=Path, default=Settings.from_env().control_socket)
    subparsers = parser.add_subparsers(dest="action", required=True)
    subparsers.add_parser("status")
    subparsers.add_parser("doctor")
    subparsers.add_parser("pair")
    unpair = subparsers.add_parser("unpair")
    unpair.add_argument("--device", required=True)
    simulate = subparsers.add_parser(
        "simulate-command", help="exercise the core without a Bluetooth adapter"
    )
    simulate.add_argument("--id", type=int, default=0)
    simulate.add_argument("--op", choices=("set_energy", "set_style"), required=True)
    simulate.add_argument("--value", required=True)
    args = parser.parse_args()
    if args.action == "simulate-command":
        value: int | str = args.value
        if args.op == "set_energy":
            value = int(value)
        payload = {
            "command": "simulate_command",
            "id": args.id or secrets.randbelow(0xFFFFFFFE) + 1,
            "op": args.op,
            "value": value,
        }
    elif args.action == "unpair":
        payload = {"command": "unpair", "device_id": args.device}
    else:
        payload = {"command": args.action}
    try:
        timeout = 135.0 if args.action == "pair" else 3.0
        response = asyncio.run(request(args.socket, payload, timeout=timeout))
    except (ConnectionError, FileNotFoundError) as exc:
        raise SystemExit(f"gateway unavailable: {exc}") from exc
    print(json.dumps(response, ensure_ascii=False, indent=2))
    if not response.get("ok"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
