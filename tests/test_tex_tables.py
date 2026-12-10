import unittest

from scripts.tex_tables import months, num, pct, rule_row, tex


class TexTablesTest(unittest.TestCase):
    def test_polish_numbers(self):
        self.assertEqual(num(1234), "1234")
        self.assertEqual(num(12345), r"12\,345")
        self.assertEqual(num(2.345, 2), "2,35")  # zaokrąglenie z formatu, przecinek dziesiętny
        self.assertEqual(pct(0.025), r"2,5\,\%")

    def test_rule_row_escapes_and_infinity(self):
        r = {"lhs": ("R&D",), "rhs": ("50%", "a_b"), "wsparcie": 0.02, "ufnosc": 1.0, "lift": 3.5,
             "conviction": None, "liczba": 7}
        self.assertEqual(rule_row(r), r"\elem{R\&D} $\rightarrow$ \elem{50\%}, \elem{a\_b} & 2,0\,\% & 100\,\%"
                                      r" & 3,50 & $\infty$ & 7 \\")
        self.assertEqual(tex("~"), r"\textasciitilde{}")

    def test_months_fill_gaps(self):
        docs = [{"data": "2025-11-03T10:00:00Z", "zrodlo": "wayback"}, {"data": "2026-01-02T08:00:00Z"},
                {"data": "2026-01-20T08:00:00Z", "zrodlo": "rss"}]
        self.assertEqual(months(docs), [("2025-11", 0, 1), ("2025-12", 0, 0), ("2026-01", 2, 0)])


if __name__ == "__main__":
    unittest.main()
