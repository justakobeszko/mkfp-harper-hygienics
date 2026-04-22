# Aplikacja analizy finansowej – MKFP

Aplikacja Streamlit do automatycznej oceny kondycji finansowej przedsiębiorstwa
na podstawie danych z bazy **EMIS / ISI Markets**. Wylicza 23 wskaźniki i 5 modeli
predykcji bankructwa w pięciu obszarach (płynność, rentowność, sytuacja majątkowo-
kapitałowa, pozycja rynkowa, analiza syntetyczna). Porównuje spółkę z konkurentem
i medianą sektora, a następnie generuje raport `.docx`.

## Uruchomienie

Wymagania: Python 3.10+.

```bash
# 1. Instalacja zależności
pip install -r requirements.txt

# 2. Uruchomienie aplikacji
streamlit run app.py
```

Aplikacja otworzy się automatycznie w przeglądarce pod adresem `http://localhost:8501`.

## Pliki wejściowe

Aplikacja wymaga **minimum 3 plików** z bazy EMIS, opcjonalnie 3 dodatkowych:

### Wymagane
| Plik | Przeznaczenie |
|------|---------------|
| `Company_financials_*.xlsx` (spółka) | Surowe dane z RZiS, Bilansu i RPP |
| `Company_financials_*.xlsx` (konkurent) | Surowe dane konkurenta |
| `EXPORT-8.xlsx` | Baza sektora (~1000 spółek) – do median |

### Opcjonalne (do pełnej funkcjonalności)
| Plik | Przeznaczenie |
|------|---------------|
| `Company_financials_ratios_*.xlsx` (spółka) | Kapitalizacja, EV, Dług netto – do wskaźników rynkowych |
| `Company_financials_ratios_*.xlsx` (konkurent) | jw. dla konkurenta |
| `EXPORT-9.xlsx` | Spółki notowane – mediany wskaźników rynkowych |

Bez plików opcjonalnych zakładka "Pozycja rynkowa" pokaże ograniczone wyniki.

## Struktura projektu

```
financial_app/
├── app.py                 – główna aplikacja Streamlit (UI)
├── financial_engine.py    – parser plików EMIS i kalkulator wskaźników
├── report_generator.py    – generator raportu .docx
├── requirements.txt       – zależności
└── README.md              – ten plik
```

## Zakres analizy

Aplikacja automatycznie wylicza następujące wskaźniki:

**Zakładka 1 – Płynność** (6 wskaźników)
- Statyczna: bieżąca, szybka, gotówkowa
- Dynamiczna: wydajność gotówkowa sprzedaży, CF operacyjny/ZK, CF operacyjny/EBIT

**Zakładka 2 – Rentowność** (4 wyniki bezwzględne + 5 wskaźników względnych)
- Przychody, koszty sprzedanych, zysk operacyjny, zysk netto
- Marża brutto sprzedaży, ROS operacyjny, ROS netto, ROA, ROE

**Zakładka 3 – Sytuacja majątkowo-kapitałowa** (5 wskaźników)
- Ogólne zadłużenie, D/E, pokrycie PP&E, złota reguła finansowa, rotacja aktywów

**Zakładka 4 – Pozycja rynkowa** (5 mnożników)
- C/Z (P/E), P/S, P/EBITDA, EV/Przychody, EV/EBIT

**Zakładka 5 – Analiza syntetyczna** (5 modeli polskich)
- Model Hołdy, Wierzby, Pogodzińskiej-Sojaka, Prusaka P1, poznański
- Klasyfikacja: + (brak zagrożenia), +/− (szara strefa), − (zagrożenie)

## Uwagi metodologiczne

- **Mediany sektora** są liczone **dynamicznie** z pliku `EXPORT-8` (dla wskaźników
  finansowych) oraz `EXPORT-9` (dla wskaźników rynkowych). Oznacza to, że w
  porównaniu z wartościami hardkodowanymi w oryginalnym raporcie mogą wystąpić
  rozbieżności rzędu **5–10 setnych**, szczególnie dla wskaźników płynności i
  zadłużenia (EXPORT-8 ma szerszą próbę niż wartości w raporcie).

- **Model poznański** – w porównaniu z wartościami w raporcie występują różnice
  rzędu 5–10%. Wynika to z uproszczeń przy obliczaniu X₃ (udział kapitału stałego)
  w sytuacji niepełnych danych EMIS.

- **Koszty sprzedanych produktów (DMG)** – plik konkurenta nie zawiera tej pozycji
  jako osobnej linii. Aplikacja wylicza ją pośrednio jako różnicę przychodów i
  zysku brutto ze sprzedaży.

- **Klasyfikacja modeli** – progi pochodzą bezpośrednio z dokumentacji rozdziału 5
  projektu:
  - Hołda: szara strefa (-0,3; 0,1)
  - Wierzba: próg 0
  - Pogodzińska-Sojak: szara strefa (-0,454; 0,090)
  - Prusak P1: szara strefa (-0,13; 0,65)
  - poznański: próg 0

## Wsparcie technologiczne

- **Streamlit** – interfejs
- **pandas + numpy** – obliczenia
- **openpyxl** – odczyt plików Excel
- **plotly** – interaktywne wykresy w aplikacji
- **matplotlib** – wykresy w raporcie DOCX
- **python-docx** – generowanie dokumentów Word
