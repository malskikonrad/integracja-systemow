"""Jednokierunkowa integracja: plik CSV z hurtowni -> tabela `produkty` w PostgreSQL.

Uruchomienie:
    python import_produkty.py                       # jednorazowo, plik domyślny
    python import_produkty.py dane/inny.csv         # jednorazowo, wskazany plik
    python import_produkty.py --co 60               # cyklicznie co 60 sekund (Ctrl+C kończy)

Połączenie z bazą bierze ze zmiennej środowiskowej DATABASE_URL
(domyślnie: "dbname=sklep", czyli lokalna baza `sklep`).
"""

import argparse
import csv
import logging
import os
import sys
import time
from decimal import Decimal, InvalidOperation

import psycopg2

DOMYSLNY_PLIK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dane", "produkty.csv")
WYMAGANE_KOLUMNY = ["sku", "nazwa", "cena", "stan", "kategoria"]

SQL_TABELA = """
CREATE TABLE IF NOT EXISTS produkty (
    sku           VARCHAR(50) PRIMARY KEY,
    nazwa         VARCHAR(255) NOT NULL,
    cena          NUMERIC(10, 2) NOT NULL CHECK (cena >= 0),
    stan          INTEGER NOT NULL CHECK (stan >= 0),
    kategoria     VARCHAR(100),
    zaktualizowano TIMESTAMP NOT NULL DEFAULT now()
)
"""

# Upsert: nowy SKU -> wstaw, istniejący -> zaktualizuj. Dzięki temu ponowny import nie dubluje danych.
SQL_ZAPIS = """
INSERT INTO produkty (sku, nazwa, cena, stan, kategoria, zaktualizowano)
VALUES (%(sku)s, %(nazwa)s, %(cena)s, %(stan)s, %(kategoria)s, now())
ON CONFLICT (sku) DO UPDATE SET
    nazwa = EXCLUDED.nazwa,
    cena = EXCLUDED.cena,
    stan = EXCLUDED.stan,
    kategoria = EXCLUDED.kategoria,
    zaktualizowano = now()
"""

log = logging.getLogger("import")


class BladDanych(Exception):
    """Wiersz CSV nie spełnia reguł (pusty SKU, zła cena itd.)."""


def waliduj_wiersz(wiersz):
    """Zamienia surowy wiersz CSV na słownik gotowy do zapisu albo rzuca BladDanych."""
    sku = (wiersz.get("sku") or "").strip()
    nazwa = (wiersz.get("nazwa") or "").strip()
    if not sku:
        raise BladDanych("brak SKU")
    if not nazwa:
        raise BladDanych("brak nazwy")
    try:
        cena = Decimal((wiersz.get("cena") or "").strip().replace(",", "."))
    except InvalidOperation:
        raise BladDanych("niepoprawna cena: %r" % wiersz.get("cena"))
    try:
        stan = int((wiersz.get("stan") or "").strip())
    except ValueError:
        raise BladDanych("niepoprawny stan: %r" % wiersz.get("stan"))
    if cena < 0 or stan < 0:
        raise BladDanych("cena i stan nie mogą być ujemne")
    return {
        "sku": sku,
        "nazwa": nazwa,
        "cena": cena,
        "stan": stan,
        "kategoria": (wiersz.get("kategoria") or "").strip() or None,
    }


def czytaj_csv(sciezka):
    """Zwraca (poprawne_wiersze, liczba_odrzuconych). Błędne wiersze loguje i pomija."""
    with open(sciezka, encoding="utf-8-sig", newline="") as f:
        czytnik = csv.DictReader(f, delimiter=";")
        brakujace = [k for k in WYMAGANE_KOLUMNY if k not in (czytnik.fieldnames or [])]
        if brakujace:
            raise BladDanych("w pliku brakuje kolumn: %s" % ", ".join(brakujace))
        poprawne, odrzucone = [], 0
        for nr, wiersz in enumerate(czytnik, start=2):  # 1. linia to nagłówek
            try:
                poprawne.append(waliduj_wiersz(wiersz))
            except BladDanych as e:
                odrzucone += 1
                log.warning("Linia %d pominięta: %s", nr, e)
    return poprawne, odrzucone


def zapisz_do_bazy(wiersze, dsn):
    """Zapisuje wszystkie wiersze w jednej transakcji: albo wszystko, albo nic."""
    conn = psycopg2.connect(dsn, connect_timeout=5)
    try:
        with conn:  # commit przy sukcesie, rollback przy wyjątku
            with conn.cursor() as cur:
                cur.execute(SQL_TABELA)
                cur.executemany(SQL_ZAPIS, wiersze)
    finally:
        conn.close()


def uruchom_import(sciezka, dsn):
    """Jeden pełny przebieg. Zwraca True przy sukcesie, False przy błędzie (bez wywalania programu)."""
    log.info("Start importu: %s", sciezka)
    try:
        wiersze, odrzucone = czytaj_csv(sciezka)
        zapisz_do_bazy(wiersze, dsn)
    except FileNotFoundError:
        log.error("Nie znaleziono pliku: %s", sciezka)
        return False
    except (BladDanych, csv.Error, UnicodeDecodeError) as e:
        log.error("Plik źródłowy jest uszkodzony: %s", e)
        return False
    except psycopg2.Error as e:
        log.error("Błąd bazy danych, nic nie zapisano: %s", str(e).strip())
        return False
    log.info("Koniec importu: zapisano %d, odrzucono %d", len(wiersze), odrzucone)
    return True


def main():
    parser = argparse.ArgumentParser(description="Import produktów z CSV do PostgreSQL")
    parser.add_argument("plik", nargs="?", default=DOMYSLNY_PLIK, help="ścieżka do pliku CSV")
    parser.add_argument("--co", type=int, metavar="SEKUNDY", help="tryb cykliczny: powtarzaj import co N sekund")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler("import.log", encoding="utf-8")],
    )
    dsn = os.environ.get("DATABASE_URL", "dbname=sklep")

    if not args.co:
        sys.exit(0 if uruchom_import(args.plik, dsn) else 1)

    log.info("Tryb cykliczny: import co %d s (Ctrl+C kończy)", args.co)
    try:
        while True:
            uruchom_import(args.plik, dsn)
            time.sleep(args.co)
    except KeyboardInterrupt:
        log.info("Zatrzymano tryb cykliczny")


if __name__ == "__main__":
    main()
