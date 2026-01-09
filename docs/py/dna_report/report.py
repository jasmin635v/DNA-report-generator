from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

from .ancestry import read_ancestry_calls
from .report_dict import load_report_dict, policy_for
from .rs_dict import load_rs_dict, pick_best_rule_detail_with_options
from .timeutil import now_iso
from .traits import compute_trait, has_trait


@dataclass
class ReportLine:
    section: str
    priority: int
    key: str
    title: str
    body_lines: List[str]
    important_triggered: bool
    summary_only: bool
    present: bool  # present in DNA for rsID; for computed: True unless "cannot compute"


def build_report_text(
    dna_path: Path,
    rs_dict_path: Path,
    report_dict_path: Path,
    *,
    generated_at: str | None = None,
    allow_complement: bool = False,
) -> str:
    generated_at = generated_at or now_iso()

    calls = read_ancestry_calls(dna_path)
    rs_rules, rs_order = load_rs_dict(rs_dict_path)
    policies = load_report_dict(report_dict_path)

    lines: List[ReportLine] = []
    important: List[str] = []
    skipped_unknown_computed: List[str] = []

    # 1) Computed traits: only those present in report_dict with display=1
    for key, pol in policies.items():
        if not key.startswith("COMPUTED_"):
            continue
        if not pol.display:
            continue
        if not has_trait(key):
            skipped_unknown_computed.append(key)
            continue

        text, intrinsic_important = compute_trait(key, calls)
        section = pol.section or "Computed Traits"
        priority = pol.priority
        forced_important = pol.important

        present = ("cannot compute" not in text.lower())

        important_triggered = present and (forced_important or intrinsic_important)
        if important_triggered:
            important.append(text)

        lines.append(
            ReportLine(
                section=section,
                priority=priority,
                key=key,
                title=key,
                body_lines=[text],
                important_triggered=important_triggered,
                summary_only=pol.summary_only,
                present=present,
            )
        )

    # 2) SNP rules from rs_dict in rs_dict file order (policy overrides ordering/grouping)
    for rsid in rs_order:
        pol = policy_for(rsid, policies)
        if not pol.display:
            continue

        call = calls.get(rsid)
        gt = call["gt"] if call else "NA"
        chrom = call["chrom"] if call else ""
        pos = call["pos"] if call else ""

        rows = rs_rules.get(rsid, [])
        rule, matched_gt, used_complement = pick_best_rule_detail_with_options(
            rows, gt, allow_complement=bool(allow_complement)
        )

        label = rows[0].label if rows else "(no label)"
        category = rows[0].category if rows else "Uncategorized"

        section = pol.section or category or "Uncategorized"
        priority = pol.priority

        loc = f" (chr{chrom}:{pos})" if chrom and pos else ""
        title = f"{label} [{rsid}] = {gt}{loc}"

        body: List[str] = []
        present = (gt != "NA")

        if rule is None:
            body.append("No matching rule in rs_dict.csv for this genotype; add gt=ANY or gt=" + gt)
            important_triggered = present and pol.important
        else:
            body.append(rule.interpretation)
            if used_complement:
                body.append(f"Notes: Matched using complement genotype {matched_gt}; verify strand/orientation if relevant.")
            if rule.notes:
                body.append("Notes: " + rule.notes)
            important_triggered = present and pol.important

        if important_triggered:
            important.append(f"{title} -> {body[0]}")

        lines.append(
            ReportLine(
                section=section,
                priority=priority,
                key=rsid,
                title=title,
                body_lines=body,
                important_triggered=important_triggered,
                summary_only=pol.summary_only,
                present=present,
            )
        )

    # 3) Sort by section then priority then key
    lines.sort(key=lambda x: (x.section.lower(), x.priority, x.key))

    # 4) Render report
    out: List[str] = []
    out.append("============================================================")
    out.append("DNA REPORT")
    out.append(f"Generated:       {generated_at}")
    out.append(f"DNA file:        {dna_path}")
    out.append(f"rs_dict file:    {rs_dict_path}")
    out.append(f"report_dict file:{report_dict_path}")
    out.append("============================================================")
    out.append("")

    out.append(">>> SUMMARY (policy-driven)")
    if skipped_unknown_computed:
        out.append(
            f"NOTE: Skipped {len(skipped_unknown_computed)} computed trait(s) enabled in report_dict.csv with no implementation."
        )
    if important:
        seen = set()
        out.append("Important findings:")
        for x in important:
            if x in seen:
                continue
            seen.add(x)
            out.append(f"- {x}")
    else:
        out.append("Important findings: none (based on report_dict important flags + computed intrinsic flags).")
    out.append("")

    current_section = None
    for item in lines:
        if item.summary_only:
            continue
        if item.section != current_section:
            out.append(f"=== {item.section} ===")
            current_section = item.section
        out.append(f"- {item.title}")
        for bl in item.body_lines:
            out.append(f"  {bl}")
        out.append("")

    present_count = sum(1 for x in lines if x.present and not x.key.startswith("COMPUTED_"))
    missing_count = sum(1 for x in lines if (not x.present) and not x.key.startswith("COMPUTED_"))
    out.append("------------------------------------------------------------")
    out.append(f"Displayed SNP items present: {present_count}")
    out.append(f"Displayed SNP items missing: {missing_count}")
    out.append(f"Displayed computed traits:   {sum(1 for x in lines if x.key.startswith('COMPUTED_'))}")
    out.append("End of report.")
    out.append("============================================================")
    return "\n".join(out)
