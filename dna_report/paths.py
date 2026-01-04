from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Optional


DNA_DIR = Path("dna")
REPORTS_DIR = Path("reports")
SUMMARIES_DIR = Path("summaries")


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", text).strip("_")


def slugify_model_name(name: str) -> str:
    # Make a safe filename chunk like "deepseek-r1_8b" from "deepseek-r1:8b"
    return slugify(name.replace(":", "_"))


def dna_tag_from_path(dna_path: Path) -> str:
    """
    Return a stable, filename-safe tag for a DNA raw file.

    - If the file is inside ./dna/, use its path relative to ./dna (without extension),
      with separators mapped to "__" (e.g. dna/jc/AncestryDNA.txt -> jc__AncestryDNA).
    - Otherwise, use its path relative to cwd (when possible) with the same rule.
    """
    p = Path(dna_path)
    try:
        p = p.resolve()
    except Exception:
        pass

    rel: Optional[Path] = None
    try:
        rel = p.relative_to(DNA_DIR.resolve())
    except Exception:
        rel = None

    if rel is None:
        try:
            rel = p.relative_to(Path(".").resolve())
        except Exception:
            rel = None

    if rel is not None:
        rel_no_suffix = rel.with_suffix("")
        parts = [slugify(part) for part in rel_no_suffix.parts if slugify(part)]
        tag = "__".join(parts)
        if tag:
            return tag

    tag = slugify(p.stem)
    return tag or "dna"


def first_existing(paths: Iterable[Path]) -> Optional[Path]:
    for p in paths:
        if p.exists():
            return p
    return None


def default_dna_file() -> Path:
    candidates = [
        DNA_DIR / "AncestryDNA.txt",
        Path("AncestryDNA.txt"),
    ]
    hit = first_existing(candidates)
    if hit:
        return hit

    # Try "any .txt in dna/" (newest first).
    if DNA_DIR.exists():
        txts = [p for p in DNA_DIR.rglob("*.txt") if p.is_file()]
        if txts:
            return max(txts, key=lambda p: p.stat().st_mtime)

    # Last resort: find AncestryDNA.txt anywhere under cwd (newest).
    matches = [p for p in Path(".").rglob("AncestryDNA.txt") if p.is_file()]
    if matches:
        return max(matches, key=lambda p: p.stat().st_mtime)

    raise FileNotFoundError(
        "Could not find an AncestryDNA raw file. Place it at "
        "'dna/AncestryDNA.txt' (preferred) or './AncestryDNA.txt', "
        "or pass --dna PATH."
    )


def latest_report(reports_dir: Path = REPORTS_DIR) -> Optional[Path]:
    if not reports_dir.exists():
        return None
    candidates = [p for p in reports_dir.rglob("dna_report__*.txt") if p.is_file()]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def report_tag_from_path(report_path: Path) -> str:
    stem = report_path.stem
    prefix = "dna_report__"
    if stem.startswith(prefix) and len(stem) > len(prefix):
        return stem[len(prefix) :]
    return slugify(stem) or "report"
