import unittest

from dna_report.ancestry import normalize_genotype


class TestNormalizeGenotype(unittest.TestCase):
    def test_orders_alleles(self) -> None:
        self.assertEqual(normalize_genotype("t", "c"), "C/T")
        self.assertEqual(normalize_genotype("G", "A"), "A/G")

    def test_handles_missing(self) -> None:
        self.assertEqual(normalize_genotype("-", "A"), "NA")
        self.assertEqual(normalize_genotype("", "A"), "NA")
        self.assertEqual(normalize_genotype("0", "0"), "NA")
        self.assertEqual(normalize_genotype("0", "A"), "NA")
        self.assertEqual(normalize_genotype("NA", "A"), "NA")


if __name__ == "__main__":
    unittest.main()
