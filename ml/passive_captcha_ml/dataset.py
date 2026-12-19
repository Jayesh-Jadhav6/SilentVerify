"""Load the v1 prototype's CSV and tag every row with where it came from."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pandas as pd

LEGACY_HEADER = [
    "userAgent", "language", "screenWidth", "screenHeight", "timeOnPage",
    "mouseMoves", "clicks", "scrolls", "label",
]

BOT_UA = "FakeBotAgent/1.0"
SIMULATED_HUMAN_UAS = frozenset({
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
})

COLUMNS = [
    "timestamp", "user_agent", "language", "screen_w", "screen_h", "page_ms",
    "moves", "clicks", "scrolls", "label", "source",
]


def _source(label: int, ua: str) -> str:
    if label == 0:
        return "simulated_bot" if ua == BOT_UA else "suspect"
    if ua == BOT_UA:
        return "suspect"
    if ua in SIMULATED_HUMAN_UAS:
        return "simulated_human"
    return "real_human"


def _events(raw: str) -> list[dict]:
    if not raw:
        return []
    value = json.loads(raw)
    return value if isinstance(value, list) else []


def _int_or_none(raw: str) -> int | None:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def load_legacy_csv(path: str | Path) -> pd.DataFrame:
    """Read the legacy CSV (9- or 10-field rows) into a typed, provenance-tagged frame."""
    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
    records = []
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        if header != LEGACY_HEADER:
            raise ValueError(f"unexpected legacy header: {header}")
        for fields in reader:
            if not fields:
                continue
            timestamp = None
            if len(fields) == len(LEGACY_HEADER) + 1:
                timestamp, fields = fields[0], fields[1:]
            elif len(fields) != len(LEGACY_HEADER):
                raise ValueError(f"row has {len(fields)} fields, expected 9 or 10")
            row = dict(zip(LEGACY_HEADER, fields, strict=True))
            label = {"human": 1, "bot": 0}[row["label"]]
            ua = row["userAgent"]
            records.append({
                "timestamp": timestamp,
                "user_agent": ua,
                "language": row["language"],
                "screen_w": _int_or_none(row["screenWidth"]),
                "screen_h": _int_or_none(row["screenHeight"]),
                "page_ms": int(round(float(row["timeOnPage"] or 0) * 1000)),
                "moves": _events(row["mouseMoves"]),
                "clicks": _events(row["clicks"]),
                "scrolls": _events(row["scrolls"]),
                "label": label,
                "source": _source(label, ua),
            })
    return pd.DataFrame.from_records(records, columns=COLUMNS)
