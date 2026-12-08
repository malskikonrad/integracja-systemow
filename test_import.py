"""Testy: python -m unittest -v  (test z bazą używa osobnej bazy `sklep_test`)."""

import os
import subprocess
import unittest

import psycopg2

import import_produkty as imp

KATALOG = os.path.dirname(os.path.abspath(__file__))
DSN_TEST = "dbname=sklep_test"


class TestWalidacji(unittest.TestCase):
    def test_poprawny_wiersz_i_przecinek_w_cenie(self):
        w = imp.waliduj_wiersz({"sku": " A1 ", "nazwa": "X", "cena": "12,50", "stan": "3", "kategoria": ""})
        self.assertEqual((w["sku"], str(w["cena"]), w["stan"], w["kategoria"]), ("A1", "12.50", 3, None))

    def test_bledne_wiersze(self):
        for zly in [
            {"sku": "", "nazwa": "X", "cena": "1", "stan": "1"},
            {"sku": "A", "nazwa": "X", "cena": "abc", "stan": "1"},
            {"sku": "A", "nazwa": "X", "cena": "1", "stan": "-1"},
        ]:
            with self.assertRaises(imp.BladDanych):
                imp.waliduj_wiersz(zly)

    def test_plik_z_bledami_odrzuca_3_z_5(self):
        poprawne, odrzucone = imp.czytaj_csv(os.path.join(KATALOG, "dane", "produkty_z_bledami.csv"))
        self.assertEqual((len(poprawne), odrzucone), (2, 3))


class TestBazy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["dropdb", "--if-exists", "sklep_test"], check=True)
        subprocess.run(["createdb", "sklep_test"], check=True)

    def test_import_jest_idempotentny(self):
        plik = os.path.join(KATALOG, "dane", "produkty.csv")
        self.assertTrue(imp.uruchom_import(plik, DSN_TEST))
        self.assertTrue(imp.uruchom_import(plik, DSN_TEST))  # drugi raz nie może dublować
        with psycopg2.connect(DSN_TEST) as conn, conn.cursor() as cur:
            cur.execute("SELECT count(*), sum(stan) FROM produkty")
            self.assertEqual(cur.fetchone(), (8, 488))
        conn.close()

    def test_zla_baza_nie_wywala_programu(self):
        self.assertFalse(imp.uruchom_import(os.path.join(KATALOG, "dane", "produkty.csv"), "dbname=nie_istnieje"))

    def test_brak_pliku(self):
        self.assertFalse(imp.uruchom_import("nie_ma_takiego.csv", DSN_TEST))


if __name__ == "__main__":
    unittest.main()
