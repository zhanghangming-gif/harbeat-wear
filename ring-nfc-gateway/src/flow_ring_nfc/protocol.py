from __future__ import annotations

import re
from dataclasses import dataclass

RING_ID_RE = re.compile(r"RING-[A-Z0-9]{4,16}\Z")
_LABELED_RE = re.compile(
    r"(?:UID|CARD(?:_?ID)?|TAG(?:_?ID)?|ID)\s*[:=]\s*"
    r"(?P<value>(?:0x)?[0-9A-Fa-f][0-9A-Fa-f:\- ]{5,31}|[0-9]{1,24})",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ReaderRecord:
    tag_uid: str
    raw_hex: str
    encoding: str


def validate_ring_id(value: str) -> str:
    ring_id = value.strip().upper()
    if RING_ID_RE.fullmatch(ring_id) is None:
        raise ValueError("ring_id must match RING-[A-Z0-9]{4,16}")
    return ring_id


def normalize_uid(value: str | bytes, *, numeric_encoding: str = "decimal") -> str:
    if isinstance(value, bytes):
        if not 4 <= len(value) <= 10:
            raise ValueError("UID must contain 4 to 10 bytes")
        return value.hex().upper()

    candidate = value.strip()
    if not candidate:
        raise ValueError("empty UID")
    if candidate.lower().startswith("0x"):
        candidate = candidate[2:]
        numeric_encoding = "hex"

    has_hex_marker = bool(re.search(r"[A-Fa-f:\- ]", candidate))
    compact = re.sub(r"[:\-\s]", "", candidate)
    if not compact:
        raise ValueError("empty UID")

    if compact.isdecimal() and not has_hex_marker and numeric_encoding == "decimal":
        number = int(compact, 10)
        if number <= 0:
            raise ValueError("decimal UID must be positive")
        width = max(4, (number.bit_length() + 7) // 8)
        if width > 10:
            raise ValueError("UID must contain at most 10 bytes")
        return number.to_bytes(width, "big").hex().upper()

    if re.fullmatch(r"[0-9A-Fa-f]+", compact) is None:
        raise ValueError("UID is not hexadecimal")
    if len(compact) % 2:
        compact = "0" + compact
    if not 8 <= len(compact) <= 20:
        raise ValueError("UID must contain 4 to 10 bytes")
    return compact.upper()


def parse_reader_record(raw: bytes, *, plain_numeric_encoding: str = "decimal") -> ReaderRecord:
    payload = raw.strip(b"\x00\r\n\t ")
    if not payload:
        raise ValueError("empty reader record")

    try:
        text = payload.decode("ascii")
    except UnicodeDecodeError:
        uid = normalize_uid(payload)
        return ReaderRecord(uid, raw.hex().upper(), "binary")

    match = _LABELED_RE.search(text)
    candidate = match.group("value") if match else text.strip()
    candidate = candidate.strip().rstrip(";,.")
    uid = normalize_uid(candidate, numeric_encoding=plain_numeric_encoding)
    encoding = "ascii_decimal" if candidate.isdecimal() and plain_numeric_encoding == "decimal" else "ascii_hex"
    return ReaderRecord(uid, raw.hex().upper(), encoding)
