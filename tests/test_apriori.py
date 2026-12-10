"""Własne Apriori a efficient-apriori (biblioteka z przykładu prowadzącego)."""

import csv
import math
import random
import unittest
from pathlib import Path

from efficient_apriori import apriori as reference

from assoc.apriori import apriori
from nlp.items import clean_items

# Dane prowadzącego z zajęć (nie są w repozytorium); test pomijany, gdy pliku brak.
SUROWCE = Path(__file__).parent / "data" / "surowce_mineralne_afryka.csv"


def load_surowce(fix):
    with open(SUROWCE, encoding="utf-8-sig") as f:
        rows = [r["surowce_mineralne"] for r in csv.DictReader(f, delimiter=";")]
    return [tuple(clean_items(r.split(","))) if fix else tuple(r.split(",")) for r in rows]


class CompareMixin:
    def assert_same(self, tx, min_support, min_confidence, max_length=None):
        ours = apriori(tx, min_support, min_confidence, max_length)
        kw = {"max_length": max_length} if max_length else {}
        their_sets, their_rules = reference(tx, min_support=min_support, min_confidence=min_confidence, **kw)
        self.assertEqual(ours["zbiory"], {k: dict(v) for k, v in their_sets.items()})
        theirs = {(tuple(sorted(r.lhs)), tuple(sorted(r.rhs))): r for r in their_rules}
        self.assertEqual({(r["lhs"], r["rhs"]) for r in ours["reguly"]}, set(theirs))
        for r in ours["reguly"]:
            t = theirs[(r["lhs"], r["rhs"])]
            self.assertAlmostEqual(r["wsparcie"], t.support)
            self.assertAlmostEqual(r["ufnosc"], t.confidence)
            self.assertAlmostEqual(r["lift"], t.lift)
            if r["lift"] == r["ufnosc"]:  # Y we wszystkich transakcjach: 0/0, u nas 1, w bibliotece 0
                self.assertEqual(r["conviction"], 1.0)
            elif math.isinf(r["conviction"]):  # biblioteka dzieli przez 1 - ufność + 1e-9
                self.assertGreater(t.conviction, 1e8)
            else:
                self.assertTrue(math.isclose(r["conviction"], t.conviction, rel_tol=1e-6))
        for lvl in ours["poziomy"]:
            self.assertEqual(lvl["kandydaci"],
                             lvl["odrzucone_przycinanie"] + lvl["odrzucone_wsparcie"] + lvl["czeste"])
        return ours


class AprioriTest(CompareMixin, unittest.TestCase):
    def test_readme_example(self):
        tx = [("eggs", "bacon", "soup"), ("eggs", "bacon", "apple"), ("soup", "bacon", "banana")]
        r = self.assert_same(tx, 0.5, 1)
        self.assertEqual(r["poziomy"][2]["odrzucone_przycinanie"], 1)  # {eggs, soup} nie jest częsty

    def test_textbook_example(self):
        # Han, Kamber, Pei, „Data Mining”, tab. 6.1 (9 transakcji, min. liczność 2)
        tx = [("I1", "I2", "I5"), ("I2", "I4"), ("I2", "I3"), ("I1", "I2", "I4"), ("I1", "I3"),
              ("I2", "I3"), ("I1", "I3"), ("I1", "I2", "I3", "I5"), ("I1", "I2", "I3")]
        r = self.assert_same(tx, 2 / 9, 0.7)
        self.assertEqual(r["zbiory"][3], {("I1", "I2", "I3"): 2, ("I1", "I2", "I5"): 2})

    def test_random_transactions(self):
        for seed in range(25):
            rnd = random.Random(seed)
            items = [f"e{i}" for i in range(rnd.randint(5, 15))]
            tx = [tuple(rnd.sample(items, rnd.randint(1, len(items) // 2 + 1))) for _ in range(rnd.randint(20, 150))]
            with self.subTest(seed=seed):
                self.assert_same(tx, rnd.choice([0.05, 0.1, 0.2, 0.3]), rnd.choice([0.2, 0.5, 0.8]),
                                 rnd.choice([None, 2, 3]))

    def test_edge_cases(self):
        self.assertEqual(apriori([], 0.1, 0.5)["reguly"], [])
        r = apriori([("a",), ("b",)], 0.9, 0.5)
        self.assertEqual((r["zbiory"], r["reguly"]), ({}, []))
        self.assertEqual(apriori([("a", "b")] * 3, 0.5, 0.5, max_length=1)["reguly"], [])


@unittest.skipUnless(SUROWCE.exists(), "brak danych prowadzącego w tests/data/")
class SurowceTest(CompareMixin, unittest.TestCase):
    def test_same_as_library_on_cleaned_data(self):
        self.assert_same(load_surowce(fix=True), 0.1, 0.5)

    def test_leading_spaces_split_items(self):
        raw = apriori(load_surowce(fix=False), 0.01, 1)["zbiory"][1]
        fixed = apriori(load_surowce(fix=True), 0.01, 1)["zbiory"][1]
        self.assertIn((" złoto",), raw)
        self.assertEqual(fixed[("złoto",)], raw[("złoto",)] + raw[(" złoto",)])


if __name__ == "__main__":
    unittest.main()
