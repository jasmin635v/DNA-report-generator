import tempfile
import unittest
from pathlib import Path

from dna_report.rs_dict import DictRow, load_rs_dict, pick_best_rule_detail_with_options


class TestRsDict(unittest.TestCase):
    def test_load_rs_dict_normalizes_genotype_ordering(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "rs_dict.csv"
            path.write_text(
                "\n".join(
                    [
                        "rsid,label,category,gt,interpretation,notes",
                        "rs1,Test,Cat,C/A,ok,",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            rules, order = load_rs_dict(path)
            self.assertEqual(order, ["rs1"])
            self.assertEqual(rules["rs1"][0].gt, "A/C")

    def test_pick_best_rule_detail_complement_fallback(self) -> None:
        rows = [
            DictRow(rsid="rsX", label="x", category="c", gt="A/A", interpretation="risk", notes=""),
            DictRow(rsid="rsX", label="x", category="c", gt="A/G", interpretation="carrier", notes=""),
            DictRow(rsid="rsX", label="x", category="c", gt="G/G", interpretation="typical", notes=""),
        ]

        rule, matched_gt, used_complement = pick_best_rule_detail_with_options(rows, "C/C", allow_complement=False)
        self.assertIsNone(rule)

        rule, matched_gt, used_complement = pick_best_rule_detail_with_options(rows, "C/C", allow_complement=True)
        self.assertIsNotNone(rule)
        self.assertTrue(used_complement)
        self.assertEqual(matched_gt, "G/G")
        self.assertEqual(rule.interpretation, "typical")


if __name__ == "__main__":
    unittest.main()
