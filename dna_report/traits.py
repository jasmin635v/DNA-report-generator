from __future__ import annotations

from typing import Callable, Dict, Tuple


Calls = Dict[str, Dict[str, str]]
ComputedTrait = Callable[[Calls], Tuple[str, bool]]


def get_gt(calls: Calls, rsid: str) -> str:
    return calls.get(rsid, {}).get("gt", "NA")


def compute_apoe(calls: Calls) -> Tuple[str, bool]:
    g429 = get_gt(calls, "rs429358")
    g741 = get_gt(calls, "rs7412")
    if g429 == "NA" or g741 == "NA":
        return ("APOE: cannot compute (missing rs429358 and/or rs7412).", False)

    a429 = g429.split("/")
    a741 = g741.split("/")

    possible = set()
    for x in a429:
        for y in a741:
            if x == "T" and y == "T":
                possible.add("ε2")
            elif x == "T" and y == "C":
                possible.add("ε3")
            elif x == "C" and y == "C":
                possible.add("ε4")
            else:
                possible.add("unknown")

    if "unknown" in possible and len(possible) > 1:
        possible.remove("unknown")

    genotype = None
    if possible == {"ε3"}:
        genotype = "ε3/ε3"
    elif possible == {"ε4"}:
        genotype = "ε4/ε4"
    elif possible == {"ε2"}:
        genotype = "ε2/ε2"
    elif possible == {"ε2", "ε3"}:
        genotype = "ε2/ε3"
    elif possible == {"ε3", "ε4"}:
        genotype = "ε3/ε4"
    elif possible == {"ε2", "ε4"}:
        genotype = "ε2/ε4"

    if genotype:
        return (f"APOE: {genotype} (rs429358={g429}, rs7412={g741}).", ("ε4" in genotype))

    return (f"APOE: ambiguous/unusual (rs429358={g429}, rs7412={g741}; possible={sorted(possible)}).", True)


def compute_cyp2c19(calls: Calls) -> Tuple[str, bool]:
    g2 = get_gt(calls, "rs4244285")  # *2 LoF A
    g3 = get_gt(calls, "rs4986893")  # *3 LoF A
    g17 = get_gt(calls, "rs12248560")  # *17 GoF T

    if g2 == "NA" and g3 == "NA" and g17 == "NA":
        return ("CYP2C19: cannot compute (missing *2/*3/*17 markers).", False)

    def count(gt: str, allele: str) -> int:
        if gt == "NA":
            return 0
        return sum(1 for a in gt.split("/") if a == allele)

    lof = count(g2, "A") + count(g3, "A")
    gof = count(g17, "T")
    detail = f"(rs4244285={g2}, rs4986893={g3}, rs12248560={g17})"

    if lof >= 2:
        return (f"CYP2C19: poor-metabolizer tendency (2 LoF alleles) {detail}", True)
    if lof == 1 and gof == 0:
        return (f"CYP2C19: intermediate tendency (1 LoF allele) {detail}", True)
    if lof == 1 and gof >= 1:
        return (f"CYP2C19: mixed LoF + *17 {detail}", True)
    if lof == 0 and gof >= 2:
        return (f"CYP2C19: rapid/ultrarapid tendency (2 *17 alleles) {detail}", False)
    if lof == 0 and gof == 1:
        return (f"CYP2C19: rapid tendency (1 *17 allele) {detail}", False)
    return (f"CYP2C19: typical tendency at these markers {detail}", False)


def compute_hfe(calls: Calls) -> Tuple[str, bool]:
    g_c282y = get_gt(calls, "rs1800562")  # A risk
    g_h63d = get_gt(calls, "rs1799945")  # G risk
    if g_c282y == "NA" and g_h63d == "NA":
        return ("HFE: cannot compute (missing rs1800562 and rs1799945).", False)

    def count(gt: str, allele: str) -> int:
        if gt == "NA":
            return 0
        return sum(1 for a in gt.split("/") if a == allele)

    c282y = count(g_c282y, "A")
    h63d = count(g_h63d, "G")
    detail = f"(rs1800562={g_c282y}, rs1799945={g_h63d})"

    if c282y == 2:
        return (f"HFE: C282Y homozygous; higher iron overload risk; labs are the reality check {detail}", True)
    if c282y == 1 and h63d >= 1:
        return (
            f"HFE: possible compound heterozygote (C282Y + H63D); increased iron loading tendency {detail}",
            True,
        )
    if c282y == 1 and h63d == 0:
        return (f"HFE: C282Y carrier; usually mild alone {detail}", False)
    if c282y == 0 and h63d == 2:
        return (f"HFE: H63D homozygous; mild-to-moderate tendency in some {detail}", False)
    if c282y == 0 and h63d == 1:
        return (f"HFE: H63D carrier; usually mild alone {detail}", False)
    if c282y == 0 and h63d == 0:
        return (f"HFE: no common C282Y/H63D risk alleles at these markers {detail}", False)

    return (f"HFE: unusual combination {detail}", True)


TRAITS: Dict[str, ComputedTrait] = {
    "COMPUTED_APOE": compute_apoe,
    "COMPUTED_CYP2C19": compute_cyp2c19,
    "COMPUTED_HFE": compute_hfe,
}


def compute_trait(key: str, calls: Calls) -> Tuple[str, bool]:
    fn = TRAITS.get(key)
    if not fn:
        return (f"{key}: unknown computed trait key (no function).", True)
    return fn(calls)


def has_trait(key: str) -> bool:
    return key in TRAITS
