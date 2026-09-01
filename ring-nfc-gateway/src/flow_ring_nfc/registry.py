from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from flow_ring_nfc.protocol import normalize_uid, validate_ring_id


@dataclass(frozen=True)
class RingRecord:
    ring_id: str
    tag_uid: str
    display_name: str
    ble_identity_address: str = ""
    enabled: bool = True

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "RingRecord":
        return cls(
            ring_id=validate_ring_id(str(value.get("ring_id", ""))),
            tag_uid=normalize_uid(str(value.get("tag_uid", "")), numeric_encoding="hex"),
            display_name=str(value.get("display_name", "")) or str(value.get("ring_id", "")),
            ble_identity_address=str(value.get("ble_identity_address", "")),
            enabled=bool(value.get("enabled", True)),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RingRegistry:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._records: dict[str, RingRecord] = {}
        self.load()

    def load(self) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self._records = {}
            return
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise ValueError("unsupported ring registry schema")
        records = [RingRecord.from_dict(item) for item in payload.get("rings", [])]
        if len({record.ring_id for record in records}) != len(records):
            raise ValueError("duplicate ring_id")
        if len({record.tag_uid for record in records}) != len(records):
            raise ValueError("duplicate tag_uid")
        addresses = [record.ble_identity_address for record in records if record.ble_identity_address]
        if len(set(addresses)) != len(addresses):
            raise ValueError("duplicate ble_identity_address")
        self._records = {record.ring_id: record for record in records}

    def list(self) -> list[RingRecord]:
        return sorted(self._records.values(), key=lambda item: item.ring_id)

    def get(self, ring_id: str) -> RingRecord | None:
        return self._records.get(validate_ring_id(ring_id))

    def by_uid(self, tag_uid: str) -> RingRecord | None:
        uid = normalize_uid(tag_uid, numeric_encoding="hex")
        return next((record for record in self._records.values() if record.tag_uid == uid), None)

    def enroll(
        self,
        ring_id: str,
        tag_uid: str,
        *,
        display_name: str = "",
        ble_identity_address: str = "",
    ) -> RingRecord:
        normalized_id = validate_ring_id(ring_id)
        normalized_uid = normalize_uid(tag_uid, numeric_encoding="hex")
        existing_uid = self.by_uid(normalized_uid)
        if existing_uid is not None and existing_uid.ring_id != normalized_id:
            raise ValueError("tag_uid_already_enrolled")
        current = self._records.get(normalized_id)
        if current is not None and current.tag_uid != normalized_uid:
            raise ValueError("ring_id_already_enrolled")
        normalized_address = ble_identity_address.strip().upper()
        address_owner = next(
            (
                item
                for item in self._records.values()
                if normalized_address
                and item.ble_identity_address == normalized_address
                and item.ring_id != normalized_id
            ),
            None,
        )
        if address_owner is not None:
            raise ValueError("ble_identity_address_already_enrolled")
        record = RingRecord(
            normalized_id,
            normalized_uid,
            display_name.strip() or normalized_id,
            normalized_address,
        )
        self._records[normalized_id] = record
        self.save()
        return record

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=f".{self.path.name}.", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as output:
                json.dump(
                    {"schema_version": 1, "rings": [item.to_dict() for item in self.list()]},
                    output,
                    ensure_ascii=False,
                    indent=2,
                )
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.path)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
