# hg_features: SDK JSON -> feature row.
# The same code must be used for training and for real-time decisions.

import csv
import math
from pathlib import Path

from .adapter import parse_v1
from . import features as f

FEATURES_VERSION = "0.2.0"

META_COLUMNS = ["sid", "attempt", "schema_version", "sdk_version", "features_version", "received_at",
                "label", "source", "subject"]


def label_from_source(source: str) -> str:
    """Label from the entry point: /study -> human, /botlab -> bot, anything else -> unknown."""
    if source.startswith("study:"):
        return "human"
    if source.startswith("botlab:"):
        return "bot"
    return "unknown"


def extract_features(data: dict) -> dict:
    """SDK JSON (dict) -> dict with every feature and flag."""
    s = parse_v1(data)
    row = {}
    for group in (f.keyboard, f.form, f.timing, f.clicks, f.mouse, f.flags):
        row.update(group(s))
    return row


def build_row(data: dict, received_at: str = "", label: str | None = None) -> dict:
    """Full row: metadata + features, in column order.
    Without an explicit label, it is taken from the origin stored by the server (_collect.source)."""
    meta = data.get("meta", {}) or {}
    source = (data.get("_collect", {}) or {}).get("source", "")
    row = {
        "sid": data.get("sid", ""),
        "attempt": data.get("attempt", 1),  # SDK < 1.1 does not send it: always the first attempt
        "schema_version": data.get("v", ""),
        "sdk_version": meta.get("sdk", ""),
        "features_version": FEATURES_VERSION,
        "received_at": received_at,
        "label": label or label_from_source(source),
        "source": source,
        "subject": source.split(":", 1)[1] if ":" in source else "",
    }
    row.update(extract_features(data))
    return row


def _fmt(v):
    if isinstance(v, float):
        return "" if math.isnan(v) else round(v, 4)
    return v


def append_csv(path: Path, row: dict) -> None:
    """Appends a row to the CSV (writes the header if the file is new)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row.keys()))
        if new:
            w.writeheader()
        w.writerow({k: _fmt(v) for k, v in row.items()})
