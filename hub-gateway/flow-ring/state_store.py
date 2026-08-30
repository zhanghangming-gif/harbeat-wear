"""Persistent Ring bank selection using atomic replacement."""

import json
import os
from pathlib import Path
import tempfile


BANKS = ("performance", "dj")


class BankStore:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser()
        self.last_error: str | None = None

    def load(self) -> str:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if payload.get("schema_version") != 1 or payload.get("bank") not in BANKS:
                raise ValueError("invalid bank configuration")
            self.last_error = None
            return str(payload["bank"])
        except FileNotFoundError:
            self.last_error = None
            return "performance"
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"bank_config_invalid:{exc}"
            return "performance"

    def save(self, bank: str) -> None:
        if bank not in BANKS:
            raise ValueError("invalid_bank")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(
            prefix=f".{self.path.name}.", dir=str(self.path.parent), text=True
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as output:
                json.dump({"schema_version": 1, "bank": bank}, output, indent=2)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.path)
            self.last_error = None
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
