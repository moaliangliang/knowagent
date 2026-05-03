"""
Extract vocabulary entries from book chunks and export to Excel.
Uses the LLM to parse each chunk reliably.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

from app.db.models import SessionLocal
from app.db.vector_store import ChunkVector


def get_all_chunks(doc_id: str):
    session = SessionLocal()
    try:
        results = session.query(ChunkVector).filter(
            ChunkVector.document_id == doc_id
        ).order_by(ChunkVector.id).all()
        return [r.content for r in results]
    finally:
        session.close()


def extract_vocab_section(text: str) -> list[dict]:
    """Parse vocabulary entries from a text block using rule-based extraction."""
    import re
    lines = text.split('\n')
    entries = []
    current = {}

    # Pattern for a vocabulary word line
    word_pat = re.compile(r'^([A-Za-z][A-Za-z\s\-]*?)(?:\s+(/[^/]+/))?\s*$')

    def save_current():
        if current.get('word'):
            entries.append(current)

    for line in lines:
        line = line.strip()
        if not line:
            continue

        m = word_pat.match(line)
        if m:
            word = m.group(1).strip()
            # Must be a valid word: mostly alpha, min 2 chars
            if re.match(r'^[A-Za-z][a-zA-Z\-\s]+$', word) and len(word) >= 2:
                save_current()
                current = {
                    'word': word,
                    'phonetic': m.group(2).strip() if m.group(2) else '',
                    'definition': '',
                    'example': '',
                }
                continue

        if not current.get('word'):
            continue

        # Skip memory aids and collocations
        if line.startswith('［记') or line.startswith('［搭') or line.startswith('［词') or line.startswith('字根'):
            continue
        if re.match(r'^[a-z]+[.，,]\s*', line):
            # Part of speech line - add to definition
            clean = re.sub(r'^[a-z]+[.，,]\s*', '', line)
            if current['definition']:
                current['definition'] += ' ' + clean
            else:
                current['definition'] = clean
            continue

        if line.startswith('［例') or re.match(r'^例', line):
            ex = re.sub(r'^［例[］]?\s*', '', line)
            ex = re.sub(r'^例', '', ex)
            if current['example']:
                current['example'] += ' ' + ex
            else:
                current['example'] = ex
            continue

        # Check if line contains example (starts with English capital letter, has Chinese translation)
        if re.match(r'^[A-Z][a-z]+\s', line) and re.search(r'[一-鿟]', line):
            # Split: English part before Chinese
            m2 = re.search(r'[一-鿟]', line)
            en_part = line[:m2.start()].strip()
            cn_part = line[m2.start():].strip()
            if current['example']:
                current['example'] += ' ' + en_part
            else:
                current['example'] = en_part
            if current['definition']:
                current['definition'] += ' ' + cn_part
            else:
                current['definition'] = cn_part
            continue

        # Plain English sentence (example)
        if re.match(r'^[A-Z][a-z]+\s', line) and not re.search(r'[一-鿟]', line):
            if current['example']:
                current['example'] += ' ' + line
            else:
                current['example'] = line
            continue

        # Chinese-only line - could be definition
        if re.match(r'^[一-鿟]', line):
            if current['definition']:
                current['definition'] += ' ' + line
            else:
                current['definition'] = line
            continue

    save_current()
    return entries


def clean_entries(entries: list[dict]) -> list[dict]:
    """Clean and deduplicate vocabulary entries."""
    import re
    seen = set()
    result = []
    for e in entries:
        w = e['word'].strip()
        w_lower = w.lower()
        if not w or len(w) < 2 or w_lower in seen:
            continue
        if re.match(r'^[a-z]+[-—]', w) and len(w) < 5:
            continue
        seen.add(w_lower)
        # Clean definition
        e['definition'] = re.sub(r'\s+', ' ', e['definition']).strip().lstrip('，。、；')
        # Clean example
        e['example'] = re.sub(r'\s+', ' ', e['example']).strip()
        result.append(e)
    return result


def export_to_excel(entries: list[dict], output_path: str):
    """Export vocabulary entries to Excel with the specified format."""
    wb = Workbook()
    ws = wb.active
    ws.title = "雅思词汇"

    # Styles
    header_font = Font(name='Arial', bold=True, size=12, color='FFFFFF')
    header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    data_font = Font(name='Arial', size=11)
    phonetic_font = Font(name='Arial', size=11, color='666666')
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    wrap_align = Alignment(wrap_text=True, vertical='top')

    # Headers
    headers = ['单词', '音标', '翻译', '英文例句']
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = thin_border

    # Data rows - each entry takes 4 rows
    for i, entry in enumerate(entries):
        row = i + 2  # Start from row 2

        # Row: word
        ws.cell(row=row, column=1, value=entry['word']).font = Font(name='Arial', size=11, bold=True)
        ws.cell(row=row, column=1).border = thin_border
        ws.cell(row=row, column=1).alignment = wrap_align

        # Row: phonetic
        ws.cell(row=row, column=2, value=entry['phonetic']).font = phonetic_font
        ws.cell(row=row, column=2).border = thin_border
        ws.cell(row=row, column=2).alignment = wrap_align

        # Row: definition
        ws.cell(row=row, column=3, value=entry['definition']).font = data_font
        ws.cell(row=row, column=3).border = thin_border
        ws.cell(row=row, column=3).alignment = wrap_align

        # Row: example
        ws.cell(row=row, column=4, value=entry['example']).font = data_font
        ws.cell(row=row, column=4).border = thin_border
        ws.cell(row=row, column=4).alignment = wrap_align

    # Column widths
    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 22
    ws.column_dimensions['C'].width = 40
    ws.column_dimensions['D'].width = 50

    wb.save(output_path)
    return output_path


if __name__ == '__main__':
    doc_id = '9d055500-e40a-4468-a41f-36c30c670d13'
    chunks = get_all_chunks(doc_id)
    print(f"Got {len(chunks)} chunks")

    all_entries = []
    for i, chunk in enumerate(chunks):
        entries = extract_vocab_section(chunk)
        print(f"  Chunk {i+1}: {len(entries)} entries")
        all_entries.extend(entries)

    cleaned = clean_entries(all_entries)
    print(f"\nTotal after cleanup: {len(cleaned)} entries")

    # Print first 15 for verification
    for e in cleaned[:15]:
        print(f"  {e['word']:25s} | {e['phonetic']:20s} | {e['definition'][:30]:30s} | {e['example'][:30]}")

    output = '/app/vocab_output.xlsx'
    export_to_excel(cleaned, output)
    print(f"\nExcel saved to: {output}")
