"""
report_generator.py
===================
Generuje raport Word (.docx) z tabelami wskaźników, wykresami (matplotlib PNG)
i opisami edukacyjnymi.

Używa:
- python-docx do budowy dokumentu
- matplotlib do generowania wykresów (niezależne od Chrome/kaleido)

Wejście: słownik `report_blocks` z wszystkich zakładek aplikacji.
Wyjście: bytes zawartości pliku .docx (do przekazania do st.download_button).
"""

import io
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')  # backend bez GUI, działa w każdym środowisku
import matplotlib.pyplot as plt

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from financial_engine import YEARS, MODEL_THRESHOLDS, classify


# ============================================================================
# POMOCNICZE FUNKCJE DO FORMATOWANIA DOCX
# ============================================================================

def _shade_cell(cell, color_hex):
    """Tło komórki - pomocnicze XML, bo python-docx nie ma wprost API."""
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), color_hex)
    tc_pr.append(shd)


def _fmt_value(val, unit=''):
    """Formatuje wartość wskaźnika do umieszczenia w tabeli raportu."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return "N/D"
    if unit == 'tys. PLN':
        return f"{val:,.0f}".replace(",", " ")
    if unit == '%':
        return f"{val:.2f}%"
    if unit == 'x':
        return f"{val:.2f}x"
    return f"{val:.3f}"


def _add_indicator_table(doc, block, labels):
    """Dodaje do dokumentu tabelę porównawczą Spółka / Konkurent / Sektor."""
    spolka_label, konkurent_label, sektor_label = labels
    unit = block['unit']

    # 4 kolumny (Podmiot + 5 lat) → nagłówek + 3 wiersze
    table = doc.add_table(rows=4, cols=6)
    table.style = 'Light Grid Accent 1'
    table.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Nagłówek
    hdr = table.rows[0].cells
    hdr[0].text = 'Podmiot'
    for i, y in enumerate(YEARS):
        hdr[i + 1].text = str(y)
    for c in hdr:
        _shade_cell(c, 'D9E2F3')
        for p in c.paragraphs:
            for r in p.runs:
                r.bold = True

    # Dane - 3 wiersze (spółka, konkurent, sektor)
    rows_data = [
        (spolka_label, block['spolka']),
        (konkurent_label, block['konkurent']),
        (sektor_label, block['sektor']),
    ]
    for row_idx, (label, vals) in enumerate(rows_data, start=1):
        row = table.rows[row_idx].cells
        row[0].text = label
        row[0].paragraphs[0].runs[0].bold = True
        if vals is None:
            for i in range(5):
                row[i + 1].text = "—"
        else:
            for i, v in enumerate(vals):
                row[i + 1].text = _fmt_value(v, unit)
                row[i + 1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER


def _add_figure(doc, block, labels, width_inches=6.2):
    """Generuje wykres matplotlib z danych bloku i wstawia go jako obraz."""
    spolka_label, konkurent_label, sektor_label = labels

    fig, ax = plt.subplots(figsize=(10, 4.5), dpi=120)
    x = [str(y) for y in YEARS]

    def add_line(vals, label, color, style='-'):
        if vals is None:
            return
        # NaN → None dla przerw w linii (matplotlib wspiera to natywnie)
        y = [v if pd.notna(v) else np.nan for v in vals]
        ax.plot(x, y, marker='o', label=label, color=color,
                linewidth=2.2, markersize=7, linestyle=style)

    add_line(block['spolka'], spolka_label, '#1f77b4')
    add_line(block['konkurent'], konkurent_label, '#ff7f0e')
    add_line(block['sektor'], sektor_label, '#2ca02c', style='--')

    ax.set_title(f"{block['name']} (2020–2024)", fontsize=12, fontweight='bold')
    ax.set_xlabel('Rok')
    ax.set_ylabel(block['unit'] if block['unit'] else '')
    ax.legend(loc='best', frameon=True, framealpha=0.9)
    ax.grid(True, alpha=0.3, linestyle='--')
    fig.tight_layout()

    # Zapis do bufora i wstawienie do DOCX
    img_buf = io.BytesIO()
    fig.savefig(img_buf, format='png', dpi=120, bbox_inches='tight')
    plt.close(fig)  # ważne - zwalnia pamięć
    img_buf.seek(0)

    doc.add_picture(img_buf, width=Inches(width_inches))
    last_par = doc.paragraphs[-1]
    last_par.alignment = WD_ALIGN_PARAGRAPH.CENTER


def _add_indicator_section(doc, block, labels):
    """Pełna sekcja dla jednego wskaźnika: nagłówek, tabela, wykres, opis."""
    # Nagłówek wskaźnika
    h = doc.add_heading(block['name'], level=3)

    # Tabela
    _add_indicator_table(doc, block, labels)

    # Wykres
    doc.add_paragraph()  # odstęp
    _add_figure(doc, block, labels)

    # Opis - wzór, wartości wzorcowe, interpretacja
    p = doc.add_paragraph()
    r = p.add_run('Wzór: ')
    r.bold = True
    p.add_run(block['formula'])

    p = doc.add_paragraph()
    r = p.add_run('Wartości wzorcowe: ')
    r.bold = True
    p.add_run(block['reference'])

    doc.add_paragraph(block['description'])
    doc.add_paragraph()  # odstęp przed kolejnym wskaźnikiem


# ============================================================================
# GŁÓWNA FUNKCJA GENERUJĄCA RAPORT
# ============================================================================

def generate_report(report_blocks: dict, labels: tuple) -> bytes:
    """
    Tworzy kompletny raport .docx i zwraca jego zawartość w bajtach.

    Parametry:
    - report_blocks: słownik z kluczami liquidity/profitability/asset_capital/
                     market/models/summary_2024 - listy bloków wskaźników
                     zebranych podczas renderowania aplikacji.
    - labels: (nazwa_spolki, nazwa_konkurenta, nazwa_sektora)
    """
    spolka_label, konkurent_label, sektor_label = labels

    doc = Document()

    # Ustaw domyślną czcionkę
    style = doc.styles['Normal']
    style.font.name = 'Calibri'
    style.font.size = Pt(11)

    # -------------------- STRONA TYTUŁOWA --------------------
    title = doc.add_heading('Raport analizy finansowej', level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f'{spolka_label}')
    r.bold = True
    r.font.size = Pt(16)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(
        f'Analiza porównawcza ze spółką {konkurent_label} '
        f'i medianą sektora (2020–2024)'
    ).italic = True

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run('Projekt MKFP – automatycznie wygenerowany raport').italic = True

    doc.add_page_break()

    # -------------------- ROZDZIAŁ 1: PŁYNNOŚĆ --------------------
    doc.add_heading('1. Analiza płynności finansowej', level=1)
    doc.add_paragraph(
        'Analiza płynności obejmuje sześć wskaźników – trzy w ujęciu statycznym '
        '(bazujące na danych bilansowych) oraz trzy w ujęciu dynamicznym '
        '(oparte o rachunek przepływów pieniężnych). Wskaźniki statyczne '
        'pokazują stan na dzień bilansowy, dynamiczne – zdolność generowania '
        'gotówki w trakcie okresu sprawozdawczego.'
    )
    doc.add_heading('1.1. Płynność w ujęciu statycznym', level=2)
    for block in report_blocks['liquidity'][:3]:
        _add_indicator_section(doc, block, labels)
    doc.add_heading('1.2. Płynność w ujęciu dynamicznym', level=2)
    for block in report_blocks['liquidity'][3:]:
        _add_indicator_section(doc, block, labels)

    doc.add_page_break()

    # -------------------- ROZDZIAŁ 2: RENTOWNOŚĆ --------------------
    doc.add_heading('2. Analiza rentowności', level=1)
    doc.add_paragraph(
        'Analiza rentowności obejmuje wyniki bezwzględne (w tys. PLN) oraz '
        'pięć wskaźników względnych na trzech poziomach RZiS (brutto sprzedaży, '
        'operacyjnym, netto) oraz dwa wskaźniki odnoszące wynik do pozycji '
        'bilansowych (ROA, ROE).'
    )
    doc.add_heading('2.1. Wyniki bezwzględne', level=2)
    for block in report_blocks['profitability'][:4]:
        _add_indicator_section(doc, block, labels)
    doc.add_heading('2.2. Wskaźniki względne', level=2)
    for block in report_blocks['profitability'][4:]:
        _add_indicator_section(doc, block, labels)

    doc.add_page_break()

    # -------------------- ROZDZIAŁ 3: MAJĄTKOWO-KAPITAŁOWA --------------------
    doc.add_heading('3. Analiza sytuacji majątkowo-kapitałowej', level=1)
    doc.add_paragraph(
        'Analiza skupia się na ocenie struktury finansowania majątku '
        'przedsiębiorstwa – relacji między kapitałem własnym a obcym oraz '
        'sposobu pokrycia poszczególnych składników majątku. Wyniki pozwalają '
        'określić stopień ryzyka finansowego, niezależność finansową spółki '
        'oraz efektywność zarządzania aktywami.'
    )
    for block in report_blocks['asset_capital']:
        _add_indicator_section(doc, block, labels)

    doc.add_page_break()

    # -------------------- ROZDZIAŁ 4: POZYCJA RYNKOWA --------------------
    doc.add_heading('4. Analiza pozycji rynkowej', level=1)
    doc.add_paragraph(
        'Wskaźniki wyceny giełdowej (market multiples) zestawiające wartość '
        'rynkową przedsiębiorstwa z wynikami finansowymi. Umożliwiają ocenę, '
        'jak inwestorzy wyceniają spółkę w porównaniu do generowanych przychodów, '
        'zysku i wartości bilansowej.'
    )
    for block in report_blocks['market']:
        _add_indicator_section(doc, block, labels)

    doc.add_page_break()

    # -------------------- ROZDZIAŁ 5: ANALIZA SYNTETYCZNA --------------------
    doc.add_heading('5. Analiza syntetyczna – modele predykcji bankructwa', level=1)
    doc.add_paragraph(
        'Pięć polskich modeli dyskryminacyjnych służących do całościowej '
        'oceny kondycji finansowej. Modele łączą kilka wskaźników w jedną '
        'funkcję klasyfikacyjną, pozwalającą przypisać podmiot do grupy '
        'bezpiecznej (+), szarej strefy (+/−) lub zagrożonej (−).'
    )
    for block in report_blocks['models']:
        _add_indicator_section(doc, block, labels)

    # --- Zestawienie zbiorcze klasyfikacji za ostatni rok (2024) ---
    doc.add_heading('5.6. Zestawienie zbiorcze – klasyfikacja za 2024 rok', level=2)
    doc.add_paragraph(
        'Legenda: "+" = brak zagrożeń (wynik powyżej progu bezpiecznego); '
        '"–" = zagrożenie finansowe (wynik poniżej progu dolnego); '
        '"+/–" = szara strefa (wynik w przedziale niejednoznacznym).'
    )

    summary = report_blocks.get('summary_2024', {})
    if summary:
        rows = summary['rows']
        table = doc.add_table(rows=len(rows) + 1, cols=4)
        table.style = 'Light Grid Accent 1'

        # Nagłówek
        hdr = table.rows[0].cells
        hdr[0].text = 'Model'
        hdr[1].text = spolka_label
        hdr[2].text = konkurent_label
        hdr[3].text = sektor_label
        for c in hdr:
            _shade_cell(c, 'D9E2F3')
            for p in c.paragraphs:
                for r in p.runs:
                    r.bold = True

        # Dane
        for i, row_data in enumerate(rows, start=1):
            cells = table.rows[i].cells
            # Pobieramy z wiersza wartości jak w formacie z aplikacji
            cells[0].text = row_data['Model'].replace('**', '')
            cells[1].text = row_data[spolka_label].replace('**', '')
            cells[2].text = row_data[konkurent_label].replace('**', '')
            cells[3].text = row_data[sektor_label].replace('**', '')

            # Wiersze SUMA - pogrubienie i podświetlenie
            if 'SUMA' in row_data['Model']:
                for c in cells:
                    _shade_cell(c, 'FFF2CC')
                    for p in c.paragraphs:
                        for r in p.runs:
                            r.bold = True

    # -------------------- ZAPIS DO BYTES --------------------
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
