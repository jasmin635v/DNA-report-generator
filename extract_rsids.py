#!/usr/bin/env python3
"""
Extract distinct rsIDs from rs_dict.csv and report_dict.csv.

Outputs (one rsID per line):
- rsids__rs_dict.txt
- rsids__report_dict.txt
- rsids__union.txt
- rsids__intersection.txt
- rsids__only_rs_dict.txt
- rsids__only_report_dict.txt
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path
from typing import Iterable, Optional

from dna_report.csv_utils import sniff_dialect


_RSID_RE = re.compile(r"^rs(\d+)$", re.IGNORECASE)


def _normalize_rsid(value: str) -> Optional[str]:
    v = (value or "").strip()
    if not v or v.startswith("#"):
        return None
    m = _RSID_RE.match(v)
    if not m:
        return None
    return f"rs{m.group(1)}"


def _rsid_sort_key(rsid: str) -> int:
    m = _RSID_RE.match(rsid)
    if not m:
        return 10**18
    return int(m.group(1))


def _extract_distinct_rsids(path: Path, *, column: str) -> set[str]:
    if not path.exists():
        raise FileNotFoundError(path)

    dialect = sniff_dialect(path)
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError(f"{path} missing header row")
        fields = {name.lower(): name for name in reader.fieldnames}
        if column.lower() not in fields:
            raise ValueError(f"{path} missing required column: {column}")

        col = fields[column.lower()]
        out: set[str] = set()
        for row in reader:
            rsid = _normalize_rsid(row.get(col, ""))
            if rsid:
                out.add(rsid)
        return out


def _write_rsids(path: Path, rsids: Iterable[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rs_list = sorted(set(rsids), key=_rsid_sort_key)
    path.write_text("\n".join(rs_list) + ("\n" if rs_list else ""), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Extract distinct rsIDs from rs_dict.csv and report_dict.csv")
    parser.add_argument("--rs-dict", type=Path, default=Path("rs_dict.csv"), help="Path to rs_dict.csv")
    parser.add_argument("--report-dict", type=Path, default=Path("report_dict.csv"), help="Path to report_dict.csv")
    parser.add_argument("--out-dir", type=Path, default=Path("."), help="Output directory")
    args = parser.parse_args(argv)

    rs_dict_rsids = _extract_distinct_rsids(Path(args.rs_dict), column="rsid")
    report_dict_rsids = _extract_distinct_rsids(Path(args.report_dict), column="key")

    out_dir = Path(args.out_dir)
    out_rs_dict = out_dir / "rsids__rs_dict.txt"
    out_report_dict = out_dir / "rsids__report_dict.txt"
    out_union = out_dir / "rsids__union.txt"
    out_intersection = out_dir / "rsids__intersection.txt"
    out_only_rs_dict = out_dir / "rsids__only_rs_dict.txt"
    out_only_report_dict = out_dir / "rsids__only_report_dict.txt"

    _write_rsids(out_rs_dict, rs_dict_rsids)
    _write_rsids(out_report_dict, report_dict_rsids)
    _write_rsids(out_union, rs_dict_rsids | report_dict_rsids)

    inter = rs_dict_rsids & report_dict_rsids
    only_rs_dict = rs_dict_rsids - report_dict_rsids
    only_report_dict = report_dict_rsids - rs_dict_rsids

    _write_rsids(out_intersection, inter)
    _write_rsids(out_only_rs_dict, only_rs_dict)
    _write_rsids(out_only_report_dict, only_report_dict)

    print(f"rs_dict:     {len(rs_dict_rsids):6d} -> {out_rs_dict}")
    print(f"report_dict: {len(report_dict_rsids):6d} -> {out_report_dict}")
    print(f"union:       {len(rs_dict_rsids | report_dict_rsids):6d} -> {out_union}")
    print(f"intersection:{len(inter):6d} -> {out_intersection}")
    print(f"only rs_dict:{len(only_rs_dict):6d} -> {out_only_rs_dict}")
    print(f"only report: {len(only_report_dict):6d} -> {out_only_report_dict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
