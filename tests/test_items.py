"""Budowa transakcji z tekstu (zdania wymyślone)."""

import unittest

from nlp.items import ROAD, clean_items, extract, load_phrases, transactions


class CleanTest(unittest.TestCase):
    def test_spaces_from_csv_split(self):
        # notebook prowadzącego: split(',') zostawia ' złoto' obok 'złoto'
        self.assertEqual(clean_items("złoto, złoto,  ropa naftowa ,".split(",")), ["ropa naftowa", "złoto"])

    def test_road_numbers(self):
        self.assertEqual(ROAD.findall("Węzeł S12/S17 i A1, DK73 oraz DW835; nie: S1234, SA1"),
                         ["S12", "S17", "A1", "DK73", "DW835"])


class ExtractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ph = load_phrases()
        cls.items = extract([
            "Generalna Dyrekcja Dróg Krajowych i Autostrad podpisała umowę na budowę drogi ekspresowej S99.",
            "Zarząd Dróg Wojewódzkich w Lublinie ogłosił przetarg na przebudowę drogi wojewódzkiej.",
            "Unia Europejska dołoży do modernizacji linii kolejowej. PKP Polskie Linie Kolejowe ogłosiły przetarg.",
            "W ciągu roku powstanie nowy, duży węzeł; koszt to 12 mln zł.",
        ], cls.ph)

    def test_names_replace_their_words(self):
        a, b, c, _ = self.items
        self.assertIn("GDDKiA", a)
        self.assertNotIn("dyrekcja", a)
        self.assertIn("ZDW", b)
        self.assertNotIn("zarząd", b)
        self.assertTrue({"UE", "PKP PLK"} <= set(c))
        self.assertNotIn("europejski", c)

    def test_noun_adjective_phrases(self):
        a, b, c, _ = self.items
        self.assertIn("droga ekspresowa", a)
        self.assertNotIn("ekspresowy", a)
        self.assertIn("droga wojewódzka", b)
        self.assertIn("linia kolejowa", c)

    def test_lemmas_and_roads(self):
        a, b, *_ = self.items
        self.assertTrue({"umowa", "budowa", "S99"} <= set(a))
        self.assertTrue({"przetarg", "przebudowa", "Lublin"} <= set(b))

    def test_generic_words_and_numbers_dropped(self):
        self.assertEqual(set(self.items[3]) & {"ciąg", "rok", "nowy", "duży", "mln", "zł", "12"}, set())
        self.assertIn("węzeł", self.items[3])

    def test_capitalized_first_word_gets_corpus_lemma(self):
        lead, _ = transactions([{"tytul": "Wykonawcy złożyli oferty", "lead": "Oferty złożyli wykonawcy z kraju."},
                                {"tytul": "Umowa", "lead": "Podpisano umowę."}], self.ph)
        self.assertIn("wykonawca", lead[0])
        self.assertNotIn("wykonawcy", lead[0])

    def test_participles_dropped_and_case_unified(self):
        lead = extract(["Prace związane z budową trwają w Warszawie.", "Warszawa ogłosiła przetarg.",
                        "Spółka Mirbud wygrała przetarg.", "Firma Mirbud podpisała umowę."], self.ph)
        self.assertNotIn("związać", lead[0])
        flat = {i for t in lead for i in t}
        self.assertEqual({i for i in flat if i.lower() in ("warszawa", "mirbud")}, {"Warszawa", "Mirbud"})

    def test_empty_name_removes_portal_name(self):
        (items,) = extract(["Jak informowaliśmy na łamach Rynku Infrastruktury, ruszył przetarg."], self.ph)
        self.assertFalse({"łam", "rynek", "infrastruktura", "Rynek", "Infrastruktura"} & set(items))
        self.assertIn("przetarg", items)


if __name__ == "__main__":
    unittest.main()
