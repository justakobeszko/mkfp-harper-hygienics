"""
app.py
======
Aplikacja Streamlit do zautomatyzowanej oceny kondycji finansowej przedsiębiorstwa.

Uruchomienie:
    pip install -r requirements.txt
    streamlit run app.py

Struktura interfejsu:
- Sidebar: uploadery 6 plików EMIS
- 5 zakładek odpowiadających rozdziałom raportu:
    1. Płynność finansowa  (statyczna + dynamiczna)
    2. Rentowność          (bezwzględna + względna)
    3. Sytuacja majątkowo-kapitałowa
    4. Pozycja rynkowa
    5. Analiza syntetyczna (modele predykcji bankructwa)
- Przycisk "Pobierz raport" (generuje .docx)
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from io import BytesIO

import financial_engine as fe
from financial_engine import YEARS, INDICATOR_META, MODEL_THRESHOLDS, classify
from report_generator import generate_report
from investor_view import render_investor_tab
from advanced_analysis import render_advanced_tab


# ============================================================================
# KONFIGURACJA STRONY
# ============================================================================

st.set_page_config(
    page_title="Analiza finansowa - MKFP",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ============================================================================
# POMOCNICZE FUNKCJE UI
# ============================================================================

def fmt_value(val, unit=''):
    """Formatuje pojedynczą wartość do wyświetlenia w tabeli."""
    if pd.isna(val):
        return "N/D"
    if unit == 'tys. PLN':
        return f"{val:,.0f}".replace(",", " ")
    if unit == '%':
        return f"{val:.2f}%"
    if unit == 'x':
        return f"{val:.2f}x"
    return f"{val:.3f}"


def build_comparison_df(spolka_vals, konkurent_vals, sektor_vals,
                       spolka_label, konkurent_label, sektor_label,
                       unit='') -> pd.DataFrame:
    """Buduje DataFrame z 3 wierszami (Spółka/Konkurent/Sektor) × 5 lat."""
    def row(vals):
        if vals is None:
            return ["—"] * len(YEARS)
        return [fmt_value(v, unit) for v in vals]

    df = pd.DataFrame(
        {str(y): r for y, r in zip(YEARS,
                                    zip(row(spolka_vals),
                                        row(konkurent_vals),
                                        row(sektor_vals)))},
        index=[spolka_label, konkurent_label, sektor_label],
    )
    return df


def make_trend_chart(spolka_vals, konkurent_vals, sektor_vals,
                     spolka_label, konkurent_label, sektor_label,
                     title, y_axis_title='',
                     chart_type='Liniowy', connect_gaps=True) -> go.Figure:
    """Wykres porównujący trendy w latach 2020-2024.

    chart_type: 'Liniowy' lub 'Słupkowy'
    connect_gaps: czy łączyć linię liniową przez luki N/D (domyślnie True)
    """
    fig = go.Figure()
    x_years = [str(y) for y in YEARS]

    def add_trace(vals, name, color, dash=None):
        if vals is None:
            return
        # NaN-safe: konwersja na None, żeby plotly zostawił lukę lub łączył
        y = [v if pd.notna(v) else None for v in vals]

        if chart_type == 'Słupkowy':
            fig.add_trace(go.Bar(
                x=x_years,
                y=y,
                name=name,
                marker_color=color,
            ))
        else:
            fig.add_trace(go.Scatter(
                x=x_years,
                y=y,
                mode='lines+markers',
                name=name,
                line=dict(color=color, width=3, dash=dash),
                marker=dict(size=9),
                connectgaps=connect_gaps,
            ))

    add_trace(spolka_vals, spolka_label, '#1f77b4')
    add_trace(konkurent_vals, konkurent_label, '#ff7f0e')
    add_trace(sektor_vals, sektor_label, '#2ca02c', dash='dash')

    layout_kwargs = dict(
        title=title,
        xaxis_title='Rok',
        yaxis_title=y_axis_title,
        hovermode='x unified',
        height=420,
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
        margin=dict(l=50, r=20, t=80, b=50),
    )
    if chart_type == 'Słupkowy':
        layout_kwargs['barmode'] = 'group'  # Słupki obok siebie, nie nachodzące
    fig.update_layout(**layout_kwargs)
    return fig


def show_indicator(key, spolka, konkurent, sektor,
                   spolka_label, konkurent_label, sektor_label,
                   unit_override=None):
    """Jednolity blok pod wykres: tytuł, tabela, wykres, opis/wzór."""
    meta = INDICATOR_META.get(key, {})
    name = meta.get('name', key)
    unit = unit_override if unit_override is not None else meta.get('unit', '')

    # Globalne ustawienia wykresu z sidebara
    chart_type = st.session_state.get('chart_type', 'Liniowy')
    connect_gaps = st.session_state.get('connect_gaps', True)

    st.subheader(name)

    # 1. Tabela porównawcza
    df = build_comparison_df(spolka, konkurent, sektor,
                             spolka_label, konkurent_label, sektor_label,
                             unit=unit)
    st.dataframe(df, use_container_width=True)

    # 2. Wykres (liniowy lub słupkowy - zależnie od wyboru w sidebarze)
    fig = make_trend_chart(spolka, konkurent, sektor,
                           spolka_label, konkurent_label, sektor_label,
                           title=f'{name} (2020–2024)',
                           y_axis_title=unit,
                           chart_type=chart_type,
                           connect_gaps=connect_gaps)
    st.plotly_chart(fig, use_container_width=True)

    # 3. Opis edukacyjny (wzór, wartości wzorcowe, interpretacja)
    description = meta.get('description', '')
    formula = meta.get('formula', '—')
    reference = meta.get('reference', '—')
    # Dla wyników bezwzględnych (wzór i wartości wzorcowe = "—") pokazujemy tylko opis
    if formula == '—' and reference == '—':
        st.info(description)
    else:
        st.info(
            f"**Wzór:** {formula}  \n"
            f"**Wartości wzorcowe:** {reference}  \n\n"
            f"{description}"
        )
    st.markdown("---")

    # Zwracamy dane do raportu
    return {
        'key': key, 'name': name, 'unit': unit,
        'spolka': spolka, 'konkurent': konkurent, 'sektor': sektor,
        'formula': formula, 'reference': reference, 'description': description,
        'fig': fig,
    }


# ============================================================================
# SIDEBAR - WCZYTYWANIE PLIKÓW
# ============================================================================

st.sidebar.title("📁 Dane wejściowe")
st.sidebar.markdown(
    "Wgraj pliki Excel pobrane z bazy **EMIS / ISI Markets**. "
    "Aplikacja wymaga minimum **3 plików**: spółki, konkurenta i sektora."
)

with st.sidebar.expander("1️⃣ Pliki spółki (wymagane)", expanded=True):
    file_spolka = st.file_uploader(
        "Company_financials spółki (surowe finanse)",
        type=['xlsx'], key='spolka',
        help="Plik EMIS z RZiS, Bilansem i RPP dla analizowanej spółki."
    )
    file_spolka_ratios = st.file_uploader(
        "Company_financials_ratios spółki",
        type=['xlsx'], key='spolka_ratios',
        help="Plik EMIS ze wskaźnikami spółki - potrzebny do wskaźników rynkowych."
    )

with st.sidebar.expander("2️⃣ Pliki konkurenta (wymagane)", expanded=True):
    file_konkurent = st.file_uploader(
        "Company_financials konkurenta",
        type=['xlsx'], key='konkurent',
    )
    file_konkurent_ratios = st.file_uploader(
        "Company_financials_ratios konkurenta",
        type=['xlsx'], key='konkurent_ratios',
    )

with st.sidebar.expander("3️⃣ Dane sektora (wymagane)", expanded=True):
    file_sector = st.file_uploader(
        "EXPORT-8 – sektor (wszystkie spółki)",
        type=['xlsx'], key='sector',
        help="Plik z ~1000 spółek sektora - do obliczenia median."
    )
    file_market = st.file_uploader(
        "EXPORT-9 – sektor notowany (opcjonalny)",
        type=['xlsx'], key='market',
        help="Plik ze spółkami notowanymi - potrzebny do median wskaźników rynkowych."
    )

st.sidebar.markdown("---")
st.sidebar.subheader("🎨 Ustawienia wykresów")
st.sidebar.radio(
    "Typ wykresu",
    options=['Liniowy', 'Słupkowy'],
    key='chart_type',
    horizontal=True,
    help="Liniowy pokazuje trendy w czasie, słupkowy ułatwia porównanie wartości rok do roku."
)
st.sidebar.checkbox(
    "Łącz linię przez luki (N/D)",
    value=True,
    key='connect_gaps',
    help="Gdy w którymś roku brakuje danych (np. C/Z w roku straty), linia przeskakuje ponad luką. Odznacz żeby widzieć jawnie przerwy."
)
st.sidebar.checkbox(
    "Pokazuj ujemne C/Z i EV/EBIT",
    value=True,
    key='show_negative_multiples',
    help=(
        "Gdy włączone: ujemne wartości mnożników rynkowych (np. C/Z = −4,42x "
        "dla Harpera w 2022 przy stracie netto) są wyświetlane matematycznie, "
        "tak jak zapisuje je EMIS. Gdy wyłączone: takie wartości pokazywane są "
        "jako N/D (zgodnie z Tabelą 26 w raporcie Word i praktyką Grahama/CFA)."
    )
)


# ============================================================================
# ŁADOWANIE DANYCH (cache)
# ============================================================================

@st.cache_data(show_spinner=False)
def _cached_load_company(file_bytes):
    """Cache wczytywania plików finansowych - klucz to same bytes."""
    return fe.load_company_financials(BytesIO(file_bytes))


@st.cache_data(show_spinner=False)
def _cached_load_ratios(file_bytes):
    return fe.load_company_ratios(BytesIO(file_bytes))


@st.cache_data(show_spinner=False)
def _cached_load_sector(file_bytes):
    return fe.load_sector_medians(BytesIO(file_bytes))


@st.cache_data(show_spinner=False)
def _cached_load_sector_absolute(file_bytes):
    return fe.load_sector_absolute_medians(BytesIO(file_bytes))


@st.cache_data(show_spinner=False)
def _cached_load_market(file_bytes):
    return fe.load_sector_market_medians(BytesIO(file_bytes))


@st.cache_data(show_spinner=False)
def _cached_load_sector_models(file_bytes):
    return fe.calc_sector_bankruptcy_models(BytesIO(file_bytes))


def load_all_data():
    """
    Próbuje wczytać wszystkie potrzebne pliki. Zwraca (dane, komunikat_błędu).
    """
    required = {
        'Plik spółki': file_spolka,
        'Plik konkurenta': file_konkurent,
        'EXPORT-8 (sektor)': file_sector,
    }
    missing = [k for k, v in required.items() if v is None]
    if missing:
        return None, f"Brakuje plików: {', '.join(missing)}"

    try:
        spolka = _cached_load_company(file_spolka.getvalue())
        konkurent = _cached_load_company(file_konkurent.getvalue())
        sector = _cached_load_sector(file_sector.getvalue())
        sector_absolute = _cached_load_sector_absolute(file_sector.getvalue())

        # Pliki ratios i market są opcjonalne - dla wskaźników rynkowych
        spolka_ratios = (_cached_load_ratios(file_spolka_ratios.getvalue())
                         if file_spolka_ratios else {})
        konkurent_ratios = (_cached_load_ratios(file_konkurent_ratios.getvalue())
                            if file_konkurent_ratios else {})
        market = (_cached_load_market(file_market.getvalue())
                  if file_market else {})
        sector_models = _cached_load_sector_models(file_sector.getvalue())

        return {
            'spolka': spolka,
            'konkurent': konkurent,
            'sector': sector,
            'sector_absolute': sector_absolute,
            'spolka_ratios': spolka_ratios,
            'konkurent_ratios': konkurent_ratios,
            'market': market,
            'sector_models': sector_models,
        }, None
    except Exception as e:
        return None, f"Błąd wczytywania danych: {e}"


# ============================================================================
# GŁÓWNE ETYKIETY (nazwy spółek, sektora)
# ============================================================================

def get_labels(data):
    """Wyciąga nazwy spółek z plików, przycina do czytelnej długości."""
    spolka_name = data['spolka'].get('_company_name', 'Spółka')
    konkurent_name = data['konkurent'].get('_company_name', 'Konkurent')

    # Skracamy "(Polska)" jeśli jest - dla czytelności na wykresach
    for suffix in [' (Polska)']:
        spolka_name = spolka_name.replace(suffix, '')
        konkurent_name = konkurent_name.replace(suffix, '')

    return spolka_name, konkurent_name, 'Sektor (mediana)'


# ============================================================================
# GŁÓWNY WIDOK
# ============================================================================

st.title("📊 Analiza finansowa przedsiębiorstwa")
st.caption(
    "Projekt MKFP – automatyczne wyliczanie wskaźników i porównanie z "
    "konkurentem oraz medianą sektora w latach 2020–2024."
)

# Wczytujemy dane
data, err = load_all_data()

if err:
    st.warning(f"⚠️ {err}")
    st.info(
        "**Jak zacząć:**\n\n"
        "1. Wgraj w panelu bocznym plik spółki (`Company_financials_*.xlsx` z EMIS)\n"
        "2. Wgraj plik konkurenta w tym samym formacie\n"
        "3. Wgraj plik sektorowy `EXPORT-8.xlsx` (~1000 spółek)\n"
        "4. (Opcjonalnie) dla wskaźników rynkowych wgraj pliki `_ratios_*` i `EXPORT-9`\n\n"
        "Wszystkie pliki powinny być pobrane z bazy **EMIS / ISI Markets** w "
        "formacie rocznym za lata 2020–2024."
    )
    st.stop()


# Wszystko wczytane - budujemy analizy
spolka_label, konkurent_label, sektor_label = get_labels(data)

st.success(
    f"✅ Wczytano dane: **{spolka_label}** vs **{konkurent_label}** vs **{sektor_label}**"
)

# Obliczenia wskaźników dla wszystkich 3 podmiotów
liq_s = fe.calc_liquidity(data['spolka'])
liq_k = fe.calc_liquidity(data['konkurent'])
liq_sec = fe.map_sector_to_liquidity(data['sector'])

prof_s = fe.calc_profitability(data['spolka'])
prof_k = fe.calc_profitability(data['konkurent'])
prof_sec = fe.map_sector_to_profitability(data['sector'])

ac_s = fe.calc_asset_capital(data['spolka'])
ac_k = fe.calc_asset_capital(data['konkurent'])
ac_sec = fe.map_sector_to_asset_capital(data['sector'])

show_neg = st.session_state.get('show_negative_multiples', True)
mkt_s = fe.calc_market(data['spolka'], data['spolka_ratios'], negative_as_is=show_neg)
mkt_k = fe.calc_market(data['konkurent'], data['konkurent_ratios'], negative_as_is=show_neg)
mkt_sec = fe.map_sector_to_market(data['market']) if data['market'] else {
    'pe': None, 'ps': None, 'p_ebitda': None, 'ev_rev': None, 'ev_ebit': None,
}

models_s = fe.calc_bankruptcy_models(data['spolka'])
models_k = fe.calc_bankruptcy_models(data['konkurent'])
models_sec = data['sector_models']


# ============================================================================
# ZAKŁADKI
# ============================================================================

tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs([
    "1️⃣ Płynność finansowa",
    "2️⃣ Rentowność",
    "3️⃣ Sytuacja majątkowo-kapitałowa",
    "4️⃣ Pozycja rynkowa",
    "5️⃣ Analiza syntetyczna",
    "💰 Dla inwestora",
    "🔬 Analizy zaawansowane",
])

# Zbieramy blokowe wyniki do przekazania do generatora raportu
report_blocks = {
    'liquidity': [],
    'profitability': [],
    'asset_capital': [],
    'market': [],
    'models': [],
}


# -------------------------- TAB 1: PŁYNNOŚĆ ---------------------------------
with tab1:
    st.header("Analiza płynności finansowej")
    st.markdown(
        "Analiza płynności obejmuje trzy wskaźniki w ujęciu **statycznym** "
        "(bilansowe) oraz trzy wskaźniki w ujęciu **dynamicznym** "
        "(oparte o rachunek przepływów pieniężnych). Wskaźniki statyczne "
        "pokazują stan na dzień bilansowy, dynamiczne – zdolność generowania "
        "gotówki w trakcie okresu."
    )

    st.markdown("### 🔹 Płynność w ujęciu statycznym")
    for key in ['biezaca', 'szybka', 'gotowkowa']:
        block = show_indicator(key,
                               liq_s[key], liq_k[key], liq_sec.get(key),
                               spolka_label, konkurent_label, sektor_label)
        report_blocks['liquidity'].append(block)

    st.markdown("### 🔹 Płynność w ujęciu dynamicznym")
    for key in ['wydajnosc_cf', 'cf_zobow_krotk', 'cf_ebit']:
        block = show_indicator(key,
                               liq_s[key], liq_k[key], liq_sec.get(key),
                               spolka_label, konkurent_label, sektor_label)
        report_blocks['liquidity'].append(block)


# -------------------------- TAB 2: RENTOWNOŚĆ -------------------------------
with tab2:
    st.header("Analiza rentowności")
    st.markdown(
        "Pięć wskaźników rentowności na trzech poziomach RZiS "
        "(brutto sprzedaży, operacyjnym, netto) oraz dwa wskaźniki "
        "odnoszące wynik do pozycji bilansowych (ROA, ROE). Pozwala "
        "prześledzić, na którym etapie generowania wyniku spółka "
        "traci lub zyskuje na efektywności."
    )

    st.markdown("### 🔹 Wyniki bezwzględne (tys. PLN)")
    sec_abs = data.get('sector_absolute', {})
    for key in ['przychody', 'koszty_sprzedanych', 'zysk_operacyjny', 'zysk_netto']:
        block = show_indicator(key,
                               prof_s[key], prof_k[key], sec_abs.get(key),
                               spolka_label, konkurent_label, sektor_label,
                               unit_override='tys. PLN')
        report_blocks['profitability'].append(block)

    st.markdown("### 🔹 Wskaźniki względne (%)")
    for key in ['marza_brutto', 'ros_operacyjny', 'ros_netto', 'roa', 'roe']:
        block = show_indicator(key,
                               prof_s[key], prof_k[key], prof_sec.get(key),
                               spolka_label, konkurent_label, sektor_label)
        report_blocks['profitability'].append(block)


# -------------------- TAB 3: SYTUACJA MAJĄTKOWO-KAPITAŁOWA ------------------
with tab3:
    st.header("Analiza sytuacji majątkowo-kapitałowej")
    st.markdown(
        "Analiza skupia się na ocenie struktury finansowania majątku "
        "przedsiębiorstwa, tzn. zbadaniu relacji między kapitałem własnym "
        "a kapitałem obcym oraz sposobu pokrycia poszczególnych składników "
        "majątku odpowiednimi źródłami finansowania."
    )

    for key in ['ogolne_zadluzenie', 'de', 'pokrycie_rat_kw', 'zlota_regula', 'rotacja_aktywow']:
        block = show_indicator(key,
                               ac_s[key], ac_k[key], ac_sec.get(key),
                               spolka_label, konkurent_label, sektor_label)
        report_blocks['asset_capital'].append(block)


# -------------------------- TAB 4: POZYCJA RYNKOWA --------------------------
with tab4:
    st.header("Analiza pozycji rynkowej")
    st.markdown(
        "Wskaźniki wyceny giełdowej (**market multiples**) zestawiające "
        "wartość rynkową przedsiębiorstwa z jego wynikami finansowymi. "
        "Pozwalają ocenić, jak inwestorzy wyceniają spółkę w porównaniu "
        "do generowanych przychodów, zysku i wartości bilansowej."
    )

    if not data.get('spolka_ratios') or not data.get('konkurent_ratios'):
        st.warning(
            "⚠️ Aby policzyć wszystkie wskaźniki rynkowe, wgraj w panelu bocznym "
            "pliki `Company_financials_ratios_*.xlsx` dla spółki i konkurenta."
        )
    if not data.get('market'):
        st.info(
            "ℹ️ Bez pliku `EXPORT-9.xlsx` nie są dostępne mediany sektora dla "
            "wskaźników rynkowych (zostanie pokazane tylko Spółka vs Konkurent)."
        )

    for key in ['pe', 'ps', 'p_ebitda', 'ev_rev', 'ev_ebit']:
        block = show_indicator(key,
                               mkt_s[key], mkt_k[key], mkt_sec.get(key),
                               spolka_label, konkurent_label, sektor_label)
        report_blocks['market'].append(block)


# -------------------- TAB 5: ANALIZA SYNTETYCZNA ---------------------------
with tab5:
    st.header("Analiza syntetyczna – modele predykcji bankructwa")
    st.markdown(
        "Pięć polskich modeli dyskryminacyjnych do całościowej oceny kondycji "
        "finansowej. Modele łączą kilka wskaźników finansowych w jedną liniową "
        "funkcję klasyfikacyjną, pozwalającą przypisać podmiot do grupy "
        "bezpiecznej (+), szarej strefy (+/−) lub zagrożonej (−)."
    )

    for key in ['holda', 'wierzba', 'pogodzinska_sojak', 'prusak_p1', 'poznanski']:
        block = show_indicator(key,
                               models_s[key], models_k[key], models_sec.get(key),
                               spolka_label, konkurent_label, sektor_label,
                               unit_override='')
        report_blocks['models'].append(block)

    # Zestawienie zbiorcze klasyfikacji za 2024 (ostatni rok w indeksie 4)
    st.markdown("### 📋 Zestawienie zbiorcze – klasyfikacja w 2024 roku")
    st.markdown(
        "Legenda: **+** = brak zagrożeń (wartość ≥ próg bezpieczny); "
        "**+/−** = szara strefa (wartość niejednoznaczna); "
        "**−** = zagrożenie finansowe (wartość poniżej progu)."
    )

    summary_rows = []
    for key in ['holda', 'wierzba', 'pogodzinska_sojak', 'prusak_p1', 'poznanski']:
        name = INDICATOR_META[key]['name']
        s_val = models_s[key][-1]  # Ostatni rok = 2024
        k_val = models_k[key][-1]
        sec_val = models_sec[key][-1] if models_sec.get(key) is not None else np.nan

        summary_rows.append({
            'Model': name,
            f'{spolka_label}': f"{s_val:.3f} ({classify(key, s_val)})" if pd.notna(s_val) else "N/D",
            f'{konkurent_label}': f"{k_val:.3f} ({classify(key, k_val)})" if pd.notna(k_val) else "N/D",
            f'{sektor_label}': f"{sec_val:.3f} ({classify(key, sec_val)})" if pd.notna(sec_val) else "N/D",
        })

    # Podsumowanie ogólne: ile +, +/-, -
    def count_classifications(values):
        return {c: sum(1 for v in values if classify_key_value(*v) == c)
                for c in ['+', '+/-', '-']}

    def classify_key_value(key, value):
        return classify(key, value)

    s_values_2024 = [(k, models_s[k][-1]) for k in ['holda', 'wierzba', 'pogodzinska_sojak', 'prusak_p1', 'poznanski']]
    k_values_2024 = [(k, models_k[k][-1]) for k in ['holda', 'wierzba', 'pogodzinska_sojak', 'prusak_p1', 'poznanski']]
    sec_values_2024 = [(k, models_sec[k][-1] if models_sec.get(k) is not None else np.nan)
                       for k in ['holda', 'wierzba', 'pogodzinska_sojak', 'prusak_p1', 'poznanski']]

    s_counts = count_classifications(s_values_2024)
    k_counts = count_classifications(k_values_2024)
    sec_counts = count_classifications(sec_values_2024)

    summary_rows.append({
        'Model': '**SUMA +**',
        f'{spolka_label}': f"**{s_counts['+']}**",
        f'{konkurent_label}': f"**{k_counts['+']}**",
        f'{sektor_label}': f"**{sec_counts['+']}**",
    })
    summary_rows.append({
        'Model': '**SUMA +/−**',
        f'{spolka_label}': f"**{s_counts['+/-']}**",
        f'{konkurent_label}': f"**{k_counts['+/-']}**",
        f'{sektor_label}': f"**{sec_counts['+/-']}**",
    })
    summary_rows.append({
        'Model': '**SUMA −**',
        f'{spolka_label}': f"**{s_counts['-']}**",
        f'{konkurent_label}': f"**{k_counts['-']}**",
        f'{sektor_label}': f"**{sec_counts['-']}**",
    })

    summary_df = pd.DataFrame(summary_rows)
    st.table(summary_df.set_index('Model'))

    # Zapamiętujemy summary do raportu
    report_blocks['summary_2024'] = {
        'spolka_counts': s_counts,
        'konkurent_counts': k_counts,
        'sektor_counts': sec_counts,
        'rows': summary_rows,
    }


# -------------------------- TAB 6: DLA INWESTORA ----------------------------
with tab6:
    render_investor_tab(
        prof_s=prof_s, prof_k=prof_k,
        ac_s=ac_s, ac_k=ac_k,
        mkt_s=mkt_s, mkt_k=mkt_k,
        liq_s=liq_s, liq_k=liq_k,
        spolka_label=spolka_label,
        konkurent_label=konkurent_label,
    )


# -------------------------- TAB 7: ANALIZY ZAAWANSOWANE ---------------------
with tab7:
    render_advanced_tab(
        data_s=data['spolka'], data_k=data['konkurent'],
        liq_s=liq_s, liq_k=liq_k,
        prof_s=prof_s, prof_k=prof_k,
        ac_s=ac_s, ac_k=ac_k,
        spolka_label=spolka_label, konkurent_label=konkurent_label,
        years=YEARS,
    )


# ============================================================================
# PRZYCISK POBIERANIA RAPORTU
# ============================================================================

st.markdown("---")
st.header("📄 Generowanie raportu Word")
st.markdown(
    "Po kliknięciu przycisku poniżej aplikacja wygeneruje kompletny raport "
    "`.docx` zawierający tabele wyników, wykresy i opisy wszystkich wskaźników "
    "oraz zbiorcze zestawienie klasyfikacji modeli dyskryminacyjnych."
)

if st.button("📥 Pobierz raport (.docx)", type="primary"):
    with st.spinner("Generowanie raportu..."):
        try:
            report_bytes = generate_report(
                report_blocks=report_blocks,
                labels=(spolka_label, konkurent_label, sektor_label),
            )
            st.download_button(
                label="💾 Pobierz plik raportu",
                data=report_bytes,
                file_name=f"Analiza_finansowa_{spolka_label.replace(' ', '_')}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
            st.success("✅ Raport wygenerowany pomyślnie!")
        except Exception as e:
            st.error(f"❌ Błąd generowania raportu: {e}")
            import traceback
            st.code(traceback.format_exc())


# ============================================================================
# STOPKA
# ============================================================================

st.markdown("---")
st.caption(
    "Projekt MKFP – Analiza finansowa spółki. Wzory wskaźników i progi "
    "wzorcowe pochodzą z dokumentacji raportu (rozdziały 1–5). "
    "Mediany sektora liczone dynamicznie z bazy EMIS / ISI Markets."
)
