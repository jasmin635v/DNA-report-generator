from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

from .csv_utils import sniff_dialect


DEFAULT_DISPLAY_IF_MISSING_POLICY = True


@dataclass(frozen=True)
class Policy:
    key: str
    display: bool
    section: str
    priority: int
    important: bool
    summary_only: bool
    notes: str


def to_bool(v: str, default: bool = False) -> bool:
    s = (v or "").strip().lower()
    if s in ("1", "true", "yes", "y", "on"):
        return True
    if s in ("0", "false", "no", "n", "off"):
        return False
    return default


def to_int(v: str, default: int = 10_000) -> int:
    try:
        return int(str(v).strip())
    except Exception:
        return default


def load_report_dict(path: Path) -> Dict[str, Policy]:
    dialect = sniff_dialect(path)
    policies: Dict[str, Policy] = {}

    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError(
                "report_dict.csv missing header. Expected: key,display,section,priority,important,summary_only,notes"
            )

        fields = {name.lower(): name for name in reader.fieldnames}
        if "key" not in fields or "display" not in fields:
            raise ValueError("report_dict.csv must have at least: key,display")

        for row in reader:
            key = (row.get(fields["key"]) or "").strip()
            if not key or key.startswith("#"):
                continue

            display = to_bool(row.get(fields["display"], ""), default=DEFAULT_DISPLAY_IF_MISSING_POLICY)
            section = (row.get(fields.get("section", ""), "") or "").strip()
            priority = to_int(row.get(fields.get("priority", ""), ""), default=10_000)
            important = to_bool(row.get(fields.get("important", ""), ""), default=False)
            summary_only = to_bool(row.get(fields.get("summary_only", ""), ""), default=False)
            notes = (row.get(fields.get("notes", ""), "") or "").strip()

            policies[key] = Policy(
                key=key,
                display=display,
                section=section,
                priority=priority,
                important=important,
                summary_only=summary_only,
                notes=notes,
            )

    return policies


def policy_for(key: str, policies: Dict[str, Policy]) -> Policy:
    if key in policies:
        return policies[key]
    return Policy(
        key=key,
        display=DEFAULT_DISPLAY_IF_MISSING_POLICY,
        section="",
        priority=10_000,
        important=False,
        summary_only=False,
        notes="",
    )

