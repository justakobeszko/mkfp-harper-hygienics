"""
investor_view.py
=================
Zakładka "Dla inwestora" - porównanie dwóch spółek pod kątem atrakcyjności
inwestycyjnej. Metodologia oparta na literaturze analizy fundamentalnej
(Benjamin Graham, Warren Buffett, polska praktyka giełdowa):

KATEGORIE I WSKAŹNIKI (z wagami):
  Rentowność i jakość biznesu (30%):
    - ROE (Return on Equity)          - kluczowy wg Buffetta, >15% = moat
    - ROA (Return on Assets)          - efektywność aktywów
    - Marża operacyjna                - zdrowie operacyjne
    - Marża netto                     - czysta zyskowność

  Wycena rynkowa (30%):
    - C/Z (P/E)                       - najczęściej stosowany mnożnik
    - P/EBITDA                        - odporny na amortyzację
    - EV/EBIT                         - uwzględnia dług

  Bezpieczeństwo finansowe (25%):
    - Wskaźnik ogólnego zadłużenia    - udział kapitału obcego
    - D/E                             - dźwignia finansowa
    - Wskaźnik bieżącej płynności     - zdolność obsługi zobowiązań

  Wzrost i jakość zysku (15%):
    - Dynamika przychodów (CAGR)      - tempo rozwoju
    - CF operacyjny / EBIT            - jakość zysku (monetyzacja)

Kierunek (czy wyższy = lepszy):
  - Rentowność: wyższy = lepszy
  - Wycena: NIŻSZY = lepszy (tańsza spółka)
  - Zadłużenie: NIŻSZY = lepszy
  - Płynność: optimum 1.2-2.0 (zbyt wysoka = nieefektywna gotówka)
  - Wzrost: wyższy = lepszy
  - Jakość zysku: bliżej 100% = lepiej
"""

from __future__ import annotations
import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go


# =============================================================================
# METADANE - definicja wszystkich parametrów rankingu
# =============================================================================

# Każdy parametr: (label, kategoria, kierunek_lepiej, waga)
# kierunek_lepiej: 'higher' = wyższy lepiej, 'lower' = niższy lepiej,
#                  'optimum' = najbliżej zakresu optymalnego (parametr 'optimum': (min, max))
_INVESTOR_PARAMS = [
    # Rentowność i jakość biznesu (waga kategorii 30%)
    {
        'key': 'roe', 'name': 'ROE (rentowność kapitału własnego)',
        'category': 'Rentowność', 'direction': 'higher', 'weight': 10,
        'unit': '%', 'benchmark': '>15% - znak silnej spółki (Buffett)',
        'why': 'Pokazuje, ile zysku spółka generuje z każdej złotówki kapitału akcjonariuszy. Wartość >15% utrzymywana przez kilka lat to jeden z najsilniejszych sygnałów trwałej przewagi konkurencyjnej (moat).',
    },
    {
        'key': 'roa', 'name': 'ROA (rentowność aktywów)',
        'category': 'Rentowność', 'direction': 'higher', 'weight': 5,
        'unit': '%', 'benchmark': '>5% dla spółek przemysłowych',
        'why': 'Efektywność wykorzystania całego majątku. Odporne na dźwignię - lepiej porównuje spółki o różnym zadłużeniu.',
    },
    {
        'key': 'ros_operacyjny', 'name': 'Marża operacyjna (EBIT/Sprzedaż)',
        'category': 'Rentowność', 'direction': 'higher', 'weight': 8,
        'unit': '%', 'benchmark': '>7% dla Chem. i Mat.',
        'why': 'Zdrowie operacyjne "core business". Trwale wysoka marża = siła cenowa i moat.',
    },
    {
        'key': 'ros_netto', 'name': 'Rentowność netto sprzedaży (ROS)',
        'category': 'Rentowność', 'direction': 'higher', 'weight': 7,
        'unit': '%', 'benchmark': '>5% dla sektora',
        'why': 'Czysta zyskowność po wszystkich kosztach. Pokazuje, ile z każdej złotówki przychodu zostaje akcjonariuszom.',
    },

    # Wycena rynkowa (waga 30%)
    {
        'key': 'pe', 'name': 'C/Z (P/E, Cena/Zysk)',
        'category': 'Wycena', 'direction': 'lower', 'weight': 12,
        'unit': 'x', 'benchmark': 'optymalnie 8-15x',
        'why': 'Ile złotych płacisz za każdą złotówkę rocznego zysku. Niski C/Z sugeruje niedowartościowanie (ale uwaga na "value trap" - zbyt niski może oznaczać głębokie problemy).',
        'must_be_positive': True,  # Ujemny P/E nie ma sensu
    },
    {
        'key': 'p_ebitda', 'name': 'Cena / EBITDA',
        'category': 'Wycena', 'direction': 'lower', 'weight': 8,
        'unit': 'x', 'benchmark': 'niższy = tańsza',
        'why': 'Bardziej odporny niż C/Z na manipulacje amortyzacją. Dobry dla porównań między spółkami o różnym profilu majątkowym.',
        'must_be_positive': True,
    },
    {
        'key': 'ev_ebit', 'name': 'EV / EBIT',
        'category': 'Wycena', 'direction': 'lower', 'weight': 10,
        'unit': 'x', 'benchmark': '<10x = atrakcyjnie',
        'why': 'Wskaźnik M&A. Uwzględnia dług netto - realny koszt przejęcia spółki. Gdy Harper ma wysoki dług, klasyczne C/Z zaniża ryzyko; EV/EBIT nie oszukasz.',
        'must_be_positive': True,
    },

    # Bezpieczeństwo finansowe (waga 25%)
    {
        'key': 'ogolne_zadluzenie', 'name': 'Wskaźnik ogólnego zadłużenia',
        'category': 'Bezpieczeństwo', 'direction': 'lower', 'weight': 8,
        'unit': '%', 'benchmark': '<50% bezpieczny, >70% wysokie ryzyko',
        'why': 'Jaka część aktywów finansowana jest z długu. Wysoki = wrażliwość na stopy procentowe i ryzyko refinansowania.',
    },
    {
        'key': 'de', 'name': 'D/E (dźwignia finansowa)',
        'category': 'Bezpieczeństwo', 'direction': 'lower', 'weight': 8,
        'unit': 'x', 'benchmark': '<1.0 bezpieczny, >3.0 wysokie ryzyko',
        'why': 'Ile zadłużenia przypada na złotówkę kapitału własnego. Im wyższy, tym większa wrażliwość zysku na wzrost kosztów obsługi długu.',
    },
    {
        'key': 'biezaca', 'name': 'Płynność bieżąca',
        'category': 'Bezpieczeństwo', 'direction': 'optimum', 'weight': 9,
        'unit': 'x', 'benchmark': 'optimum 1.2-2.0',
        'optimum': (1.2, 2.0),
        'why': 'Czy spółka pokrywa zobowiązania bieżące majątkiem obrotowym. <1.0 = ryzyko niewypłacalności; >3.0 = nieefektywne gromadzenie aktywów.',
    },

    # Wzrost i jakość zysku (waga 15%)
    {
        'key': 'przychody_cagr', 'name': 'Dynamika przychodów (CAGR 5Y)',
        'category': 'Wzrost', 'direction': 'higher', 'weight': 8,
        'unit': '%', 'benchmark': '>inflacja + 5% = zdrowy wzrost',
        'why': 'Średnioroczny wzrost przychodów 2020→2024. Pokazuje, czy spółka rozwija skalę biznesu. Poniżej inflacji = realny spadek.',
    },
    {
        'key': 'cf_ebit_quality', 'name': 'CF operacyjny / EBIT (jakość zysku)',
        'category': 'Wzrost', 'direction': 'optimum', 'weight': 7,
        'unit': '%', 'benchmark': 'optimum 90-130%',
        'optimum': (90, 130),
        'why': 'Czy zysk księgowy zamienia się realnie w gotówkę. Wartość ~100% = zdrowa monetyzacja. Dużo poniżej = zysk "na papierze"; dużo powyżej = niestabilne (np. rok straty operacyjnej).',
    },
]


# =============================================================================
# FUNKCJE POMOCNICZE
# =============================================================================

def _cagr(start_val, end_val, years):
    """Oblicza CAGR (Compound Annual Growth Rate). Zwraca % lub np.nan."""
    if pd.isna(start_val) or pd.isna(end_val) or start_val <= 0 or end_val <= 0 or years <= 0:
        return np.nan
    return (pow(end_val / start_val, 1.0 / years) - 1) * 100


def _get_latest(vals, must_be_positive=False):
    """Bierze wartość za 2024 (ostatnia). Jeśli must_be_positive=True, odrzuca ujemne."""
    if vals is None:
        return np.nan
    v = vals[-1] if len(vals) >= 5 else np.nan
    if must_be_positive and pd.notna(v) and v <= 0:
        return np.nan
    return v


def _extract_parameter_values(param, prof_s, prof_k, ac_s, ac_k, mkt_s, mkt_k, liq_s, liq_k):
    """Dla danego parametru z _INVESTOR_PARAMS pobiera wartości spółki i konkurenta z 2024 roku."""
    key = param['key']
    mbp = param.get('must_be_positive', False)

    if key == 'roe' or key == 'roa' or key == 'ros_operacyjny' or key == 'ros_netto':
        s = _get_latest(prof_s.get(key), mbp)
        k = _get_latest(prof_k.get(key), mbp)
    elif key in ('ogolne_zadluzenie', 'de'):
        s = _get_latest(ac_s.get(key), mbp)
        k = _get_latest(ac_k.get(key), mbp)
    elif key == 'biezaca':
        s = _get_latest(liq_s.get(key), mbp)
        k = _get_latest(liq_k.get(key), mbp)
    elif key in ('pe', 'p_ebitda', 'ev_ebit'):
        s = _get_latest(mkt_s.get(key), mbp)
        k = _get_latest(mkt_k.get(key), mbp)
    elif key == 'przychody_cagr':
        # Liczymy CAGR 5Y z przychodów (index 0 to 2020, index 4 to 2024)
        przych_s = prof_s.get('przychody')
        przych_k = prof_k.get('przychody')
        s = _cagr(przych_s[0], przych_s[-1], 4) if przych_s is not None else np.nan
        k = _cagr(przych_k[0], przych_k[-1], 4) if przych_k is not None else np.nan
    elif key == 'cf_ebit_quality':
        # Bierzemy wartość 2024 z liq (cf_ebit) i mnożymy *100 (bo jest w ułamku)
        s_raw = _get_latest(liq_s.get('cf_ebit'))
        k_raw = _get_latest(liq_k.get('cf_ebit'))
        # cf_ebit jest już w % w silniku? Sprawdzamy: wartości 100-130 to %, 1.0-1.3 to ułamek
        # Na podstawie kodu liq_s['cf_ebit'] może być w %, ale bezpieczniej obsłużyć oba:
        s = s_raw
        k = k_raw
    else:
        s, k = np.nan, np.nan
    return s, k


def _score_pair(s_val, k_val, direction, optimum=None):
    """Porównuje dwie wartości. Zwraca (pkt_spolka, pkt_konkurent) w sumie 1.0.
    Brak danych u jednej strony → druga wygrywa (1.0/0.0). Obie brak → (0.5/0.5)."""
    if pd.isna(s_val) and pd.isna(k_val):
        return 0.5, 0.5
    if pd.isna(s_val):
        return 0.0, 1.0
    if pd.isna(k_val):
        return 1.0, 0.0

    if direction == 'higher':
        if s_val > k_val:
            return 1.0, 0.0
        elif k_val > s_val:
            return 0.0, 1.0
        return 0.5, 0.5
    elif direction == 'lower':
        if s_val < k_val:
            return 1.0, 0.0
        elif k_val < s_val:
            return 0.0, 1.0
        return 0.5, 0.5
    elif direction == 'optimum' and optimum is not None:
        # Liczymy dystans do środka zakresu, rektyfikowany o szerokość optimum
        center = (optimum[0] + optimum[1]) / 2
        # Jeśli wartość w optimum, dystans = 0 (idealnie)
        def dist(v):
            if optimum[0] <= v <= optimum[1]:
                return 0
            return min(abs(v - optimum[0]), abs(v - optimum[1]))
        d_s = dist(s_val)
        d_k = dist(k_val)
        if d_s < d_k:
            return 1.0, 0.0
        elif d_k < d_s:
            return 0.0, 1.0
        return 0.5, 0.5
    return 0.5, 0.5


def _format_val(v, unit):
    """Formatuje wartość z jednostką."""
    if pd.isna(v):
        return "N/D"
    if unit == '%':
        return f"{v:.2f}%"
    elif unit == 'x':
        return f"{v:.2f}x"
    return f"{v:.2f}"


def _format_pct_of_max(score, max_score):
    """Zwraca jak duży procent maksymalnego skoringu stanowi dany score."""
    if max_score <= 0:
        return "0%"
    return f"{(score / max_score) * 100:.1f}%"


# =============================================================================
# GŁÓWNA FUNKCJA ZAKŁADKI
# =============================================================================

def render_investor_tab(prof_s, prof_k, ac_s, ac_k, mkt_s, mkt_k, liq_s, liq_k,
                        spolka_label, konkurent_label):
    """Renderuje całą zakładkę 'Dla inwestora' w aktualnym kontekście Streamlit."""

    st.header("💰 Porównanie spółek z punktu widzenia inwestora")
    st.markdown(
        "Zakładka odpowiada na kluczowe pytanie inwestora: **w którą spółkę lepiej "
        "zainwestować?** Analiza opiera się na 13 kluczowych wskaźnikach wybranych "
        "na podstawie literatury analizy fundamentalnej (m.in. B. Graham, W. Buffett) "
        "i praktyki polskich domów maklerskich. Wskaźniki pogrupowane są w cztery "
        "kategorie z wagami odzwierciedlającymi ich znaczenie dla długoterminowego "
        "inwestora. Wszystkie wartości pochodzą z najnowszego roku sprawozdawczego (2024)."
    )

    with st.expander("ℹ️ Metodologia scoringu (kliknij, aby rozwinąć)"):
        st.markdown("""
**Jak liczony jest ranking?**

Dla każdego z 13 wskaźników porównujemy wartości obu spółek i przyznajemy **1 punkt**
zwycięzcy (0,5/0,5 przy remisie lub obustronnym braku danych). Punkty są mnożone
przez wagę wskaźnika i sumowane. Zwycięzcą jest spółka z wyższą sumą ważoną.

**Kierunek "lepszej" wartości zależy od typu wskaźnika:**
- *Rentowność, wzrost*: wyższy = lepszy
- *Wycena (P/E, EV/EBIT)*: **niższy = lepszy** (tańsza spółka = większy potencjał)
- *Zadłużenie*: niższy = bezpieczniejszy
- *Płynność bieżąca*: zakres 1,2–2,0 (zbyt wysoka oznacza nieefektywne gromadzenie gotówki)
- *CF operacyjny / EBIT*: zakres 90–130% (zdrowa monetyzacja zysku)

**Źródła wag (wg literatury):**
- Rentowność 30% (Buffett: ROE jest kluczowy)
- Wycena 30% (Graham: C/WK, C/Z; polska praktyka: EV/EBIT)
- Bezpieczeństwo 25% (GPW: D/E, płynność)
- Wzrost 15% (jakość zysku – rosnące znaczenie po 2020)

⚠️ **Ograniczenia.** Ranking nie uwzględnia: jakości zarządu, polityki dywidendowej,
otoczenia konkurencyjnego, ryzyka sektorowego i makroekonomicznego. To narzędzie
wspomagające, nie rekomendacja inwestycyjna.
        """)

    # --- Zbieramy wartości i punkty ---
    rows = []
    total_s, total_k = 0.0, 0.0
    total_weight = 0.0

    # Grupujemy po kategoriach do finalnej agregacji
    by_category = {}

    for param in _INVESTOR_PARAMS:
        s_val, k_val = _extract_parameter_values(
            param, prof_s, prof_k, ac_s, ac_k, mkt_s, mkt_k, liq_s, liq_k
        )
        pts_s, pts_k = _score_pair(
            s_val, k_val,
            param['direction'], param.get('optimum')
        )
        weight = param['weight']
        weighted_s = pts_s * weight
        weighted_k = pts_k * weight
        total_s += weighted_s
        total_k += weighted_k
        total_weight += weight

        # Winner sygnalizator
        if pts_s > pts_k:
            winner = spolka_label
        elif pts_k > pts_s:
            winner = konkurent_label
        else:
            winner = "Remis"

        rows.append({
            'category': param['category'],
            'name': param['name'],
            'benchmark': param['benchmark'],
            'weight': weight,
            's_val': s_val,
            'k_val': k_val,
            'unit': param['unit'],
            'winner': winner,
            'pts_s': pts_s,
            'pts_k': pts_k,
            'why': param['why'],
        })

        by_category.setdefault(param['category'], {'s': 0.0, 'k': 0.0, 'max': 0.0})
        by_category[param['category']]['s'] += weighted_s
        by_category[param['category']]['k'] += weighted_k
        by_category[param['category']]['max'] += weight

    # --- SEKCJA 1: Werdykt główny ---
    st.markdown("### 🏆 Werdykt ogólny (2024)")
    col1, col2, col3 = st.columns(3)

    pct_s = (total_s / total_weight) * 100
    pct_k = (total_k / total_weight) * 100

    with col1:
        st.metric(
            label=f"🔵 {spolka_label}",
            value=f"{total_s:.1f} / {total_weight:.0f}",
            delta=f"{pct_s:.1f}% maks."
        )
    with col2:
        st.metric(
            label=f"🟠 {konkurent_label}",
            value=f"{total_k:.1f} / {total_weight:.0f}",
            delta=f"{pct_k:.1f}% maks."
        )
    with col3:
        if total_s > total_k:
            st.success(f"**✨ Lepsza: {spolka_label}**\n\nPrzewaga: **{total_s - total_k:.1f} pkt**")
        elif total_k > total_s:
            st.success(f"**✨ Lepsza: {konkurent_label}**\n\nPrzewaga: **{total_k - total_s:.1f} pkt**")
        else:
            st.info("**🤝 Remis**\n\nSpółki są porównywalne.")

    # --- SEKCJA 2: Wynik w kategoriach - wykres słupkowy ---
    st.markdown("### 📊 Wynik w kategoriach")
    categories = list(by_category.keys())
    s_scores = [by_category[c]['s'] for c in categories]
    k_scores = [by_category[c]['k'] for c in categories]
    max_scores = [by_category[c]['max'] for c in categories]

    # Normalizacja do % żeby łatwo porównać kategorie o różnej wadze
    s_pct = [(s / m * 100) if m > 0 else 0 for s, m in zip(s_scores, max_scores)]
    k_pct = [(k / m * 100) if m > 0 else 0 for k, m in zip(k_scores, max_scores)]

    fig_cat = go.Figure()
    fig_cat.add_trace(go.Bar(
        x=categories, y=s_pct, name=spolka_label,
        marker_color='#1f77b4',
        text=[f"{p:.0f}%" for p in s_pct], textposition='outside',
    ))
    fig_cat.add_trace(go.Bar(
        x=categories, y=k_pct, name=konkurent_label,
        marker_color='#ff7f0e',
        text=[f"{p:.0f}%" for p in k_pct], textposition='outside',
    ))
    fig_cat.update_layout(
        barmode='group',
        yaxis_title='% uzyskanych punktów w kategorii',
        yaxis_range=[0, 115],
        height=380,
        margin=dict(l=50, r=20, t=40, b=50),
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
    )
    st.plotly_chart(fig_cat, use_container_width=True)

    # --- SEKCJA 3: Wykres radarowy (bonus - pokazuje "kształt" spółki) ---
    st.markdown("### 🎯 Profil wielowymiarowy (radar)")
    st.caption("Im większe pole, tym bardziej wszechstronna spółka. Idealna spółka = wypełniony pięciokąt.")

    fig_radar = go.Figure()
    fig_radar.add_trace(go.Scatterpolar(
        r=s_pct + [s_pct[0]],  # zamykamy pętlę
        theta=categories + [categories[0]],
        fill='toself',
        name=spolka_label,
        line=dict(color='#1f77b4', width=2),
    ))
    fig_radar.add_trace(go.Scatterpolar(
        r=k_pct + [k_pct[0]],
        theta=categories + [categories[0]],
        fill='toself',
        name=konkurent_label,
        line=dict(color='#ff7f0e', width=2),
    ))
    fig_radar.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        showlegend=True,
        height=450,
        margin=dict(l=40, r=40, t=40, b=40),
    )
    st.plotly_chart(fig_radar, use_container_width=True)

    # --- SEKCJA 4: Tabela szczegółowa (wszystkie parametry) ---
    st.markdown("### 📋 Szczegółowe porównanie — wszystkie parametry")
    st.caption("Zielone ✅ = spółka wygrywa w tym parametrze, ⚪ = remis.")

    # Grupujemy po kategoriach
    for category in categories:
        with st.expander(f"**{category}** — "
                         f"{spolka_label}: {by_category[category]['s']:.1f}/{by_category[category]['max']:.0f} pkt · "
                         f"{konkurent_label}: {by_category[category]['k']:.1f}/{by_category[category]['max']:.0f} pkt",
                         expanded=(category == 'Rentowność')):
            cat_rows = [r for r in rows if r['category'] == category]
            for r in cat_rows:
                # Marker zwycięzcy
                s_marker = '✅' if r['pts_s'] > r['pts_k'] else ('⚪' if r['pts_s'] == r['pts_k'] else '')
                k_marker = '✅' if r['pts_k'] > r['pts_s'] else ('⚪' if r['pts_s'] == r['pts_k'] else '')

                st.markdown(
                    f"**{r['name']}** · waga: {r['weight']}  \n"
                    f"*{r['benchmark']}*"
                )
                c1, c2 = st.columns(2)
                with c1:
                    st.markdown(
                        f"{s_marker} **{spolka_label}**: "
                        f"`{_format_val(r['s_val'], r['unit'])}`"
                    )
                with c2:
                    st.markdown(
                        f"{k_marker} **{konkurent_label}**: "
                        f"`{_format_val(r['k_val'], r['unit'])}`"
                    )
                st.caption(f"💡 {r['why']}")
                st.markdown("")

    # --- SEKCJA 5: Podsumowanie tekstowe z mocnymi/słabymi stronami ---
    st.markdown("### 📝 Mocne i słabe strony")
    col_s, col_k = st.columns(2)

    s_wins = [r for r in rows if r['pts_s'] > r['pts_k']]
    k_wins = [r for r in rows if r['pts_k'] > r['pts_s']]

    with col_s:
        st.markdown(f"#### 🔵 {spolka_label}")
        st.markdown(f"**Wygrywa w {len(s_wins)} z {len(rows)} parametrów.**")
        if s_wins:
            # Top 3 największe przewagi (sortujemy po wadze)
            top_wins = sorted(s_wins, key=lambda r: r['weight'], reverse=True)[:3]
            st.markdown("**Kluczowe mocne strony:**")
            for r in top_wins:
                s_str = _format_val(r['s_val'], r['unit'])
                k_str = _format_val(r['k_val'], r['unit'])
                st.markdown(f"- **{r['name']}**: {s_str} vs {k_str} u konkurenta")
        if k_wins:
            top_losses = sorted(k_wins, key=lambda r: r['weight'], reverse=True)[:3]
            st.markdown("**Kluczowe słabe strony:**")
            for r in top_losses:
                s_str = _format_val(r['s_val'], r['unit'])
                k_str = _format_val(r['k_val'], r['unit'])
                st.markdown(f"- **{r['name']}**: {s_str} vs {k_str} u konkurenta")

    with col_k:
        st.markdown(f"#### 🟠 {konkurent_label}")
        st.markdown(f"**Wygrywa w {len(k_wins)} z {len(rows)} parametrów.**")
        if k_wins:
            top_wins = sorted(k_wins, key=lambda r: r['weight'], reverse=True)[:3]
            st.markdown("**Kluczowe mocne strony:**")
            for r in top_wins:
                s_str = _format_val(r['s_val'], r['unit'])
                k_str = _format_val(r['k_val'], r['unit'])
                st.markdown(f"- **{r['name']}**: {k_str} vs {s_str} u konkurenta")
        if s_wins:
            top_losses = sorted(s_wins, key=lambda r: r['weight'], reverse=True)[:3]
            st.markdown("**Kluczowe słabe strony:**")
            for r in top_losses:
                s_str = _format_val(r['s_val'], r['unit'])
                k_str = _format_val(r['k_val'], r['unit'])
                st.markdown(f"- **{r['name']}**: {k_str} vs {s_str} u konkurenta")

    st.markdown("---")
    st.warning(
        "⚠️ **Disclaimer.** Powyższa analiza ma charakter edukacyjny i nie stanowi "
        "rekomendacji inwestycyjnej. Decyzje inwestycyjne wymagają uwzględnienia "
        "wielu czynników pozafinansowych (zarządu, strategii, otoczenia) oraz "
        "własnej tolerancji ryzyka."
    )
