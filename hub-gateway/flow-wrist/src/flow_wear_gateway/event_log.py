from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class EventLogger:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.logger = logging.getLogger("flow-wear-gateway")

    def emit(self, event: str, **fields: Any) -> None:
        record = {
            "utc": datetime.now(timezone.utc).isoformat(),
            "monotonic_ms": int(time.monotonic() * 1000),
            "event": event,
            **fields,
        }
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        self.logger.info(line)
        if self.path is not None:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as output:
                    output.write(line + "\n")
            except OSError as exc:
                self.logger.warning("cannot write event log: %s", exc)

