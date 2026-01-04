from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .csv_utils import sniff_dialect


@dataclass(frozen=True)
class DictRow:
    rsid: str
    label: str
    category: str
    gt: str
    interpretation: str
    notes: str


def load_rs_dict(path: Path) -> Tuple[Dict[str, List[DictRow]], List[str]]:
    dialect = sniff_dialect(path)
    rules: Dict[str, List[DictRow]] = {}
    order: List[str] = []

    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError("rs_dict.csv missing header. Expected: rsid,label,category,gt,interpretation,notes")

        fields = {name.lower(): name for name in reader.fieldnames}
        for req in ["rsid", "label", "gt", "interpretation"]:
            if req not in fields:
                raise ValueError(f"rs_dict.csv missing required column: {req}")

        for row in reader:
            rsid = (row.get(fields["rsid"]) or "").strip()
            if not rsid or rsid.startswith("#"):
                continue

            d = DictRow(
                rsid=rsid,
                label=(row.get(fields["label"]) or "").strip() or "(no label)",
                category=(row.get(fields.get("category", ""), "") or "").strip(),
                gt=((row.get(fields["gt"]) or "").strip().upper()),
                interpretation=(row.get(fields["interpretation"]) or "").strip(),
                notes=(row.get(fields.get("notes", ""), "") or "").strip(),
            )
            if not d.gt or not d.interpretation:
                continue

            if rsid not in rules:
                rules[rsid] = []
                order.append(rsid)
            rules[rsid].append(d)

    return rules, order


def pick_best_rule(rows: List[DictRow], genotype: str) -> Optional[DictRow]:
    if genotype != "NA":
        for r in rows:
            if r.gt == genotype:
                return r
        for r in rows:
            if r.gt == "ANY":
                return r
        return None

    for r in rows:
        if r.gt == "MISSING":
            return r
    for r in rows:
        if r.gt == "ANY":
            return r
    return None

