from __future__ import annotations

import csv
from pathlib import Path


def sniff_dialect(path: Path) -> csv.Dialect:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        sample = f.read(4096)
    try:
        return csv.Sniffer().sniff(sample, delimiters=[",", "\t", ";"])
    except csv.Error:
        return csv.get_dialect("excel")

