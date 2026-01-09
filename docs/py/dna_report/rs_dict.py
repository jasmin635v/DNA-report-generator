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


_COMPLEMENT = {"A": "T", "T": "A", "C": "G", "G": "C"}


def _normalize_rule_gt(gt: str) -> str:
    gt = (gt or "").strip().upper()
    if not gt:
        return ""
    if gt in {"ANY", "MISSING"}:
        return gt
    if "/" in gt:
        parts = [p.strip().upper() for p in gt.split("/") if p.strip()]
        if len(parts) == 2:
            return "/".join(sorted(parts))
    return gt


def _complement_genotype(gt: str) -> str:
    parts = [p.strip().upper() for p in (gt or "").split("/") if p.strip()]
    if len(parts) != 2:
        return gt
    comp = [_COMPLEMENT.get(a, a) for a in parts]
    return "/".join(sorted(comp))


def _alleles_in_rules(rows: List[DictRow]) -> set[str]:
    alleles: set[str] = set()
    for r in rows:
        if not r.gt or r.gt in {"ANY", "MISSING"}:
            continue
        if "/" not in r.gt:
            continue
        a, b = (r.gt.split("/") + ["", ""])[:2]
        if a:
            alleles.add(a)
        if b:
            alleles.add(b)
    return alleles


def pick_best_rule_detail(rows: List[DictRow], genotype: str) -> Tuple[Optional[DictRow], str, bool]:
    """
    Pick the best rule for a genotype.

    Returns (rule, matched_genotype, used_complement).
    """
    return pick_best_rule_detail_with_options(rows, genotype)


def pick_best_rule_detail_with_options(
    rows: List[DictRow],
    genotype: str,
    *,
    allow_complement: bool = False,
) -> Tuple[Optional[DictRow], str, bool]:
    """
    Pick the best rule for a genotype.

    Returns (rule, matched_genotype, used_complement).
    """
    genotype = (genotype or "").strip().upper()
    if genotype != "NA":
        for r in rows:
            if r.gt == genotype:
                return r, genotype, False

        if allow_complement:
            # Strand/orientation safety net:
            # Only try complementing if the observed alleles aren't present in the rule table's allele set.
            # This avoids guessing for palindromic cases where A<->T or C<->G flips are ambiguous.
            gt_alleles = set(genotype.split("/")) if "/" in genotype else {genotype}
            rule_alleles = _alleles_in_rules(rows)
            if rule_alleles and not gt_alleles.issubset(rule_alleles):
                comp = _complement_genotype(genotype)
                if comp and comp != genotype:
                    for r in rows:
                        if r.gt == comp:
                            return r, comp, True

        for r in rows:
            if r.gt == "ANY":
                return r, "ANY", False
        return None, "", False

    for r in rows:
        if r.gt == "MISSING":
            return r, "MISSING", False
    for r in rows:
        if r.gt == "ANY":
            return r, "ANY", False
    return None, "", False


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
                gt=_normalize_rule_gt(row.get(fields["gt"]) or ""),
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
    rule, _, _ = pick_best_rule_detail_with_options(rows, genotype, allow_complement=False)
    return rule
