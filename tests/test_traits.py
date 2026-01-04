import unittest

from dna_report.traits import compute_apoe, compute_cyp2c19


class TestTraits(unittest.TestCase):
    def test_compute_apoe_e3_e4(self) -> None:
        calls = {
            "rs429358": {"gt": "C/T"},
            "rs7412": {"gt": "C/C"},
        }
        text, important = compute_apoe(calls)
        self.assertIn("ε3/ε4", text)
        self.assertTrue(important)

    def test_compute_cyp2c19_poor(self) -> None:
        calls = {
            "rs4244285": {"gt": "A/A"},
            "rs4986893": {"gt": "G/G"},
            "rs12248560": {"gt": "C/C"},
        }
        text, important = compute_cyp2c19(calls)
        self.assertIn("poor-metabolizer", text)
        self.assertTrue(important)


if __name__ == "__main__":
    unittest.main()

