"""
financial_engine.py
====================
Moduł ładowania danych z plików EMIS i obliczania wszystkich wskaźników
finansowych opisanych w rozdziałach 1-5 projektu MKFP.

Wszystkie wzory i progi wartości wzorcowych pochodzą bezpośrednio z dokumentów:
- Projekt_MKFP.docx          (rozdz. 1 płynność, rozdz. 2 rentowność)
- rozdzial3_kompletny.docx   (rozdz. 3 sytuacja majątkowo-kapitałowa)
- rozdzial4.docx             (rozdz. 4 pozycja rynkowa)
- rozdzial5_v2.docx          (rozdz. 5 modele dyskryminacyjne)

Założenia formatu plików EMIS (ISI Markets):
- Kolumna 0: nazwa pozycji sprawozdania
- Kolumny 1-5: wartości za lata (MALEJĄCO: 2024, 2023, 2022, 2021, 2020)
- Wiersz 5: nazwa spółki
- Wiersz 8: "Koniec okresu" (data bilansowa)
- Wiersz 9: Jednostki (zwykle "tys. PLN")
"""

import pandas as pd
import numpy as np
from typing import Optional, Dict, List, Tuple

# Kolejność lat wyświetlanych w aplikacji (rosnąco)
YEARS = [2020, 2021, 2022, 2023, 2024]


# =============================================================================
# CZĘŚĆ 1: ŁADOWANIE PLIKÓW EMIS - SPÓŁKA/KONKURENT
# =============================================================================

def _find_row_idx(df: pd.DataFrame, exact_name: str) -> Optional[int]:
    """
    Znajduje indeks wiersza o dokładnie pasującej nazwie (po strip() i
    ignorowaniu różnic w wielkości liter). Nazwy pozycji w EMIS mają
    wcięcia (spacje na początku) - dlatego strip().
    """
    col0 = df.iloc[:, 0].astype(str).str.strip().str.lower()
    target = exact_name.strip().lower()
    matches = col0 == target
    if matches.any():
        return matches[matches].index[0]
    return None


def _extract_years_row(df: pd.DataFrame, row_name: str) -> Optional[np.ndarray]:
    """
    Wyciąga wartości z wiersza o zadanej nazwie, z kolumn 1-5 (lata 2024..2020),
    i zwraca je w kolejności chronologicznej (2020..2024). Jeśli wiersz nie
    istnieje → None. Jeśli wartości nie są liczbami → NaN w danym miejscu.
    """
    idx = _find_row_idx(df, row_name)
    if idx is None:
        return None
    vals = df.iloc[idx, 1:6].apply(pd.to_numeric, errors='coerce').values.astype(float)
    # Kolumna 1 = 2024, kolumna 5 = 2020 → odwracamy
    return vals[::-1]


def load_company_financials(file_like) -> Dict:
    """
    Wczytuje plik "Company_financials" z EMIS (surowe pozycje finansowe).
    Zwraca słownik {klucz_pozycji: np.array([v2020, v2021, v2022, v2023, v2024])}.

    Wartości brakujące (NaN) oznaczają, że dana pozycja nie występuje w pliku
    dla danego roku - wtedy wskaźniki zależne od tej pozycji będą NaN.
    """
    df = pd.read_excel(file_like, sheet_name=0, header=None)

    # Mapowanie: klucz_wewnetrzny -> DOKŁADNA nazwa wiersza w pliku EMIS
    # Używam dokładnych nazw jakie występują w plikach Harper i DMG.
    positions = {
        # --- Rachunek zysków i strat ---
        'przychody_ogolem': 'Przychody ogółem',
        'przychody_netto_sprzedaz': 'Przychody netto ze sprzedaży',
        'koszty_sprzedanych': 'Koszty sprzedanych produktów, towarów i materiałów',
        'zysk_brutto_sprzedaz': 'Zysk brutto ze sprzedaży',
        'koszty_sprzedazy': 'Koszty sprzedaży',
        'koszty_administracyjne': 'Koszty administracyjne',
        'amortyzacja': 'Amortyzacja',
        'zysk_operacyjny': 'Zysk z działalności operacyjnej',
        'ebitda': 'EBITDA',
        'zysk_brutto': 'Zysk brutto',
        'zysk_netto': 'Zysk netto (strata netto)',
        # --- Bilans ---
        'aktywa_ogolem': 'Aktywa ogółem',
        'aktywa_trwale': 'Aktywa trwałe',
        'rzeczowe_aktywa_trwale': 'Rzeczowe aktywa trwałe',
        'aktywa_obrotowe': 'Aktywa obrotowe',
        'zapasy': 'Zapasy',
        'naleznosci_handlowe_inne': 'Należności Handlowe i Inne',
        'srodki_pieniezne': 'Gotówka i ekwiwalenty',
        'kapital_wlasny': 'Kapitał własny ogółem',
        'zobowiazania_ogolem': 'Zobowiązania Ogółem',
        'zobow_dlugoterm': 'Zobowiązania Długoterminowe',
        'zobow_krotkoterm': 'Zobowiązania Krótkoterminowe',
        'pozyczki_krotkoterm': 'Pożyczki Krótkoterminowe',
        # --- Rachunek przepływów pieniężnych ---
        'cf_operacyjny': 'Przepływy środków pieniężnych z działalności operacyjnej',
    }

    data = {}
    for key, row_name in positions.items():
        vals = _extract_years_row(df, row_name)
        # Jeśli nie znaleziono danej pozycji, wstawiamy wektor NaN
        # (niektóre pozycje - jak "Koszty sprzedanych" - mogą nie występować u DMG)
        data[key] = vals if vals is not None else np.full(5, np.nan)

    # Nazwa spółki (wiersz 5)
    name_cell = df.iloc[5, 0]
    data['_company_name'] = str(name_cell).strip() if pd.notna(name_cell) else 'Spółka'

    return data


def load_company_ratios(file_like) -> Dict:
    """
    Wczytuje plik "Company_financials_ratios" z EMIS (pre-computed wskaźniki).
    Służy głównie jako źródło Kapitalizacji rynkowej, Wartości przedsiębiorstwa
    i Długu netto dla wskaźników rynkowych (rozdz. 4).
    """
    df = pd.read_excel(file_like, sheet_name=0, header=None)

    positions = {
        'kapitalizacja_rynkowa': 'Kapitalizacja rynkowa',
        'wartosc_przedsiebiorstwa': 'Wartość przedsiębiorstwa',
        'dlug_netto': 'Dług netto',
        'dlug': 'Dług',
        # Gotowe mnożniki z EMIS (opcjonalnie używamy jako fallback)
        'emis_pe': 'Wskaźnik C/Z (Cena/Zysk)',
        'emis_ps': 'Kapitalizacja rynkowa/Przychody netto ze sprzedaży',
        'emis_p_ebitda': 'Market Capitalization / EBITDA',
        'emis_ev_rev': 'Wartość przedsiębiorstwa/Przychody netto ze sprzedaży',
        'emis_ev_ebit': 'Wartość przedsiębiorstwa/EBIT',
    }

    data = {}
    for key, row_name in positions.items():
        vals = _extract_years_row(df, row_name)
        data[key] = vals if vals is not None else np.full(5, np.nan)
    return data


# =============================================================================
# CZĘŚĆ 2: ŁADOWANIE DANYCH SEKTORA (EXPORT-8, EXPORT-9)
# =============================================================================

# Struktura EXPORT-8: 5 kolejnych kolumn to ten sam wskaźnik dla lat 2024..2020.
# Nagłówki (wiersz 7) zawierają nazwę wskaźnika tylko w pierwszej z 5 kolumn.
# Dane spółek zaczynają się w wierszu 9.
_EXPORT8_INDICATOR_COLS = {
    'roa': 9,                      # Stopa zwrotu z aktywów (%)
    'roe': 19,                     # ROE (%)
    'roce': 29,                    # Zwrot z kapitału zaangażowanego (%)
    'marza_brutto_sprzedaz': 34,   # Marża zysku brutto ze sprzedaży (%)
    'ebitda_marza': 39,            # EBITDA/Przychody (%)
    'marza_operacyjna': 44,        # Marża z wyniku operacyjnego (%)
    'rentownosc_netto': 49,        # Rentowność netto (%)
    'rotacja_aktywow_trw': 74,     # Wskaźnik rotacji aktywów trwałych (x)
    'rotacja_aktywow': 79,         # Wskaźnik rotacji aktywów (x)
    'biezaca_plynnosc': 129,       # Wskaźnik bieżącej płynności (x)
    'szybka_plynnosc': 134,        # Wskaźnik szybkiej płynności (x)
    'gotowkowa_plynnosc': 139,     # Wskaźnik płynności gotówkowej (x)
    'cf_zk': 149,                  # Wskaźnik przepływów operacyjnych (CF / ZK) (x)
    'ogolne_zadluzenie': 159,      # Wskaźnik ogólnego zadłużenia (%)
    'dlug_kapital': 164,           # Wskaźnik długu do kapitału (%)
    'cf_przychody': 249,           # CF oper. / Przychody (%)
    'cf_aktywa': 254,              # CF oper. / Aktywa (%)
    'cf_ebit': 264,                # CF oper. / EBIT (%)
    'srodki_aktywa': 269,          # Środki pieniężne / Aktywa (%)
    'zapasy_aktywa': 279,          # Zapasy / Aktywa (%)
    'rat_aktywa': 284,             # Rzeczowe aktywa trwałe / Aktywa (%)
    'zkt_zo': 289,                 # Zobowiązania krótkoterminowe / Zobowiązania ogółem (%)
}

# Struktura EXPORT-9: mnożniki rynkowe dla spółek notowanych
_EXPORT9_INDICATOR_COLS = {
    'pe': 10,                      # C/Z (x)
    'ps': 20,                      # Kapitalizacja / Przychody (x)
    'p_ebitda': 30,                # Kapitalizacja / EBITDA (x)
    'p_ebit': 35,                  # Kapitalizacja / EBIT (x)
    'ev_rev': 65,                  # EV / Przychody (x)
    'ev_ebitda': 75,               # EV / EBITDA (x)
    'ev_ebit': 80,                 # EV / EBIT (x)
}


def load_sector_absolute_medians(file_like) -> Dict[str, np.ndarray]:
    """
    Wczytuje EXPORT-8 i oblicza MEDIANY wartości BEZWZGLĘDNYCH sektora
    (w tys. PLN): Przychody, Koszty sprzedanych, Zysk operacyjny, Zysk netto.

    Uwaga metodologiczna:
    - EXPORT-8 ma "Przychody ogółem" w mln PLN (kol 4-8). Mnożymy × 1000 żeby
      uzyskać tys. PLN (format zgodny z raportem MKFP).
    - Koszty sprzedanych, EBIT i Zysk netto wyliczamy dla KAŻDEJ spółki osobno
      na podstawie jej przychodów i stosownej marży, a dopiero potem liczymy
      medianę po spółkach (matematycznie poprawnie).
    - Dla Kosztów sprzedanych odrzucamy spółki z marżą brutto = 0 (artefakt
      EMIS dla firm prowadzących RZiS w układzie kalkulacyjnym).
    """
    df = pd.read_excel(file_like, sheet_name=0, header=None)

    # Pobierz macierze (spółki × 5 lat) - kol 4..8 to lata 2024..2020
    przychody = df.iloc[9:, 4:9].apply(pd.to_numeric, errors='coerce').values
    marza_brutto = df.iloc[9:, 34:39].apply(pd.to_numeric, errors='coerce').values
    marza_oper = df.iloc[9:, 44:49].apply(pd.to_numeric, errors='coerce').values
    rent_netto = df.iloc[9:, 49:54].apply(pd.to_numeric, errors='coerce').values

    # Filtracja: marża brutto = 0 to artefakt EMIS → NaN
    marza_brutto = np.where(marza_brutto == 0, np.nan, marza_brutto)

    # Wyliczenia per spółka per rok
    koszty_sprzedanych = przychody * (1 - marza_brutto / 100)
    zysk_operacyjny = przychody * (marza_oper / 100)
    zysk_netto = przychody * (rent_netto / 100)

    # Mediany po spółkach, konwersja mln → tys. PLN (× 1000), odwrócenie lat 2024→2020 na 2020→2024
    def med_rev(matrix):
        return (np.nanmedian(matrix, axis=0) * 1000)[::-1]

    return {
        'przychody': med_rev(przychody),
        'koszty_sprzedanych': med_rev(koszty_sprzedanych),
        'zysk_operacyjny': med_rev(zysk_operacyjny),
        'zysk_netto': med_rev(zysk_netto),
    }


def load_sector_medians(file_like) -> Dict[str, np.ndarray]:
    """
    Wczytuje EXPORT-8 (pełna baza sektora Chem. i Materiały) i oblicza
    MEDIANY wszystkich dostępnych wskaźników za lata 2020-2024.

    Zwraca słownik {klucz_wskaznika: np.array([v2020..v2024])}.

    UWAGA: dla wskaźników 'marza_brutto_sprzedaz' wartości dokładnie 0.0 są
    traktowane jako brak danych (EMIS zapisuje 0 dla spółek prowadzących RZiS
    w układzie kalkulacyjnym, gdzie nie ma wyodrębnionej pozycji "Koszty
    sprzedanych"). Ignorujemy je, żeby mediana nie była sztucznie zaniżona.
    """
    df = pd.read_excel(file_like, sheet_name=0, header=None)
    # Wskaźniki dla których 0.0 oznacza "brak danych" (artefakt EMIS), nie faktyczne zero
    _ZEROS_ARE_MISSING = {'marza_brutto_sprzedaz'}

    result = {}
    for key, col_start in _EXPORT8_INDICATOR_COLS.items():
        # Kolumny col_start..col_start+4 odpowiadają latom 2024, 2023, 2022, 2021, 2020
        data = df.iloc[9:, col_start:col_start + 5].apply(pd.to_numeric, errors='coerce')
        if key in _ZEROS_ARE_MISSING:
            data = data.where(data != 0)  # Zamień 0.0 na NaN
        medians = data.median().values  # shape (5,), kolejność 2024..2020
        # Odwracamy na chronologiczną: 2020..2024
        result[key] = medians[::-1]

    # Wskaźnik złotej reguły finansowej (KW + ZD) / PP&E - wyliczany pośrednio
    # dla KAŻDEJ SPÓŁKI osobno, a dopiero potem mediana po spółkach:
    #   KW + ZD = Aktywa - ZKT  →  (KW + ZD) / Aktywa = 1 - ZKT/Aktywa
    #   ZKT/Aktywa = (ZKT/ZO) * (ZO/Aktywa)
    #   Złota reguła = (1 - ZKT/A) / (RAT/A)
    # (matematycznie poprawna mediana wymaga liczenia PER SPÓŁKA, nie z median wskaźników)
    oz_mat = df.iloc[9:, 159:164].apply(pd.to_numeric, errors='coerce').values  # % ZO/A
    zkt_zo_mat = df.iloc[9:, 289:294].apply(pd.to_numeric, errors='coerce').values  # % ZKT/ZO
    rat_mat = df.iloc[9:, 284:289].apply(pd.to_numeric, errors='coerce').values  # % RAT/A
    zkt_a = (zkt_zo_mat / 100.0) * (oz_mat / 100.0)
    kap_staly_a = 1.0 - zkt_a
    with np.errstate(divide='ignore', invalid='ignore'):
        zlota_matrix = np.where(rat_mat > 0, kap_staly_a / (rat_mat / 100.0), np.nan)
    result['zlota_regula'] = np.nanmedian(zlota_matrix, axis=0)[::-1]  # 2020..2024

    return result


def load_sector_market_medians(file_like) -> Dict[str, np.ndarray]:
    """
    Wczytuje EXPORT-9 (spółki notowane z mnożnikami rynkowymi) i oblicza
    mediany wskaźników rynkowych. Zwraca słownik analogicznie jak wyżej.
    """
    df = pd.read_excel(file_like, sheet_name=0, header=None)
    result = {}
    for key, col_start in _EXPORT9_INDICATOR_COLS.items():
        data = df.iloc[9:, col_start:col_start + 5].apply(pd.to_numeric, errors='coerce')
        medians = data.median().values
        result[key] = medians[::-1]
    return result


# =============================================================================
# CZĘŚĆ 3: OBLICZENIA WSKAŹNIKÓW - SPÓŁKA / KONKURENT
# =============================================================================
# Każda funkcja zwraca słownik {nazwa_wskaznika: np.array([v2020..v2024])}.
# Dla spółek, dla których dana pozycja finansowa nie istnieje w pliku (NaN),
# wynik wskaźnika też będzie NaN - dzięki arytmetyce numpy.

def _safe_div(a, b):
    """Dzielenie bezpieczne - NaN gdy mianownik jest 0 lub NaN."""
    with np.errstate(divide='ignore', invalid='ignore'):
        result = np.where((b == 0) | np.isnan(b), np.nan, a / b)
    return result


def _kws_suma(data: Dict) -> np.ndarray:
    """
    Suma kosztów działalności operacyjnej głównej, używana w modelu Hołdy (X₄).
    Wzór: Koszty sprzedanych + Koszty sprzedaży + Koszty administracyjne.
    Dla spółek bez pozycji "Koszty sprzedanych" (np. DMG) stosujemy aproksymację:
    Przychody netto - Zysk brutto ze sprzedaży + Koszty sprzedaży + Koszty adm.
    (pozycje ujemne traktujemy po abs - konwencja EMIS to minus dla kosztów).
    """
    ksp = np.abs(data['koszty_sprzedanych'])  # może być NaN
    ks = np.abs(data['koszty_sprzedazy'])
    ka = np.abs(data['koszty_administracyjne'])

    # Fallback dla KSP: przychody - zysk brutto
    przychody = data['przychody_netto_sprzedaz']
    zysk_brutto = data['zysk_brutto_sprzedaz']
    ksp_fallback = przychody - zysk_brutto  # >= 0 normalnie
    ksp_final = np.where(np.isnan(ksp), ksp_fallback, ksp)

    # Koszty sprzedaży i administracyjne - jeśli brak, traktujemy jako 0
    ks_final = np.where(np.isnan(ks), 0, ks)
    ka_final = np.where(np.isnan(ka), 0, ka)

    return ksp_final + ks_final + ka_final


def calc_liquidity(data: Dict) -> Dict[str, np.ndarray]:
    """
    Wskaźniki płynności z rozdziału 1 projektu:
    - Statyczne (3): bieżąca, szybka, gotówkowa
    - Dynamiczne (3): wydajność gotówkowa sprzedaży, CF/zob.krót, CF/EBIT
    """
    ao = data['aktywa_obrotowe']
    zk = data['zobow_krotkoterm']
    zap = data['zapasy']
    sp = data['srodki_pieniezne']
    cf = data['cf_operacyjny']
    przych = data['przychody_netto_sprzedaz']
    ebit = data['zysk_operacyjny']

    return {
        # --- Statyczne ---
        # Wzór: Aktywa obrotowe / Zobowiązania krótkoterminowe. Wzorzec: 1,2-2,0
        'biezaca': _safe_div(ao, zk),
        # Wzór: (Aktywa obrotowe - Zapasy) / Zob. krótkot. Wzorzec: 1,0-1,2
        'szybka': _safe_div(ao - zap, zk),
        # Wzór: Środki pieniężne / Zob. krótkot. Wzorzec: 0,1-0,2
        'gotowkowa': _safe_div(sp, zk),
        # --- Dynamiczne ---
        # Wzór: CF operacyjny / Przychody * 100%. Wzorzec: > 5%
        'wydajnosc_cf': _safe_div(cf, przych) * 100,
        # Wzór: CF operacyjny / Zob. krótkot.
        'cf_zobow_krotk': _safe_div(cf, zk),
        # Wzór: CF operacyjny / EBIT * 100%. Wzorzec: >100%
        'cf_ebit': _safe_div(cf, ebit) * 100,
    }


def calc_profitability(data: Dict) -> Dict[str, np.ndarray]:
    """
    Wskaźniki rentowności z rozdziału 2:
    - Bezwzględne (3): przychody, koszty operacyjne, zysk operacyjny, zysk netto
    - Względne (5): marża brutto, ROS operacyjna, ROS netto, ROA, ROE
    """
    przych = data['przychody_netto_sprzedaz']
    zysk_brutto = data['zysk_brutto_sprzedaz']
    ebit = data['zysk_operacyjny']
    zysk_netto = data['zysk_netto']
    aktywa = data['aktywa_ogolem']
    kw = data['kapital_wlasny']

    # Dla spółek bez osobnej pozycji "Koszty sprzedanych" (układ kalkulacyjny RZiS,
    # np. DMG) całość kosztów działalności podstawowej jest zapisana w pozycji
    # "Koszty administracyjne". Używamy jej jako zastępczej wartości dla
    # wyświetlania wartości bezwzględnej Kosztów (patrz Tabela 13 w raporcie MKFP).
    #
    # UWAGA: jeśli spółka stosuje układ kalkulacyjny, EMIS zapisuje
    # Zysk brutto ze sprzedaży == Przychody (bo nie ma komponentów do wyliczenia).
    # W takim przypadku "Marża brutto sprzedaży (%)" pozostaje NIEZDEFINIOWANA
    # (NaN → N/D), bo metodologicznie oznacza co innego niż dla układu porównawczego
    # (34% u Harpera to marża przed kosztami sprzedaży/zarządu, a analogiczne
    # wyliczenie dla DMG dałoby ~11% czyli wartość po tych kosztach - nieporównywalne).
    ksp = np.abs(data['koszty_sprzedanych'])
    koszty_adm_abs = np.abs(data['koszty_administracyjne'])
    # Wykrywamy układ kalkulacyjny: Zysk brutto == Przychody (z małą tolerancją na zaokrąglenia)
    kalkulacyjny = np.isclose(zysk_brutto, przych, rtol=1e-6) & (przych > 0)
    # Dla układu kalkulacyjnego: weź koszty_administracyjne (to całość kosztów podstawowej działalności)
    # Dla układu porównawczego: wylicz z różnicy Przychody - Zysk brutto
    ksp_fallback = np.where(kalkulacyjny, koszty_adm_abs, przych - zysk_brutto)
    ksp_final = np.where(np.isnan(ksp), ksp_fallback, ksp)

    # Marża brutto sprzedaży: liczona spójnie z wartością bezwzględną kosztów (ksp_final).
    # Dla Harpera (układ porównawczy) ksp_final = oryginalne Koszty sprzedanych → wynik
    # identyczny jak Zysk brutto / Przychody. Dla DMG (układ kalkulacyjny) ksp_final =
    # |Koszty administracyjne| → marża wyliczana jest jako (Przychody − pełne koszty działalności
    # podstawowej) / Przychody, co jest spójne z wartościami w Tabeli 13 raportu MKFP.
    marza_brutto_vals = _safe_div(przych - ksp_final, przych) * 100

    return {
        # --- Bezwzględne (dane surowe w tys. PLN) ---
        'przychody': przych,
        'koszty_sprzedanych': ksp_final,
        'zysk_operacyjny': ebit,
        'zysk_netto': zysk_netto,
        # --- Względne (w %) ---
        # Wzór: Zysk brutto ze sprzedaży / Przychody * 100%
        'marza_brutto': marza_brutto_vals,
        # Wzór: EBIT / Przychody * 100%
        'ros_operacyjny': _safe_div(ebit, przych) * 100,
        # Wzór: Zysk netto / Przychody * 100%
        'ros_netto': _safe_div(zysk_netto, przych) * 100,
        # Wzór: Zysk netto / Aktywa * 100%
        'roa': _safe_div(zysk_netto, aktywa) * 100,
        # Wzór: Zysk netto / Kapitał własny * 100%
        'roe': _safe_div(zysk_netto, kw) * 100,
    }


def calc_asset_capital(data: Dict) -> Dict[str, np.ndarray]:
    """
    Wskaźniki sytuacji majątkowo-kapitałowej z rozdziału 3:
    1) Ogólne zadłużenie
    2) D/E (zadłużenie kapitału własnego)
    3) Pokrycie rzeczowych AT kapitałem własnym
    4) Złota reguła finansowa
    5) Rotacja aktywów
    """
    zo = data['zobowiazania_ogolem']
    ao_tot = data['aktywa_ogolem']
    kw = data['kapital_wlasny']
    zd = data['zobow_dlugoterm']
    rat = data['rzeczowe_aktywa_trwale']
    przych = data['przychody_netto_sprzedaz']

    return {
        # Wzór: Zobow. ogółem / Aktywa * 100%. Wzorzec: <50-60%
        'ogolne_zadluzenie': _safe_div(zo, ao_tot) * 100,
        # Wzór: Zobow. ogółem / Kapitał własny. Wzorzec: <1.0-2.0
        'de': _safe_div(zo, kw),
        # Wzór: Kapitał własny / Rzeczowe AT. Wzorzec: >=1.0
        'pokrycie_rat_kw': _safe_div(kw, rat),
        # Wzór: (KW + Zob. długot.) / Rzeczowe AT. Wzorzec: >=1.0
        'zlota_regula': _safe_div(kw + zd, rat),
        # Wzór: Przychody netto / Aktywa
        'rotacja_aktywow': _safe_div(przych, ao_tot),
    }


def calc_market(data: Dict, ratios: Dict, negative_as_is: bool = True) -> Dict[str, np.ndarray]:
    """
    Wskaźniki pozycji rynkowej z rozdziału 4:
    1) C/Z (P/E)
    2) P/S
    3) P/EBITDA
    4) EV/Przychody
    5) EV/EBIT

    Dla danych rynkowych (kapitalizacja, EV) używamy plików ratios z EMIS.

    Parametr `negative_as_is`:
    - True (domyślnie, zgodne z EMIS): ujemne wartości zysku/EBIT przechodzą -
      wskaźnik zostaje policzony matematycznie (np. Harper 2022 → C/Z = -4,42x).
      Interpretacja: ujemna wartość oznacza stratę netto; nie jest to miara wyceny,
      a jedynie sygnał problemu. Tylko zero tnie się na N/D (dzielenie przez 0).
    - False (zgodne z raportem Word, Tabela 26): ujemne wartości zysku traktowane
      są jako brak sensu analitycznego (zgodnie z praktyką Grahama/CFA) i zwracane
      jako NaN (N/D).
    """
    kap = ratios.get('kapitalizacja_rynkowa', np.full(5, np.nan))
    ev = ratios.get('wartosc_przedsiebiorstwa', np.full(5, np.nan))
    przych = data['przychody_netto_sprzedaz']
    zysk_netto = data['zysk_netto']
    ebitda = data['ebitda']
    ebit = data['zysk_operacyjny']

    if negative_as_is:
        # Tylko zero tnie się na N/D (dzielenie przez 0 - matematycznie nieokreślone)
        zysk_netto_safe = np.where(zysk_netto == 0, np.nan, zysk_netto)
        ebit_safe = np.where(ebit == 0, np.nan, ebit)
        ebitda_safe = np.where(ebitda == 0, np.nan, ebitda)
    else:
        # Strata lub EBIT ~ 0 → nie ma sensu liczyć mnożnika (N/D)
        zysk_netto_safe = np.where(zysk_netto <= 0, np.nan, zysk_netto)
        ebit_safe = np.where(ebit <= 0, np.nan, ebit)
        ebitda_safe = np.where(ebitda <= 0, np.nan, ebitda)

    return {
        'pe': _safe_div(kap, zysk_netto_safe),
        'ps': _safe_div(kap, przych),
        'p_ebitda': _safe_div(kap, ebitda_safe),
        'ev_rev': _safe_div(ev, przych),
        'ev_ebit': _safe_div(ev, ebit_safe),
    }


# =============================================================================
# CZĘŚĆ 4: MODELE DYSKRYMINACYJNE (ROZDZIAŁ 5)
# =============================================================================

def calc_bankruptcy_models(data: Dict) -> Dict[str, np.ndarray]:
    """
    Pięć polskich modeli dyskryminacyjnych (A.Hołda, D.Wierzba,
    Pogodzińska-Sojak, B.Prusak P1, poznański). Zwraca słownik:
    {nazwa_modelu: np.array([v2020..v2024])}.

    Uwaga: model Hołdy wymaga danych "średniorocznych" (suma bilansowa/zobow.
    średnie). Z powodu ograniczonej dostępności historii w plikach EMIS stosujemy
    wartości na dzień bilansowy - to samo uproszczenie jest zadeklarowane
    w rozdziale 5 (patrz przypis * w pliku rozdzial5_v2.docx).
    """
    # Wyciągamy potrzebne pozycje
    ao = data['aktywa_obrotowe']
    zk = data['zobow_krotkoterm']
    zo = data['zobowiazania_ogolem']
    aktywa = data['aktywa_ogolem']
    zysk_netto = data['zysk_netto']
    przych = data['przychody_netto_sprzedaz']
    zap = data['zapasy']
    zysk_brutto = data['zysk_brutto']
    ebit = data['zysk_operacyjny']
    amort = np.abs(data['amortyzacja'])  # EMIS daje ujemnie
    kw = data['kapital_wlasny']
    zd = data['zobow_dlugoterm']
    zysk_brutto_sprzedaz = data['zysk_brutto_sprzedaz']
    koszty_razem = _kws_suma(data)

    # --- Model A.Hołdy ---
    # Z_H = 0,605 + 0,681·X₁ – 0,0196·X₂ + 0,00969·X₃ + 0,000672·X₄ + 0,157·X₅
    # X₁ = AO/ZK; X₂ = ZO/Aktywa*100; X₃ = ZN/Aktywa*100; X₄ = ZK*360/koszty; X₅ = Przychody/Aktywa
    X1_h = _safe_div(ao, zk)
    X2_h = _safe_div(zo, aktywa) * 100
    X3_h = _safe_div(zysk_netto, aktywa) * 100
    X4_h = _safe_div(zk * 360, koszty_razem)
    X5_h = _safe_div(przych, aktywa)
    Z_H = (0.605 + 0.681 * X1_h - 0.0196 * X2_h + 0.00969 * X3_h
           + 0.000672 * X4_h + 0.157 * X5_h)

    # --- Model D.Wierzby ---
    # Z_W = 3,26·X₁ + 2,16·X₂ + 0,69·X₃ + 0,3·X₄
    # X₁=(EBIT-Amort)/Aktywa; X₂=(EBIT-Amort)/Przychody;
    # X₃=(AO-ZK)/Aktywa; X₄=AO/Zobow.ogółem
    X1_w = _safe_div(ebit - amort, aktywa)
    X2_w = _safe_div(ebit - amort, przych)
    X3_w = _safe_div(ao - zk, aktywa)
    X4_w = _safe_div(ao, zo)
    Z_W = 3.26 * X1_w + 2.16 * X2_w + 0.69 * X3_w + 0.3 * X4_w

    # --- Model Pogodzińska-Sojak ---
    # Z₁ = 0,644741·X₁ + 0,912304·X₂
    # X₁=(AO-Zapasy)/ZK (szybka płynność); X₂=Zysk brutto/Przychody
    X1_ps = _safe_div(ao - zap, zk)
    X2_ps = _safe_div(zysk_brutto, przych)
    Z_PS = 0.644741 * X1_ps + 0.912304 * X2_ps

    # --- Model Prusaka P1 ---
    # P₁ = –1,5685 + 6,5245·X₁ + 0,148·X₂ + 0,4061·X₃ + 2,1754·X₄
    # X₁=EBIT/Aktywa; X₂=koszty operacyjne/ZK (bez pożyczek krótkoterm.);
    # X₃=AO/ZK (bieżąca płynność); X₄=EBIT/Przychody (marża operacyjna)
    pozyczki_kk = data.get('pozyczki_krotkoterm', np.full(5, np.nan))
    # Jeśli brak pozycji "Pożyczki Krótkoterminowe" → traktujemy jako 0
    pozyczki_kk_safe = np.where(np.isnan(pozyczki_kk), 0, pozyczki_kk)
    zk_bez_pozyczek = zk - pozyczki_kk_safe
    X1_p = _safe_div(ebit, aktywa)
    X2_p = _safe_div(koszty_razem, zk_bez_pozyczek)
    X3_p = _safe_div(ao, zk)
    X4_p = _safe_div(ebit, przych)
    P1 = -1.5685 + 6.5245 * X1_p + 0.148 * X2_p + 0.4061 * X3_p + 2.1754 * X4_p

    # --- Model "poznański" (Hamrol, Czajka, Piechocki) ---
    # Z_P = –2,368 + 3,562·X₁ + 1,588·X₂ + 4,288·X₃ + 6,719·X₄
    # X₁=ZN/Aktywa (ROA); X₂=(AO-Zapasy)/ZK; X₃=(KW+ZD)/Aktywa;
    # X₄=Wynik ZE SPRZEDAŻY/Przychody (NIE zysk brutto ze sprzedaży!)
    # Wynik ze sprzedaży = Zysk brutto ze sprzedaży - Koszty sprzedaży - Koszty administracyjne
    # W pliku EMIS "Koszty sprzedaży" i "Koszty administracyjne" są już ujemne,
    # więc wynik ze sprzedaży = zysk_brutto_sprzedaz + koszty_sprzedazy + koszty_administracyjne
    ks_safe = np.where(np.isnan(data['koszty_sprzedazy']), 0, data['koszty_sprzedazy'])
    ka_safe = np.where(np.isnan(data['koszty_administracyjne']), 0, data['koszty_administracyjne'])
    wynik_ze_sprzedazy = zysk_brutto_sprzedaz + ks_safe + ka_safe
    X1_pz = _safe_div(zysk_netto, aktywa)
    X2_pz = _safe_div(ao - zap, zk)
    X3_pz = _safe_div(kw + zd, aktywa)
    X4_pz = _safe_div(wynik_ze_sprzedazy, przych)
    Z_P = -2.368 + 3.562 * X1_pz + 1.588 * X2_pz + 4.288 * X3_pz + 6.719 * X4_pz

    return {
        'holda': Z_H,
        'wierzba': Z_W,
        'pogodzinska_sojak': Z_PS,
        'prusak_p1': P1,
        'poznanski': Z_P,
    }


# =============================================================================
# CZĘŚĆ 5: MODELE DYSKRYMINACYJNE DLA SEKTORA (z EXPORT-8)
# =============================================================================
# UWAGA METODOLOGICZNA: dla sektora liczymy medianę wartości funkcji dla ~1000
# spółek (a nie funkcję median - to byłoby matematycznie niepoprawne).
# Ponieważ EXPORT-8 nie zawiera WSZYSTKICH komponentów (np. X₄ Hołdy = ZK*360/koszty
# nie jest tam wyliczany wprost), dla brakujących X-ów stosujemy aproksymacje
# lub pomijamy dane spółki (NaN-safe median).

def calc_sector_bankruptcy_models(export8_file_like) -> Dict[str, np.ndarray]:
    """
    Liczy mediany wartości funkcji dyskryminacyjnych dla sektora,
    iterując przez każdą spółkę z EXPORT-8. Dla spółek z brakami danych
    w komponentach - ich wartości są NaN i nie biorą udziału w medianie.
    """
    df = pd.read_excel(export8_file_like, sheet_name=0, header=None)

    # Pomocnicza: wyciągnij macierz (n_firm × 5 lat) dla danego wskaźnika
    def get_matrix(col_start):
        data = df.iloc[9:, col_start:col_start + 5].apply(pd.to_numeric, errors='coerce').values
        # Odwracamy kolejność lat na chronologiczną (2020..2024)
        return data[:, ::-1]

    # Wyciągamy komponenty dostępne w EXPORT-8
    roa = get_matrix(_EXPORT8_INDICATOR_COLS['roa'])                  # % (ROA dla X3 Hołdy, X1 poznańskiego)
    bp = get_matrix(_EXPORT8_INDICATOR_COLS['biezaca_plynnosc'])      # X1 Hołdy, X3 Prusaka
    sp = get_matrix(_EXPORT8_INDICATOR_COLS['szybka_plynnosc'])       # X1 Pogodzińska, X2 poznańskiego
    oz = get_matrix(_EXPORT8_INDICATOR_COLS['ogolne_zadluzenie'])     # % (X2 Hołdy)
    ra = get_matrix(_EXPORT8_INDICATOR_COLS['rotacja_aktywow'])       # X5 Hołdy
    marza_brutto_sprz = get_matrix(_EXPORT8_INDICATOR_COLS['marza_brutto_sprzedaz'])  # % (X2 Pogodz., X4 poznański)
    marza_oper = get_matrix(_EXPORT8_INDICATOR_COLS['marza_operacyjna'])  # % (X4 Prusaka, bazuje na EBIT)
    marza_netto = get_matrix(_EXPORT8_INDICATOR_COLS['rentownosc_netto'])  # % (pomocniczo)
    ebitda_marza = get_matrix(_EXPORT8_INDICATOR_COLS['ebitda_marza'])  # % (aproksymacja X2 Wierzby)
    cf_aktywa = get_matrix(_EXPORT8_INDICATOR_COLS['cf_aktywa'])      # % (aproksymacja X1 Wierzby, X5 Hołdy X3)
    dlug_kap = get_matrix(_EXPORT8_INDICATOR_COLS['dlug_kapital'])    # % (aproksymacja X3 poznańskiego)

    # --- Model Hołdy ---
    # X₁ = bieżąca płynność; X₂ = zadłużenie %; X₃ = ROA %;
    # X₄ = ZK*360/koszty - BRAK, aproksymacja przez średnią dni zobowiązań ~ 60 (heurystyka branżowa)
    # X₅ = rotacja aktywów
    # Podstawiamy X₄ = 60 (typowe DPO w sektorze FMCG/Chem.)
    X4_h_approx = 60
    Z_H = (0.605 + 0.681 * bp - 0.0196 * oz + 0.00969 * roa
           + 0.000672 * X4_h_approx + 0.157 * ra)

    # --- Model Wierzby ---
    # X₁ = (EBIT - Amort)/Aktywa. Aproksymacja: marża EBITDA × rotacja_aktywów
    # (EBITDA = EBIT + Amortyzacja, więc EBIT - Amort = 2*EBIT - EBITDA ≈ mniej niż marża EBITDA)
    # Prosta aproksymacja: X₁ ≈ marża_oper% / 100 × rotacja_aktywów (pomijamy wpływ amortyzacji)
    # Ale model Wierzby jest wrażliwy - dokładniej: X₁ = (marża_oper - marża_amortyzacji) × rotacja
    # Dla uproszczenia: X₁ ≈ (marża_oper/100) × rotacja (pomijamy dodatkowe odjęcie amortyzacji)
    X1_w_approx = (marza_oper / 100) * ra
    X2_w_approx = marza_oper / 100  # (EBIT - Amort)/Przychody ≈ marża operacyjna (uproszczenie)
    # X₃ = (AO - ZK)/Aktywa = kapitał obrotowy/aktywa. Brak wprost - aproksymacja:
    # X₃ ≈ (AO/Aktywa) - (ZK/Aktywa). Nie mamy tych proporcji wprost, podstawiamy szacunek
    # (AO/Aktywa) ≈ 0.5, (ZK/Aktywa) ≈ ogólne_zadłużenie/2 (zakładając 50% zobowiązań = ZK)
    X3_w_approx = 0.5 - (oz / 100) * 0.5
    # X₄ = AO/Zobow. ogółem - z płynności bieżącej (AO/ZK) i oz: AO/ZO = AO/ZK × ZK/ZO ≈ bp × 0.5
    X4_w_approx = bp * 0.5
    Z_W = 3.26 * X1_w_approx + 2.16 * X2_w_approx + 0.69 * X3_w_approx + 0.3 * X4_w_approx

    # --- Model Pogodzińska-Sojak ---
    # X₁ = szybka płynność; X₂ = zysk brutto / przychody
    # Aproksymacja X₂: przez marżę zysku brutto ze sprzedaży × współczynnik (marża brutto - koszty finansowe).
    # W EXPORT-8 mamy marża brutto ze sprzedaży - to nie to samo co zysk brutto / przychody w modelu,
    # ale przybliżenie jest rozsądne: marża oper / 100
    X2_ps_approx = marza_oper / 100
    Z_PS = 0.644741 * sp + 0.912304 * X2_ps_approx

    # --- Model Prusaka P1 ---
    # X₁ = EBIT/Aktywa = marża_oper × rotacja_aktywów (w ułamku)
    X1_p = (marza_oper / 100) * ra
    # X₂ = koszty operacyjne / ZK. Brak wprost; aproksymacja przez 1/bp × (1 - marża_oper/100) × rotacja_aktywów × ogolne_zadluzenie
    # Uproszczenie: X₂ ≈ (1/bp) × ... - pozostawiamy stałą = 4 (typowa wartość dla polskich spółek prod.)
    X2_p_approx = 4.0
    X3_p = bp
    X4_p = marza_oper / 100
    P1 = -1.5685 + 6.5245 * X1_p + 0.148 * X2_p_approx + 0.4061 * X3_p + 2.1754 * X4_p

    # --- Model poznański ---
    # X₁ = ROA (ułamek); X₂ = szybka płynność; X₃ = (KW+ZD)/Aktywa; X₄ = zysk sprzedaży/przychody
    X1_pz = roa / 100
    X2_pz = sp
    # X₃: KW+ZD / Aktywa. Znając ogólne zadłużenie = ZO/Aktywa i że ZO = ZD + ZK,
    # jeśli przyjmiemy, że ZD ≈ ZO/2 (typowy podział), to X₃ = (1 - ZO/Aktywa) + ZO/2/Aktywa = 1 - oz/200
    X3_pz_approx = 1 - (oz / 200)
    X4_pz = marza_brutto_sprz / 100  # Zysk brutto ze sprzedaży / Przychody
    Z_P = -2.368 + 3.562 * X1_pz + 1.588 * X2_pz + 4.288 * X3_pz_approx + 6.719 * X4_pz

    # Mediany po kolumnach (lata 2020..2024), ignorując NaN
    def med(m):
        return np.nanmedian(m, axis=0)

    return {
        'holda': med(Z_H),
        'wierzba': med(Z_W),
        'pogodzinska_sojak': med(Z_PS),
        'prusak_p1': med(P1),
        'poznanski': med(Z_P),
    }


# =============================================================================
# CZĘŚĆ 6: WSKAŹNIKI SEKTOROWE - POCHODNE Z MEDIAN EMIS
# =============================================================================

def map_sector_to_liquidity(sector_med: Dict) -> Dict[str, np.ndarray]:
    """Mapuje wskaźniki sektorowe EMIS na strukturę wskaźników płynności."""
    return {
        'biezaca': sector_med.get('biezaca_plynnosc'),
        'szybka': sector_med.get('szybka_plynnosc'),
        'gotowkowa': sector_med.get('gotowkowa_plynnosc'),
        'wydajnosc_cf': sector_med.get('cf_przychody'),
        'cf_zobow_krotk': sector_med.get('cf_zk'),
        'cf_ebit': sector_med.get('cf_ebit'),
    }


def map_sector_to_profitability(sector_med: Dict) -> Dict[str, np.ndarray]:
    """Mapuje wskaźniki sektorowe EMIS na strukturę wskaźników rentowności."""
    return {
        'marza_brutto': sector_med.get('marza_brutto_sprzedaz'),
        'ros_operacyjny': sector_med.get('marza_operacyjna'),
        'ros_netto': sector_med.get('rentownosc_netto'),
        'roa': sector_med.get('roa'),
        'roe': sector_med.get('roe'),
    }


def map_sector_to_asset_capital(sector_med: Dict) -> Dict[str, np.ndarray]:
    """Mapuje wskaźniki sektorowe EMIS na strukturę sytuacji majątkowo-kapitałowej.

    Dla wskaźników niedostępnych wprost w EMIS stosujemy wyliczenia pośrednie:
    - Pokrycie PP&E kapitałem własnym = (1 - ZO/Aktywa) / (PP&E/Aktywa)
      = (100 - ogólne_zadłużenie%) / rat_aktywa%
    - Złota reguła finansowa = (1 - ZKT/Aktywa) / (PP&E/Aktywa), gdzie
      ZKT/Aktywa = (ZKT/ZO) * (ZO/Aktywa); mediana wyliczana per-spółka
      w load_sector_medians()."""
    oz = sector_med.get('ogolne_zadluzenie')      # % (ZO/Aktywa)
    rat = sector_med.get('rat_aktywa')            # % (PP&E/Aktywa)
    pokrycie = None
    if oz is not None and rat is not None:
        with np.errstate(divide='ignore', invalid='ignore'):
            pokrycie = np.where(rat == 0, np.nan, (100 - oz) / rat)

    return {
        'ogolne_zadluzenie': sector_med.get('ogolne_zadluzenie'),
        'de': sector_med.get('dlug_kapital') / 100 if sector_med.get('dlug_kapital') is not None else None,
        'pokrycie_rat_kw': pokrycie,
        'zlota_regula': sector_med.get('zlota_regula'),
        'rotacja_aktywow': sector_med.get('rotacja_aktywow'),
    }


def map_sector_to_market(market_med: Dict) -> Dict[str, np.ndarray]:
    """Mapuje wskaźniki rynkowe sektorowe (z EXPORT-9) na strukturę rozdz. 4."""
    return {
        'pe': market_med.get('pe'),
        'ps': market_med.get('ps'),
        'p_ebitda': market_med.get('p_ebitda'),
        'ev_rev': market_med.get('ev_rev'),
        'ev_ebit': market_med.get('ev_ebit'),
    }


# =============================================================================
# CZĘŚĆ 7: KLASYFIKACJA MODELI DYSKRYMINACYJNYCH
# =============================================================================

# Progi klasyfikacyjne z rozdziału 5 (plik rozdzial5_v2.docx)
# Każdy model: (próg_bezpieczny, dolny_limit_szarej_strefy)
# Interpretacja: wartość > próg_bezp. → "+", wartość < dolny_limit → "–",
# pomiędzy → "+/–" (szara strefa).
MODEL_THRESHOLDS = {
    'holda': (0.1, -0.3),              # szara strefa (-0.3; 0.1)
    'wierzba': (0.0, 0.0),             # brak szarej strefy - próg 0
    'pogodzinska_sojak': (0.090, -0.454),  # szara strefa (-0.454; 0.090)
    'prusak_p1': (0.65, -0.13),        # szara strefa (-0.13; 0.65)
    'poznanski': (0.0, 0.0),           # próg 0, brak szarej strefy
}


def classify(model_key: str, value: float) -> str:
    """Klasyfikuje wynik modelu jako '+', '-' lub '+/-' (ASCII)."""
    if pd.isna(value):
        return 'N/D'
    upper, lower = MODEL_THRESHOLDS[model_key]
    if value >= upper:
        return '+'
    elif value <= lower:
        return '-'
    else:
        return '+/-'


# =============================================================================
# CZĘŚĆ 8: METADANE WSKAŹNIKÓW (opisy, wzory, wartości wzorcowe z Word-ów)
# =============================================================================
# Teksty pochodzą bezpośrednio z plików Projekt_MKFP.docx i rozdzial*_*.docx.

INDICATOR_META = {
    # --- PŁYNNOŚĆ STATYCZNA ---
    'biezaca': {
        'name': 'Wskaźnik płynności bieżącej',
        'formula': 'Aktywa obrotowe / Zobowiązania krótkoterminowe',
        'reference': '1,2 – 2,0',
        'unit': 'x',
        'description': (
            'Mierzy zdolność pokrycia zobowiązań krótkoterminowych aktywami '
            'obrotowymi. Wartość poniżej 1,0 oznacza, że spółka nie jest w stanie '
            'pokryć wszystkich zobowiązań krótkoterminowych nawet przy '
            'spieniężeniu całości majątku obrotowego.'
        ),
    },
    'szybka': {
        'name': 'Wskaźnik płynności szybkiej',
        'formula': '(Aktywa obrotowe − Zapasy) / Zobowiązania krótkoterminowe',
        'reference': '1,0 – 1,2',
        'unit': 'x',
        'description': (
            'Eliminuje zapasy z aktywów obrotowych. Mierzy zdolność firmy do '
            'wywiązywania się z krótkoterminowych zobowiązań poprzez jej '
            'najbardziej płynne aktywa. Im wyższy wskaźnik, tym lepsza '
            'sytuacja finansowa firmy. Szczególnie istotny w branży '
            'kosmetyczno-higienicznej, gdzie zapasy mogą stanowić znaczną '
            'część aktywów obrotowych.'
        ),
    },
    'gotowkowa': {
        'name': 'Wskaźnik płynności gotówkowej',
        'formula': 'Środki pieniężne / Zobowiązania krótkoterminowe',
        'reference': '0,1 – 0,2',
        'unit': 'x',
        'description': (
            'Najbardziej restrykcyjna miara, uwzględniająca wyłącznie środki '
            'pieniężne. Najbardziej konserwatywny miernik zdolności '
            'przedsiębiorstwa do spłaty zobowiązań krótkoterminowych. '
            'Wskaźnik jest szczególnie przydatny, gdy jest analizowany na '
            'linii trendu.'
        ),
    },
    # --- PŁYNNOŚĆ DYNAMICZNA ---
    'wydajnosc_cf': {
        'name': 'Wskaźnik wydajności gotówkowej sprzedaży',
        'formula': 'CF z działalności operacyjnej / Przychody ze sprzedaży × 100%',
        'reference': '> 5%',
        'unit': '%',
        'description': (
            'Mierzy, jaka część przychodów przekształca się w gotówkę '
            'operacyjną. Pozwala ocenić efektywność monetyzacji sprzedaży '
            'niezależnie od wielkości spółki.'
        ),
    },
    'cf_zobow_krotk': {
        'name': 'Wystarczalność CF operacyjnego na zobowiązania krótkoterminowe',
        'formula': 'CF operacyjny / Zobowiązania krótkoterminowe',
        'reference': 'im wyższy, tym lepiej',
        'unit': 'x',
        'description': (
            'Określa pokrycie zobowiązań krótkoterminowych gotówką operacyjną. '
            'Daje bezpośrednią odpowiedź na pytanie o zdolność obsługi '
            'bieżącego zadłużenia z własnej działalności.'
        ),
    },
    'cf_ebit': {
        'name': 'Relacja CF operacyjnego do EBIT',
        'formula': 'CF operacyjny / EBIT × 100%',
        'reference': '> 100%',
        'unit': '%',
        'description': (
            'Mierzy monetyzację zysku operacyjnego, czyli ile gotówki generuje '
            'każda złotówka EBIT. Wartość powyżej 100% oznacza, że gotówka '
            'przewyższa zysk księgowy.'
        ),
    },
    # --- RENTOWNOŚĆ ---
    'przychody': {
        'name': 'Przychody netto ze sprzedaży',
        'formula': '—',
        'reference': '—',
        'unit': 'tys. PLN',
        'description': 'Bezwzględna wartość przychodów netto ze sprzedaży.',
    },
    'koszty_sprzedanych': {
        'name': 'Koszty sprzedanych produktów, towarów i materiałów',
        'formula': '—',
        'reference': '—',
        'unit': 'tys. PLN',
        'description': 'Bezwzględna wartość kosztów sprzedanych produktów.',
    },
    'zysk_operacyjny': {
        'name': 'Zysk z działalności operacyjnej (EBIT)',
        'formula': '—',
        'reference': '—',
        'unit': 'tys. PLN',
        'description': 'Bezwzględna wartość zysku operacyjnego.',
    },
    'zysk_netto': {
        'name': 'Zysk netto (strata netto)',
        'formula': '—',
        'reference': '—',
        'unit': 'tys. PLN',
        'description': 'Bezwzględna wartość zysku netto.',
    },
    'marza_brutto': {
        'name': 'Rentowność brutto sprzedaży',
        'formula': 'Zysk brutto ze sprzedaży / Przychody ze sprzedaży × 100%',
        'reference': 'sektor ~20-40%',
        'unit': '%',
        'description': (
            'Udział zysku brutto ze sprzedaży w przychodach. Pokazuje '
            'wartość dodaną na pierwszym poziomie RZiS - przed uwzględnieniem '
            'kosztów sprzedaży i zarządu.'
        ),
    },
    'ros_operacyjny': {
        'name': 'Rentowność operacyjna sprzedaży',
        'formula': 'EBIT / Przychody ze sprzedaży × 100%',
        'reference': 'sektor ~6-8%',
        'unit': '%',
        'description': (
            'Mierzy udział zysku z działalności operacyjnej (EBIT) w '
            'przychodach. Uwzględnia koszty sprzedaży i zarządu, dając '
            'pełniejszy obraz efektywności operacyjnej.'
        ),
    },
    'ros_netto': {
        'name': 'Rentowność netto sprzedaży (ROS)',
        'formula': 'Zysk netto / Przychody ze sprzedaży × 100%',
        'reference': 'sektor ~5-6%',
        'unit': '%',
        'description': (
            'Mierzy udział zysku netto w przychodach ze sprzedaży. '
            'Uwzględnia wszystkie koszty, w tym finansowe i podatkowe. '
            'Jest końcową miarą rentowności sprzedaży.'
        ),
    },
    'roa': {
        'name': 'Rentowność aktywów (ROA)',
        'formula': 'Zysk netto / Aktywa ogółem × 100%',
        'reference': 'sektor ~6-8%',
        'unit': '%',
        'description': (
            'Mierzy efektywność wykorzystania całości majątku spółki do '
            'generowania zysku. Im wyższa wartość, tym efektywniej '
            'wykorzystywane są aktywa.'
        ),
    },
    'roe': {
        'name': 'Rentowność kapitału własnego (ROE)',
        'formula': 'Zysk netto / Kapitał własny × 100%',
        'reference': 'sektor ~11-17%',
        'unit': '%',
        'description': (
            'Mierzy stopę zwrotu z kapitału zainwestowanego przez '
            'akcjonariuszy. Kluczowy wskaźnik dla inwestorów - informuje '
            'o efektywności pomnażania kapitału właścicielskiego.'
        ),
    },
    # --- SYTUACJA MAJĄTKOWO-KAPITAŁOWA ---
    'ogolne_zadluzenie': {
        'name': 'Wskaźnik ogólnego zadłużenia',
        'formula': 'Zobowiązania ogółem / Aktywa ogółem × 100%',
        'reference': '< 50-60% (bezpiecznie); 60-70% podwyższone ryzyko; >70% wysokie ryzyko',
        'unit': '%',
        'description': (
            'Wyraża, jaka część aktywów ogółem finansowana jest przez '
            'zobowiązania (kapitał obcy). Im wyższa wartość, tym większe '
            'uzależnienie od zewnętrznych źródeł finansowania i wyższe '
            'ryzyko finansowe.'
        ),
    },
    'de': {
        'name': 'Wskaźnik zadłużenia kapitału własnego (D/E)',
        'formula': 'Zobowiązania ogółem / Kapitał własny',
        'reference': '< 1,0 niskie ryzyko; 1-2 umiarkowane; 2-3 podwyższone; >3 wysokie',
        'unit': 'x',
        'description': (
            'Ilustruje, ile jednostek kapitału obcego przypada na każdą '
            'jednostkę kapitału własnego. Bezpośrednia miara dźwigni '
            'finansowej i wrażliwości spółki na wzrost kosztów obsługi długu.'
        ),
    },
    'pokrycie_rat_kw': {
        'name': 'Pokrycie rzeczowych aktywów trwałych kapitałem własnym',
        'formula': 'Kapitał własny / Rzeczowe aktywa trwałe',
        'reference': '≥ 1,0 (pełne pokrycie)',
        'unit': 'x',
        'description': (
            'Sprawdza, czy posiadane środki trwałe pokryte są w pełni przez '
            'środki własne. Jedna z podstawowych zasad bezpieczeństwa '
            'finansowego - trwałe składniki majątku powinny być finansowane '
            'trwałymi źródłami.'
        ),
    },
    'zlota_regula': {
        'name': 'Wskaźnik złotej reguły finansowej',
        'formula': '(Kapitał własny + Zobow. długoterminowe) / Rzeczowe AT',
        'reference': '≥ 1,0 (pełne spełnienie)',
        'unit': 'x',
        'description': (
            'Weryfikuje, czy majątek rzeczowy finansowany jest przez kapitał '
            'długoterminowy (własny lub pożyczony na długi termin). '
            'Złagodzona wersja złotej reguły bilansowej.'
        ),
    },
    'rotacja_aktywow': {
        'name': 'Wskaźnik rotacji aktywów',
        'formula': 'Przychody ze sprzedaży / Aktywa ogółem',
        'reference': 'sektor ~1,28-1,48; < 0,8 niepokojąco niski',
        'unit': 'x',
        'description': (
            'Mierzy efektywność generowania przychodów przez zaangażowany '
            'majątek. Wyższa wartość oznacza, że spółka lepiej "pracuje" '
            'swoją bazą aktywów.'
        ),
    },
    # --- POZYCJA RYNKOWA ---
    'pe': {
        'name': 'Wskaźnik C/Z (P/E)',
        'formula': 'Kapitalizacja rynkowa / Zysk netto',
        'reference': 'branża 8-15x; sektor 7-11x',
        'unit': 'x',
        'description': (
            'Informuje, ile razy rynkowa cena akcji przekracza zysk netto '
            'przypadający na jedną akcję. Niższy C/Z przy porównywalnych '
            'perspektywach wzrostu może świadczyć o niedowartościowaniu; '
            'bardzo wysoki - o oczekiwaniach dynamicznego wzrostu. '
            'Wartości ujemne oznaczają stratę netto i nie są traktowane jako '
            'miara wyceny (sygnalizują problem finansowy - por. Graham).'
        ),
    },
    'ps': {
        'name': 'Wskaźnik P/S (Cena do przychodów)',
        'formula': 'Kapitalizacja rynkowa / Przychody netto ze sprzedaży',
        'reference': 'sektor ~0,38-0,69x',
        'unit': 'x',
        'description': (
            'Jedna z najbardziej odpornych miar wyceny - w przeciwieństwie '
            'do C/Z nie traci sensu w latach strat. Wartości poniżej 0,5x '
            'wskazują na niską wycenę, powyżej 2x - na wycenę wzrostową.'
        ),
    },
    'p_ebitda': {
        'name': 'Wskaźnik P/EBITDA',
        'formula': 'Kapitalizacja rynkowa / EBITDA',
        'reference': 'sektor ~3,6-5,9x; < 3x tanio; > 10x drogo',
        'unit': 'x',
        'description': (
            'Łączy zalety C/Z z odpornością na manipulacje rachunkowe. EBITDA '
            'jest bardziej stabilna niż zysk netto i lepiej oddaje zdolność '
            'spółki do generowania gotówki operacyjnej. '
            'Wartości ujemne oznaczają ujemną EBITDA (głębokie problemy operacyjne).'
        ),
    },
    'ev_rev': {
        'name': 'Wskaźnik EV/Przychody',
        'formula': 'Wartość przedsiębiorstwa / Przychody netto ze sprzedaży',
        'reference': 'sektor ~0,66-0,93x',
        'unit': 'x',
        'description': (
            'Odnosi całkowitą wartość przedsiębiorstwa (kapitalizacja + dług '
            'netto) do przychodów. Miara niezależna od struktury kapitałowej, '
            'szeroko stosowana przy wycenie porównawczej i analizach M&A.'
        ),
    },
    'ev_ebit': {
        'name': 'Wskaźnik EV/EBIT',
        'formula': 'Wartość przedsiębiorstwa / EBIT',
        'reference': 'sektor ~8,7-11,3x; < 8x tanio',
        'unit': 'x',
        'description': (
            'Alternatywa dla EV/EBITDA uwzględniająca koszty amortyzacji. '
            'Wyklucza strukturę finansowania i efekty podatkowe, skupiając '
            'się na czystej efektywności operacyjnej. '
            'Wartości ujemne oznaczają stratę operacyjną (EBIT < 0) - sygnał '
            'nierentownej działalności podstawowej.'
        ),
    },
    # --- MODELE DYSKRYMINACYJNE ---
    'holda': {
        'name': 'Model A.Hołdy',
        'formula': 'Z_H = 0,605 + 0,681·X₁ − 0,0196·X₂ + 0,00969·X₃ + 0,000672·X₄ + 0,157·X₅',
        'reference': 'Z_H > 0: brak zagrożenia (+); szara strefa (-0,3; 0,1); Z_H < 0: zagrożenie (−)',
        'unit': '',
        'description': (
            'Model A.Hołdy (2001), zbudowany na próbie 80 polskich '
            'przedsiębiorstw (skuteczność 92,5%). X₁=AO/ZK, X₂=ZO/Aktywa·100%, '
            'X₃=Wynik netto/Aktywa·100%, X₄=ZK·360/koszty, X₅=Przychody/Aktywa.'
        ),
    },
    'wierzba': {
        'name': 'Model D.Wierzby',
        'formula': 'Z_W = 3,26·X₁ + 2,16·X₂ + 0,69·X₃ + 0,3·X₄',
        'reference': 'Z_W > 0: brak zagrożenia (+); Z_W < 0: zagrożenie (−)',
        'unit': '',
        'description': (
            'Model D.Wierzby (2000), próba 48 spółek (skuteczność 92,0% na '
            'rok przed upadłością). X₁=(EBIT-Amort)/Aktywa, X₂=(EBIT-Amort)/Przychody, '
            'X₃=Kapitał obrotowy/Aktywa, X₄=AO/Zobow. ogółem.'
        ),
    },
    'pogodzinska_sojak': {
        'name': 'Model M.Pogodzińskiej i S.Sojaka',
        'formula': 'Z₁ = 0,644741·X₁ + 0,912304·X₂',
        'reference': 'Z₁ > 0: brak zagrożenia (+); szara strefa (-0,454; 0,090); Z₁ < 0: zagrożenie (−)',
        'unit': '',
        'description': (
            'Model Pogodzińskiej-Sojaka (1995) - pionierski polski model '
            'dyskryminacyjny, skuteczność 80%. X₁=(AO-Zapasy)/ZK (płynność '
            'szybka), X₂=Zysk brutto/Przychody.'
        ),
    },
    'prusak_p1': {
        'name': 'Model B.Prusaka P1',
        'formula': 'P₁ = −1,5685 + 6,5245·X₁ + 0,148·X₂ + 0,4061·X₃ + 2,1754·X₄',
        'reference': 'P₁ > 0,65: brak zagrożenia (+); szara strefa (-0,13; 0,65); P₁ < -0,13: zagrożenie (−)',
        'unit': '',
        'description': (
            'Model Prusaka P1 (2005) - 80 spółek produkcyjnych MŚP, '
            'skuteczność 94,87%. X₁=EBIT/Aktywa, X₂=Koszty operacyjne/ZK, '
            'X₃=AO/ZK (bieżąca płynność), X₄=EBIT/Przychody (marża operacyjna).'
        ),
    },
    'poznanski': {
        'name': 'Model poznański',
        'formula': 'Z_P = −2,368 + 3,562·X₁ + 1,588·X₂ + 4,288·X₃ + 6,719·X₄',
        'reference': 'Z_P > 0: brak zagrożenia (+); Z_P < 0: zagrożenie (−)',
        'unit': '',
        'description': (
            'Model "poznański" (Hamrol, Czajka, Piechocki, 2004), próba '
            '100 spółek (skuteczność > 80%). X₁=ROA, X₂=płynność szybka, '
            'X₃=(KW+ZD)/Aktywa (udział kapitału stałego), X₄=Wynik sprzedaży/Przychody.'
        ),
    },
}
