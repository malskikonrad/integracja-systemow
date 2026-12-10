# Integracja jednokierunkowa: CSV → PostgreSQL

**Repozytorium:** https://github.com/malskikonrad/integracja-systemow

Projekt na ocenę 3.0 z przedmiotu *Integracja systemów informatycznych*.

## Opis działania

Dwa niezależne systemy:

| System | Rola | Co to jest |
|---|---|---|
| **Źródło**: „hurtownia” | eksportuje dane | plik `dane/produkty.csv` (separator `;`, UTF-8) |
| **Cel**: „sklep” | przyjmuje dane | relacyjna baza **PostgreSQL**, baza `sklep`, tabela `produkty` |

Skrypt `import_produkty.py` przenosi dane **w jedną stronę**: z pliku do bazy.

Przebieg jednego importu:
1. **Odczyt.** Skrypt otwiera plik CSV i sprawdza, czy ma wymagane kolumny (`sku, nazwa, cena, stan, kategoria`).
2. **Walidacja.** Każdy wiersz jest sprawdzany: SKU i nazwa niepuste, cena liczbowa (przyjmuje też przecinek), stan liczbą całkowitą, oba ≥ 0. Błędny wiersz zostaje zapisany w logu i pominięty, a reszta importu idzie dalej.
3. **Zapis.** Poprawne wiersze trafiają do bazy w **jednej transakcji**: zapisuje się wszystko albo nic. Tabela tworzy się sama przy pierwszym uruchomieniu.
4. **Upsert.** Nowy SKU jest dodawany, a istniejący aktualizowany (`INSERT … ON CONFLICT DO UPDATE`). Ponowny import nie tworzy duplikatów, więc skrypt może działać cyklicznie.

### Obsługa wyjątków

| Sytuacja | Zachowanie |
|---|---|
| brak pliku | komunikat `Nie znaleziono pliku`, kod wyjścia 1 |
| brak kolumn / zepsute kodowanie pliku | komunikat `Plik źródłowy jest uszkodzony`, kod 1 |
| błędny pojedynczy wiersz | ostrzeżenie z numerem linii, wiersz pominięty |
| baza niedostępna / błąd SQL | rollback, komunikat `Błąd bazy danych, nic nie zapisano`, kod 1 |
| błąd w trybie cyklicznym | zalogowany, następna próba w kolejnym cyklu |

Wszystkie komunikaty trafiają na ekran i do pliku `import.log`.

## Uruchomienie

Wymagania: Python 3.9+, PostgreSQL.

```bash
# 1. Baza danych (macOS, Homebrew)
brew install postgresql@16
brew services start postgresql@16
createdb sklep

# 2. Środowisko Pythona
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 3. Import
.venv/bin/python import_produkty.py                            # jednorazowo
.venv/bin/python import_produkty.py dane/produkty_z_bledami.csv # demo obsługi błędów
.venv/bin/python import_produkty.py --co 60                     # cyklicznie co 60 s (Ctrl+C kończy)

# 4. Podgląd wyniku
psql -d sklep -c "SELECT * FROM produkty ORDER BY sku;"
```

Inną bazę podasz przez zmienną środowiskową, np.
`DATABASE_URL="postgresql://user:haslo@host:5432/sklep" .venv/bin/python import_produkty.py`.

## Testy

```bash
.venv/bin/python -m unittest -v
```

Testy sprawdzają walidację wierszy, odrzucanie błędnych danych, brak duplikatów po dwukrotnym imporcie, brak pliku i niedostępną bazę. Test z bazą tworzy osobną bazę `sklep_test`.

## Struktura

```
import_produkty.py           skrypt integracyjny
test_import.py               testy
dane/produkty.csv            dane źródłowe
dane/produkty_z_bledami.csv  dane z celowymi błędami (demo obsługi wyjątków)
requirements.txt             zależności (psycopg2)
```
