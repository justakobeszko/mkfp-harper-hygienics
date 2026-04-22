"""
advanced_analysis.py
=====================
Zaawansowane analizy dla zakładki 🔬 "Analizy zaawansowane":

1. DEKOMPOZYCJA DU PONTA — rozkład ROE na 3 komponenty:
     ROE = Marża netto × Rotacja aktywów × Mnożnik kapitału
   Pokazuje "skąd bierze się" różnica ROE między spółkami.

2. PREDYKCJA 2025 — prosta ekstrapolacja na rok do przodu (CAGR lub liniowa)
   z zastrzeżeniem "gdyby trend się utrzymał".

3. ANALIZA WRAŻLIWOŚCI MODELI — suwak zmiany EBIT / Przychodów i on-the-fly
   przeliczanie klasyfikacji w 5 modelach dyskryminacyjnych dla 2024 roku.
"""

from __future__ import annotations
import copy
import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

import financial_engine as fe


# ========================================================================
# 1. DEKOMPOZYCJA DU PONTA
# ========================================================================

def _calc_dupont(data: dict, prof: dict) -> dict:
    """Liczy dekompozycję Du Pont dla wszystkich 5 lat.
    ROE = Marża netto (%) × Rotacja aktywów (×) × Mnożnik kapitału (×)

    Identyczność:  Zysk netto / KW = (Zysk netto / Przychody) × (Przychody / Aktywa) × (Aktywa / KW)
    """
    przych = data['przychody_netto_sprzedaz']
    zysk_netto = data['zysk_netto']
    aktywa = data['aktywa_ogolem']
    kw = data['kapital_wlasny']

    with np.errstate(divide='ignore', invalid='ignore'):
        marza_netto_pct = np.where(przych > 0, zysk_netto / przych * 100, np.nan)
        rotacja_aktywow = np.where(aktywa > 0, przych / aktywa, np.nan)
        mnoznik_kap = np.where(kw > 0, aktywa / kw, np.nan)
        # Rekonstrukcja ROE (sprawdzamy tożsamość)
        roe_pct = np.where((przych > 0) & (aktywa > 0) & (kw > 0),
                           (marza_netto_pct / 100) * rotacja_aktywow * mnoznik_kap * 100,
                           np.nan)

    return {
        'marza_netto': marza_netto_pct,
        'rotacja_aktywow': rotacja_aktywow,
        'mnoznik_kap': mnoznik_kap,
        'roe': roe_pct,
    }


def render_dupont(data_s, data_k, prof_s, prof_k, spolka_label, konkurent_label, years):
    """Renderuje sekcję dekompozycji Du Pont."""
    st.markdown("## 🧩 Dekompozycja Du Ponta – rozkład ROE")
    st.markdown(
        "Model Du Ponta rozbija ROE na trzy źródła: rentowność sprzedaży, "
        "efektywność aktywów i dźwignię finansową. Dzięki temu widać **dlaczego** "
        "jedna spółka ma wyższe ROE niż druga – czy to efekt wyższych marż, "
        "lepszego wykorzystania majątku, czy po prostu większego zadłużenia."
    )
    st.info(
        "**Wzór:** ROE = Marża netto (%) × Rotacja aktywów (×) × Mnożnik kapitału (×)  \n"
        "gdzie: Mnożnik kapitału = Aktywa / Kapitał własny. "
        "Wysoki mnożnik = duża dźwignia finansowa (więcej długu) = wyższe ryzyko."
    )

    dp_s = _calc_dupont(data_s, prof_s)
    dp_k = _calc_dupont(data_k, prof_k)

    # Wybór roku
    year = st.select_slider(
        "**Wybierz rok do analizy:**",
        options=list(years),
        value=years[-1],
        key='dupont_year',
    )
    year_idx = list(years).index(year)

    # Tabela porównawcza
    st.markdown(f"### 📊 Rozkład ROE w roku {year}")
    df_dp = pd.DataFrame({
        spolka_label: [
            f"{dp_s['marza_netto'][year_idx]:.2f}%" if pd.notna(dp_s['marza_netto'][year_idx]) else "N/D",
            f"{dp_s['rotacja_aktywow'][year_idx]:.2f}x" if pd.notna(dp_s['rotacja_aktywow'][year_idx]) else "N/D",
            f"{dp_s['mnoznik_kap'][year_idx]:.2f}x" if pd.notna(dp_s['mnoznik_kap'][year_idx]) else "N/D",
            f"**{dp_s['roe'][year_idx]:.2f}%**" if pd.notna(dp_s['roe'][year_idx]) else "N/D",
        ],
        konkurent_label: [
            f"{dp_k['marza_netto'][year_idx]:.2f}%" if pd.notna(dp_k['marza_netto'][year_idx]) else "N/D",
            f"{dp_k['rotacja_aktywow'][year_idx]:.2f}x" if pd.notna(dp_k['rotacja_aktywow'][year_idx]) else "N/D",
            f"{dp_k['mnoznik_kap'][year_idx]:.2f}x" if pd.notna(dp_k['mnoznik_kap'][year_idx]) else "N/D",
            f"**{dp_k['roe'][year_idx]:.2f}%**" if pd.notna(dp_k['roe'][year_idx]) else "N/D",
        ],
    }, index=[
        '📈 Marża netto (zysk/przychody)',
        '⚙️ Rotacja aktywów (przychody/aktywa)',
        '🏦 Mnożnik kapitału (aktywa/KW, dźwignia)',
        '🎯 ROE – wynik końcowy',
    ])
    st.table(df_dp)

    # Wykres porównawczy komponentów - normalizowany do % maksimum
    st.markdown("### 📊 Porównanie komponentów Du Ponta")
    st.caption(
        "Słupki pokazują wartości bezwzględne każdego komponentu. "
        "Wysokie słupki dla spółki = dominujący czynnik kształtujący jej ROE."
    )

    fig_comps = go.Figure()
    categories = ['Marża netto (%)', 'Rotacja aktywów (×)', 'Mnożnik kapitału (×)']
    s_vals = [dp_s['marza_netto'][year_idx], dp_s['rotacja_aktywow'][year_idx], dp_s['mnoznik_kap'][year_idx]]
    k_vals = [dp_k['marza_netto'][year_idx], dp_k['rotacja_aktywow'][year_idx], dp_k['mnoznik_kap'][year_idx]]
    # Zamiana NaN na None
    s_vals = [v if pd.notna(v) else None for v in s_vals]
    k_vals = [v if pd.notna(v) else None for v in k_vals]

    fig_comps.add_trace(go.Bar(
        x=categories, y=s_vals, name=spolka_label, marker_color='#1f77b4',
        text=[f"{v:.2f}" if v is not None else "N/D" for v in s_vals], textposition='outside',
    ))
    fig_comps.add_trace(go.Bar(
        x=categories, y=k_vals, name=konkurent_label, marker_color='#ff7f0e',
        text=[f"{v:.2f}" if v is not None else "N/D" for v in k_vals], textposition='outside',
    ))
    fig_comps.update_layout(
        barmode='group', height=400,
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
        margin=dict(l=50, r=20, t=40, b=50),
    )
    st.plotly_chart(fig_comps, use_container_width=True)

    # Interpretacja automatyczna
    st.markdown("### 💡 Interpretacja")
    try:
        roe_s_val = dp_s['roe'][year_idx]
        roe_k_val = dp_k['roe'][year_idx]

        if pd.isna(roe_s_val) or pd.isna(roe_k_val):
            st.info("Interpretacja niedostępna – brak danych w tym roku.")
        else:
            msg = f"**Różnica ROE w {year}:** {roe_s_val:.2f}% (_{spolka_label}_) vs {roe_k_val:.2f}% (_{konkurent_label}_).\n\n"
            # Który komponent ma największą różnicę względną
            components = {
                'marża netto': (dp_s['marza_netto'][year_idx], dp_k['marza_netto'][year_idx]),
                'rotacja aktywów': (dp_s['rotacja_aktywow'][year_idx], dp_k['rotacja_aktywow'][year_idx]),
                'mnożnik kapitału (dźwignia)': (dp_s['mnoznik_kap'][year_idx], dp_k['mnoznik_kap'][year_idx]),
            }
            msg += "**Co napędza różnicę:**\n"
            for name, (v_s, v_k) in components.items():
                if pd.notna(v_s) and pd.notna(v_k):
                    ratio = v_s / v_k if v_k != 0 else np.nan
                    if pd.notna(ratio):
                        if ratio > 1.3:
                            msg += f"- **{name.capitalize()}**: {spolka_label} przewyższa konkurenta {ratio:.2f}-krotnie ({v_s:.2f} vs {v_k:.2f})\n"
                        elif ratio < 0.77:
                            msg += f"- **{name.capitalize()}**: {konkurent_label} przewyższa {1/ratio:.2f}-krotnie ({v_k:.2f} vs {v_s:.2f})\n"
                        else:
                            msg += f"- {name.capitalize()}: zbliżone ({v_s:.2f} vs {v_k:.2f})\n"

            # Ostrzeżenie o dźwigni
            mk_s = dp_s['mnoznik_kap'][year_idx]
            if pd.notna(mk_s) and mk_s > 3.5:
                msg += (f"\n⚠️ **Uwaga o dźwigni:** {spolka_label} ma mnożnik kapitału {mk_s:.2f}× "
                        f"– wysokie ROE może wynikać głównie z zadłużenia, nie z efektywności biznesu. "
                        f"To podnosi ryzyko finansowe przy wzroście stóp procentowych.")
            st.markdown(msg)
    except Exception as e:
        st.info(f"Interpretacja niedostępna: {e}")

    # Trend komponentów przez lata
    st.markdown("### 📈 Trend komponentów w czasie")
    col_a, col_b, col_c = st.columns(3)

    for col, key, label, unit in [
        (col_a, 'marza_netto', 'Marża netto', '%'),
        (col_b, 'rotacja_aktywow', 'Rotacja aktywów', 'x'),
        (col_c, 'mnoznik_kap', 'Mnożnik kapitału', 'x'),
    ]:
        with col:
            fig_t = go.Figure()
            fig_t.add_trace(go.Scatter(
                x=[str(y) for y in years],
                y=[v if pd.notna(v) else None for v in dp_s[key]],
                mode='lines+markers', name=spolka_label,
                line=dict(color='#1f77b4', width=2),
            ))
            fig_t.add_trace(go.Scatter(
                x=[str(y) for y in years],
                y=[v if pd.notna(v) else None for v in dp_k[key]],
                mode='lines+markers', name=konkurent_label,
                line=dict(color='#ff7f0e', width=2),
            ))
            fig_t.update_layout(
                title=label, height=280,
                yaxis_title=unit, xaxis_title='',
                showlegend=False,
                margin=dict(l=40, r=10, t=40, b=30),
            )
            st.plotly_chart(fig_t, use_container_width=True)

    st.markdown("---")


# ========================================================================
# 2. PREDYKCJA 2025
# ========================================================================

# Katalog wskaźników dostępnych do predykcji: klucz_w_data → (label, słownik_źródłowy, unit)
# Słownik_źródłowy: 'liq', 'prof', 'ac' - wybieramy w czasie działania
_PREDICTION_INDICATORS = [
    ('biezaca', 'Płynność bieżąca', 'liq', 'x'),
    ('szybka', 'Płynność szybka', 'liq', 'x'),
    ('wydajnosc_cf', 'Wydajność gotówkowa sprzedaży', 'liq', '%'),
    ('ros_operacyjny', 'Rentowność operacyjna (EBIT/Sprzedaż)', 'prof', '%'),
    ('ros_netto', 'Rentowność netto sprzedaży (ROS)', 'prof', '%'),
    ('roa', 'ROA (rentowność aktywów)', 'prof', '%'),
    ('roe', 'ROE (rentowność kapitału)', 'prof', '%'),
    ('ogolne_zadluzenie', 'Wskaźnik ogólnego zadłużenia', 'ac', '%'),
    ('de', 'D/E (dźwignia finansowa)', 'ac', 'x'),
    ('rotacja_aktywow', 'Rotacja aktywów', 'ac', 'x'),
    ('przychody', 'Przychody (tys. PLN)', 'prof', 'tys. PLN'),
    ('zysk_netto', 'Zysk netto (tys. PLN)', 'prof', 'tys. PLN'),
]


def _linear_forecast(vals_5y: np.ndarray) -> float:
    """Prosta regresja liniowa y = ax + b na danych z ostatnich 3-5 lat.
    Zwraca prognozę na rok t+1."""
    # Bierzemy tylko nie-NaN
    valid = ~pd.isna(vals_5y)
    if valid.sum() < 2:
        return np.nan
    x = np.arange(len(vals_5y))[valid]
    y = np.array(vals_5y)[valid]
    # Regresja liniowa
    slope, intercept = np.polyfit(x, y, 1)
    return slope * len(vals_5y) + intercept  # Predykcja na x=5 (2025)


def _cagr_forecast(vals_5y: np.ndarray) -> float:
    """CAGR z 2020→2024 ekstrapolowany o jeden rok."""
    first = vals_5y[0]
    last = vals_5y[-1]
    if pd.isna(first) or pd.isna(last) or first == 0 or (first < 0) != (last < 0):
        return np.nan
    # CAGR: (last/first)^(1/n) - 1  [n=4 bo 2020→2024]
    try:
        cagr = pow(abs(last) / abs(first), 1 / 4) - 1
        if first < 0:
            cagr = -cagr  # Zachowaj znak trendu
        # Przewidywanie 2025 = 2024 * (1 + cagr)
        return last * (1 + cagr)
    except (ValueError, ZeroDivisionError):
        return np.nan


def render_prediction(liq_s, liq_k, prof_s, prof_k, ac_s, ac_k,
                       spolka_label, konkurent_label, years):
    """Renderuje sekcję predykcji 2025."""
    st.markdown("## 🔮 Predykcja 2025 – ekstrapolacja trendu")
    st.markdown(
        "Sekcja pokazuje, jak mógłby ukształtować się wybrany wskaźnik w 2025 roku "
        "**gdyby utrzymał się trend z ostatnich lat**. To tylko prosta matematyczna "
        "projekcja – nie uwzględnia zmian rynku, konkurencji, makroekonomii czy "
        "strategii spółki."
    )

    col1, col2 = st.columns([2, 1])
    with col1:
        indicator_choice = st.selectbox(
            "**Wybierz wskaźnik do prognozy:**",
            options=[f"{lab}" for _, lab, _, _ in _PREDICTION_INDICATORS],
            key='pred_indicator',
        )
    with col2:
        method = st.radio(
            "**Metoda:**",
            options=['Liniowa (trend 5Y)', 'CAGR (2020→2024)'],
            key='pred_method',
        )

    # Znajdź wybrany parametr
    chosen = next(p for p in _PREDICTION_INDICATORS if p[1] == indicator_choice)
    key, label, source, unit = chosen

    # Pobierz dane ze spółki i konkurenta
    source_maps = {'liq': (liq_s, liq_k), 'prof': (prof_s, prof_k), 'ac': (ac_s, ac_k)}
    s_map, k_map = source_maps[source]
    s_vals = s_map.get(key)
    k_vals = k_map.get(key)

    if s_vals is None or k_vals is None:
        st.warning("Ten wskaźnik nie jest dostępny w danych. Wybierz inny.")
        return

    forecast_fn = _linear_forecast if 'Liniowa' in method else _cagr_forecast
    s_pred = forecast_fn(np.array(s_vals, dtype=float))
    k_pred = forecast_fn(np.array(k_vals, dtype=float))

    # Karty z wynikiem
    col_a, col_b = st.columns(2)
    with col_a:
        delta_s = s_pred - s_vals[-1] if pd.notna(s_pred) and pd.notna(s_vals[-1]) else None
        st.metric(
            label=f"🔵 {spolka_label} — prognoza 2025",
            value=_fmt(s_pred, unit),
            delta=f"{delta_s:+.2f} vs 2024" if delta_s is not None else None,
        )
    with col_b:
        delta_k = k_pred - k_vals[-1] if pd.notna(k_pred) and pd.notna(k_vals[-1]) else None
        st.metric(
            label=f"🟠 {konkurent_label} — prognoza 2025",
            value=_fmt(k_pred, unit),
            delta=f"{delta_k:+.2f} vs 2024" if delta_k is not None else None,
        )

    # Wykres z prognozą
    x_hist = [str(y) for y in years]
    x_full = x_hist + ['2025*']

    y_s = [v if pd.notna(v) else None for v in s_vals]
    y_k = [v if pd.notna(v) else None for v in k_vals]

    fig = go.Figure()

    # Historyczne linie
    fig.add_trace(go.Scatter(
        x=x_hist, y=y_s, mode='lines+markers',
        name=f"{spolka_label} (historia)",
        line=dict(color='#1f77b4', width=3),
        marker=dict(size=9),
    ))
    fig.add_trace(go.Scatter(
        x=x_hist, y=y_k, mode='lines+markers',
        name=f"{konkurent_label} (historia)",
        line=dict(color='#ff7f0e', width=3),
        marker=dict(size=9),
    ))

    # Prognoza - linia przerywana z 2024 do 2025
    if pd.notna(s_pred) and pd.notna(s_vals[-1]):
        fig.add_trace(go.Scatter(
            x=['2024', '2025*'], y=[s_vals[-1], s_pred],
            mode='lines+markers',
            name=f"{spolka_label} (prognoza)",
            line=dict(color='#1f77b4', width=3, dash='dot'),
            marker=dict(size=12, symbol='diamond'),
        ))
    if pd.notna(k_pred) and pd.notna(k_vals[-1]):
        fig.add_trace(go.Scatter(
            x=['2024', '2025*'], y=[k_vals[-1], k_pred],
            mode='lines+markers',
            name=f"{konkurent_label} (prognoza)",
            line=dict(color='#ff7f0e', width=3, dash='dot'),
            marker=dict(size=12, symbol='diamond'),
        ))

    fig.update_layout(
        title=f"{label} – historia 2020-2024 + prognoza 2025",
        xaxis_title='Rok', yaxis_title=unit,
        hovermode='x unified', height=440,
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
        margin=dict(l=50, r=20, t=80, b=50),
    )
    st.plotly_chart(fig, use_container_width=True)

    st.caption(
        "*2025 to wartość **prognozowana** – nie są to dane rzeczywiste. "
        "Oznaczenie romb + linia przerywana."
    )

    # Objaśnienie metody
    with st.expander("ℹ️ Jak liczona jest prognoza"):
        if 'Liniowa' in method:
            st.markdown("""
**Regresja liniowa** (metoda najmniejszych kwadratów):
- Dopasowuje prostą `y = a·x + b` do wartości z lat 2020-2024
- Ekstrapoluje ją na 2025 (x=5)
- ✅ Dobra, gdy wskaźnik rośnie/spada stabilnie
- ⚠️ Myli się przy silnych skokach (np. rok 2022 dla Harpera)
            """)
        else:
            st.markdown("""
**CAGR (Compound Annual Growth Rate):**
- Liczy średnioroczną stopę wzrostu między 2020 a 2024: `(last/first)^(1/4) − 1`
- Przewidywanie 2025 = 2024 × (1 + CAGR)
- ✅ Dobra dla danych wzrostowych (przychody, zysk)
- ⚠️ Wymaga wartości tego samego znaku w punkcie startowym i końcowym
            """)

    st.markdown("---")


def _fmt(v, unit):
    if pd.isna(v):
        return "N/D"
    if unit == '%':
        return f"{v:.2f}%"
    if unit == 'x':
        return f"{v:.2f}x"
    if unit == 'tys. PLN':
        return f"{v:,.0f}".replace(',', ' ') + ' tys.'
    return f"{v:.2f}"


# ========================================================================
# 3. ANALIZA WRAŻLIWOŚCI MODELI DYSKRYMINACYJNYCH
# ========================================================================

def _scale_company_data(data: dict, ebit_pct: float, rev_pct: float) -> dict:
    """Zwraca KOPIĘ danych spółki z skalowanymi EBIT i Przychodami dla roku 2024.

    ebit_pct, rev_pct: zmiana w procentach (np. 20.0 = +20%, -10.0 = -10%).
    Modyfikujemy TYLKO ostatni rok (index 4 = 2024), bo modele liczone są
    w calc_bankruptcy_models dla każdego roku osobno.

    Uwaga: skalowanie EBIT automatycznie zmienia zysk brutto, zysk netto i EBITDA,
    aby zachować spójność RZiS.
    """
    new_data = {}
    for k, v in data.items():
        if isinstance(v, np.ndarray):
            new_data[k] = v.copy()
        elif isinstance(v, list):
            new_data[k] = list(v)
        else:
            new_data[k] = v

    rev_mult = 1 + rev_pct / 100
    ebit_mult = 1 + ebit_pct / 100

    # Zmiana Przychodów w 2024 (index 4)
    if rev_pct != 0:
        rev_orig = new_data['przychody_netto_sprzedaz'][4]
        delta_rev = rev_orig * rev_pct / 100
        new_data['przychody_netto_sprzedaz'][4] *= rev_mult
        new_data['przychody_ogolem'][4] *= rev_mult
        new_data['zysk_brutto_sprzedaz'][4] += delta_rev  # Zakładamy 100% marginal flow-through
        new_data['zysk_operacyjny'][4] += delta_rev
        new_data['ebitda'][4] += delta_rev
        new_data['zysk_brutto'][4] += delta_rev
        new_data['zysk_netto'][4] += delta_rev * 0.81  # Po podatku (19%)

    # Zmiana EBIT w 2024 (osobno, po zmianie przychodów)
    if ebit_pct != 0:
        ebit_orig = new_data['zysk_operacyjny'][4]
        delta_ebit = ebit_orig * ebit_pct / 100
        new_data['zysk_operacyjny'][4] *= ebit_mult
        new_data['ebitda'][4] += delta_ebit
        new_data['zysk_brutto'][4] += delta_ebit
        new_data['zysk_netto'][4] += delta_ebit * 0.81  # Po podatku

    return new_data


def render_sensitivity(data_s, spolka_label, years):
    """Renderuje sekcję analizy wrażliwości modeli dyskryminacyjnych."""
    st.markdown("## 🎛️ Analiza wrażliwości modeli dyskryminacyjnych")
    st.markdown(
        "Sekcja pokazuje, **jak zmiana EBIT lub przychodów wpłynęłaby na klasyfikację** "
        f"spółki {spolka_label} w 5 polskich modelach prognozowania upadłości dla 2024 roku. "
        "Użyj suwaków, aby zobaczyć, ile \"oddechu\" ma spółka przed wpadnięciem "
        "w strefę zagrożenia – albo odwrotnie: ile potrzeba poprawy, żeby przejść "
        "do strefy bezpiecznej."
    )

    st.warning(
        "⚠️ **Założenie upraszczające:** scenariusze zakładają 100% przejścia zmiany "
        "przychodów do EBIT (stałe koszty) oraz efektywną stopę podatku 19%. "
        "Bilans (aktywa, zobowiązania) pozostaje bez zmian – modele liczą wskaźniki "
        "na dzień bilansowy. To ogranicza dokładność ale pozwala szybko oszacować kierunek."
    )

    # Dwa suwaki
    col1, col2 = st.columns(2)
    with col1:
        ebit_pct = st.slider(
            "**Zmiana EBIT w 2024 (%)**",
            min_value=-100, max_value=200, value=0, step=5,
            key='sens_ebit',
            help="np. +50% = EBIT rośnie o połowę względem wartości faktycznej",
        )
    with col2:
        rev_pct = st.slider(
            "**Zmiana Przychodów w 2024 (%)**",
            min_value=-50, max_value=100, value=0, step=5,
            key='sens_rev',
            help="np. -20% = sprzedaż spada o 20% (np. utrata kluczowego klienta)",
        )

    # Scenariusz bazowy (bez zmian) - dla porównania
    models_base = fe.calc_bankruptcy_models(data_s)

    # Scenariusz zmieniony
    data_scaled = _scale_company_data(data_s, ebit_pct, rev_pct)
    models_scaled = fe.calc_bankruptcy_models(data_scaled)

    # Tabela wyników
    st.markdown("### 📋 Wyniki w modelach dla 2024 roku")
    model_keys = ['holda', 'wierzba', 'pogodzinska_sojak', 'prusak_p1', 'poznanski']
    model_names = {
        'holda': 'A. Hołda (Z_H)',
        'wierzba': 'D. Wierzba (Z_W)',
        'pogodzinska_sojak': 'Pogodzińska–Sojak (Z₁)',
        'prusak_p1': 'B. Prusak P1 (P₁)',
        'poznanski': 'Model poznański (Z_P)',
    }

    rows = []
    for key in model_keys:
        base_val = models_base[key][-1]  # 2024
        new_val = models_scaled[key][-1]
        delta = new_val - base_val
        base_cls = fe.classify(key, base_val) if pd.notna(base_val) else 'N/D'
        new_cls = fe.classify(key, new_val) if pd.notna(new_val) else 'N/D'

        # Emoji opisujące klasyfikację
        def cls_emoji(c):
            return {'+': '✅ +', '+/-': '🟡 +/–', '-': '❌ –', 'N/D': 'N/D'}.get(c, c)

        # Strzałka zmiany
        if pd.notna(delta):
            if abs(delta) < 0.001:
                arrow = '→'
            elif delta > 0:
                arrow = f'⬆ +{delta:.3f}'
            else:
                arrow = f'⬇ {delta:.3f}'
        else:
            arrow = 'N/D'

        # Czy klasa się zmieniła?
        class_change = ''
        if base_cls != new_cls and base_cls != 'N/D' and new_cls != 'N/D':
            class_change = f' 🔄 **Zmiana: {cls_emoji(base_cls)} → {cls_emoji(new_cls)}**'

        rows.append({
            'Model': model_names[key],
            'Wartość bazowa': f"{base_val:.3f} ({cls_emoji(base_cls)})" if pd.notna(base_val) else "N/D",
            'Wartość nowa': f"**{new_val:.3f}** ({cls_emoji(new_cls)}){class_change}" if pd.notna(new_val) else "N/D",
            'Zmiana': arrow,
        })

    df_sens = pd.DataFrame(rows)
    st.table(df_sens.set_index('Model'))

    # Wykres porównawczy
    st.markdown("### 📊 Wizualizacja zmian")
    base_vals = [models_base[k][-1] for k in model_keys]
    new_vals = [models_scaled[k][-1] for k in model_keys]

    fig_s = go.Figure()
    fig_s.add_trace(go.Bar(
        x=[model_names[k] for k in model_keys],
        y=[v if pd.notna(v) else 0 for v in base_vals],
        name='Wartość bazowa (2024)',
        marker_color='#888',
        text=[f"{v:.2f}" if pd.notna(v) else "N/D" for v in base_vals],
        textposition='outside',
    ))
    fig_s.add_trace(go.Bar(
        x=[model_names[k] for k in model_keys],
        y=[v if pd.notna(v) else 0 for v in new_vals],
        name=f'Scenariusz (EBIT {ebit_pct:+}%, Przychody {rev_pct:+}%)',
        marker_color='#1f77b4',
        text=[f"{v:.2f}" if pd.notna(v) else "N/D" for v in new_vals],
        textposition='outside',
    ))
    fig_s.update_layout(
        barmode='group', height=420,
        xaxis_tickangle=-15,
        yaxis_title='Wartość funkcji dyskryminacyjnej Z',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
        margin=dict(l=50, r=20, t=40, b=100),
    )
    # Linia progu 0
    fig_s.add_hline(y=0, line_dash='dash', line_color='red', opacity=0.5,
                    annotation_text='Próg zagrożenia (0,0)', annotation_position='top left')
    st.plotly_chart(fig_s, use_container_width=True)

    # Podsumowanie scenariusza
    st.markdown("### 💡 Podsumowanie scenariusza")
    changes_for_better = sum(
        1 for key in model_keys
        if pd.notna(models_base[key][-1]) and pd.notna(models_scaled[key][-1])
        and models_scaled[key][-1] > models_base[key][-1]
    )
    changes_for_worse = sum(
        1 for key in model_keys
        if pd.notna(models_base[key][-1]) and pd.notna(models_scaled[key][-1])
        and models_scaled[key][-1] < models_base[key][-1]
    )

    cls_changes = []
    for key in model_keys:
        base_cls = fe.classify(key, models_base[key][-1]) if pd.notna(models_base[key][-1]) else None
        new_cls = fe.classify(key, models_scaled[key][-1]) if pd.notna(models_scaled[key][-1]) else None
        if base_cls != new_cls and base_cls is not None and new_cls is not None:
            cls_changes.append((model_names[key], base_cls, new_cls))

    if ebit_pct == 0 and rev_pct == 0:
        st.info("Scenariusz bazowy – ustaw suwaki powyżej 0, aby zobaczyć wpływ zmian.")
    else:
        msg = f"**Scenariusz:** EBIT {ebit_pct:+}% · Przychody {rev_pct:+}%.\n\n"
        msg += f"- ⬆ Poprawa wartości Z w **{changes_for_better}** z {len(model_keys)} modeli\n"
        msg += f"- ⬇ Pogorszenie w **{changes_for_worse}** z {len(model_keys)} modeli\n\n"
        if cls_changes:
            msg += f"**Zmiana klasyfikacji w {len(cls_changes)} modelach:**\n"
            for name, from_c, to_c in cls_changes:
                def label(c):
                    return {'+': 'bezpieczna', '+/-': 'szara strefa', '-': 'zagrożona'}.get(c, c)
                msg += f"- **{name}**: {label(from_c)} → {label(to_c)}\n"
        else:
            msg += "✓ Klasyfikacje nie zmieniają się – spółka jest stabilna w tym zakresie zmian."
        st.markdown(msg)

    # Preset scenariusze
    st.markdown("### 🎯 Gotowe scenariusze do wypróbowania")
    st.markdown("""
- **Lekki wzrost**: EBIT +20%, Przychody +10% – naturalny rozwój biznesu
- **Kryzys**: EBIT −50%, Przychody −20% – recesja, utrata klientów
- **Silny wzrost**: EBIT +100%, Przychody +30% – np. po udanej inwestycji
- **Tylko koszty**: EBIT +30%, Przychody 0% – poprawa efektywności (cięcie kosztów)
    """)

    st.markdown("---")


# ========================================================================
# GŁÓWNA FUNKCJA ZAKŁADKI
# ========================================================================

def render_advanced_tab(data_s, data_k, liq_s, liq_k, prof_s, prof_k, ac_s, ac_k,
                        spolka_label, konkurent_label, years):
    """Zakładka 🔬 'Analizy zaawansowane' z 3 sekcjami."""
    st.header("🔬 Analizy zaawansowane")
    st.markdown(
        "Trzy dodatkowe narzędzia analityczne: dekompozycja ROE (Du Pont), "
        "prognoza trendu na 2025 rok oraz analiza wrażliwości modeli dyskryminacyjnych "
        "na zmiany EBIT i przychodów."
    )

    # Wybór sekcji radio, żeby nie przewijać długiej strony
    section = st.radio(
        "**Wybierz analizę:**",
        options=[
            "🧩 Dekompozycja Du Ponta (ROE)",
            "🔮 Predykcja 2025 (trend)",
            "🎛️ Analiza wrażliwości modeli",
        ],
        horizontal=True,
        key='advanced_section',
    )

    st.markdown("---")

    if 'Du Ponta' in section:
        render_dupont(data_s, data_k, prof_s, prof_k, spolka_label, konkurent_label, years)
    elif 'Predykcja' in section:
        render_prediction(liq_s, liq_k, prof_s, prof_k, ac_s, ac_k,
                          spolka_label, konkurent_label, years)
    elif 'wrażliwości' in section:
        render_sensitivity(data_s, spolka_label, years)
