from __future__ import annotations

from pathlib import Path
from typing import Dict, List


def normalize_genotype(a1: str, a2: str) -> str:
    a1 = (a1 or "").strip().upper()
    a2 = (a2 or "").strip().upper()
    # Common "no call" markers across consumer DNA exports.
    if not a1 or not a2 or a1 in {"-", "0", "NA"} or a2 in {"-", "0", "NA"}:
        return "NA"
    return "/".join(sorted([a1, a2]))


def looks_like_dna_header(parts: List[str]) -> bool:
    return len(parts) >= 2 and parts[0].lower() == "rsid" and parts[1].lower().startswith("chrom")


def read_ancestry_calls(path: Path) -> Dict[str, Dict[str, str]]:
    calls: Dict[str, Dict[str, str]] = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) == 1:
                parts = line.split()
            if len(parts) < 5:
                continue
            if looks_like_dna_header(parts):
                continue

            rsid, chrom, pos, a1, a2 = parts[:5]
            if not rsid.startswith("rs"):
                continue
            calls[rsid] = {"chrom": chrom, "pos": pos, "gt": normalize_genotype(a1, a2)}
    return calls
