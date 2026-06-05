"""
Read and write PDF, DOCX, PPTX, XLSX, XLS files.
Each file type is represented as a list of Segment objects.
"""
from __future__ import annotations
import copy
import os
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Segment:
    text: str
    meta: dict = field(default_factory=dict)  # internal metadata for save


# ─────────────────────────── PDF ────────────────────────────

def read_pdf(path: str) -> list[Segment]:
    import fitz  # PyMuPDF
    doc = fitz.open(path)
    segments = []
    for page_num, page in enumerate(doc):
        blocks = page.get_text("blocks")
        for block in blocks:
            # block: (x0, y0, x1, y1, text, block_no, block_type)
            if block[6] != 0:  # skip image blocks (type 1)
                continue
            text = block[4].strip()
            if not text:
                continue
            segments.append(Segment(
                text=text,
                meta={
                    "type": "pdf",
                    "page": page_num,
                    "bbox": block[:4],
                    "block_no": block[5],
                },
            ))
    doc.close()
    return segments


def save_pdf(original_path: str, segments: list[Segment], translations: list[str], out_path: str):
    """
    Save translated PDF: redact original text blocks and insert translations.
    Falls back to text-only PDF if layout replacement fails.
    """
    import fitz

    # Build a mapping: (page, block_no) -> translation
    trans_map: dict[tuple[int, int], str] = {}
    for seg, tr in zip(segments, translations):
        if seg.meta.get("type") == "pdf":
            key = (seg.meta["page"], seg.meta["block_no"])
            trans_map[key] = tr

    doc = fitz.open(original_path)

    for page_num, page in enumerate(doc):
        blocks = page.get_text("blocks")
        for block in blocks:
            if block[6] != 0:
                continue
            block_no = block[5]
            key = (page_num, block_no)
            if key not in trans_map:
                continue
            translated = trans_map[key]
            rect = fitz.Rect(block[:4])

            # Redact original text
            page.add_redact_annot(rect, fill=(1, 1, 1))
        page.apply_redactions()

        # Insert translated text
        for block in blocks:
            if block[6] != 0:
                continue
            block_no = block[5]
            key = (page_num, block_no)
            if key not in trans_map:
                continue
            translated = trans_map[key]
            rect = fitz.Rect(block[:4])

            # Determine approximate font size from original span
            spans = page.get_text("dict")  # won't work after redaction, use heuristic
            fontsize = 11

            # Try to fit text into rect
            page.insert_textbox(
                rect,
                translated,
                fontname="helv",
                fontsize=fontsize,
                color=(0, 0, 0),
                align=0,
            )

    doc.save(out_path)
    doc.close()


# ─────────────────────────── DOCX / DOC ────────────────────────────

def _doc_to_docx(path: str, tmpdir: str) -> str:
    """把舊 .doc 轉成 .docx。跨平台：Windows 用 COM 叫 Word(台灣Office)→WPS(大陸)；
    macOS 用 textutil；再退 LibreOffice（Mac/Win 路徑都試）→ antiword。"""
    import subprocess, shutil, sys

    base = os.path.splitext(os.path.basename(path))[0]
    abspath = os.path.abspath(path)
    out_docx = os.path.abspath(os.path.join(tmpdir, base + ".docx"))

    # ── Windows：COM 自動化叫 Word / WPS 轉檔（依序：MS Word → WPS）──
    if sys.platform.startswith("win"):
        try:
            import pythoncom
            import win32com.client as win32  # pywin32
            pythoncom.CoInitialize()
            try:
                for progid in ("Word.Application", "kwps.Application", "wps.Application"):
                    try:
                        app = win32.Dispatch(progid)
                    except Exception:
                        continue
                    try:
                        try: app.Visible = False
                        except Exception: pass
                        try: app.DisplayAlerts = 0
                        except Exception: pass
                        doc = app.Documents.Open(abspath)
                        doc.SaveAs(out_docx, FileFormat=16)   # 16 = wdFormatXMLDocument(.docx)
                        doc.Close(False)
                        app.Quit()
                        if os.path.exists(out_docx):
                            return out_docx
                    except Exception:
                        try: app.Quit()
                        except Exception: pass
            finally:
                try: pythoncom.CoUninitialize()
                except Exception: pass
        except Exception:
            pass   # 沒裝 pywin32 / 沒裝 Word/WPS → 往下試別的

    # ── macOS 內建 textutil ──
    textutil = shutil.which("textutil")
    if textutil:
        r = subprocess.run(
            [textutil, "-convert", "docx", abspath, "-output", out_docx],
            capture_output=True, timeout=30,
        )
        if r.returncode == 0 and os.path.exists(out_docx):
            return out_docx

    # ── LibreOffice（macOS / Windows / Linux 路徑都試）──
    lo_candidates = [
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        shutil.which("soffice") or "",
        shutil.which("libreoffice") or "",
    ]
    lo_bin = next((p for p in lo_candidates if p and os.path.exists(p)), None)
    if lo_bin:
        r = subprocess.run(
            [lo_bin, "--headless", "--convert-to", "docx", "--outdir", tmpdir, abspath],
            capture_output=True, timeout=60,
        )
        converted = os.path.join(tmpdir, base + ".docx")
        if r.returncode == 0 and os.path.exists(converted):
            return converted

    # ── antiword（僅能提取純文字）──
    antiword = shutil.which("antiword")
    if antiword:
        r = subprocess.run([antiword, abspath], capture_output=True, timeout=30)
        if r.returncode == 0:
            txt_path = os.path.join(tmpdir, base + ".txt")
            with open(txt_path, "wb") as f:
                f.write(r.stdout)
            return _txt_to_fake_docx(txt_path, out_docx)

    raise ValueError(
        "無法開啟 .doc 檔案。請任選一個方式：\n"
        "  ① 用 Word（台灣 Office）或 WPS（大陸）開啟，另存為 .docx 再開\n"
        "  ② 安裝 LibreOffice（免費）後重試\n"
        "  ③ Windows 裝了 Word/WPS 時本工具會自動轉檔（需 pip install pywin32）"
    )


def _txt_to_fake_docx(txt_path: str, out_docx: str) -> str:
    """Wrap plain text into a minimal .docx so read_docx can parse it."""
    from docx import Document
    doc = Document()
    with open(txt_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            doc.add_paragraph(line.rstrip())
    doc.save(out_docx)
    return out_docx


def read_doc(path: str) -> list[Segment]:
    """Read legacy .doc by converting to .docx with LibreOffice first."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        docx_path = _doc_to_docx(path, tmpdir)
        segs = read_docx(docx_path)
        # Remap meta type so save knows it came from .doc
        for s in segs:
            s.meta["type"] = "doc"
        return segs


def read_docx(path: str) -> list[Segment]:
    from docx import Document
    from docx.table import Table
    from docx.oxml.ns import qn
    doc = Document(path)
    segments = []

    # Body paragraphs
    for para_idx, para in enumerate(doc.paragraphs):
        text = para.text.strip()
        if not text:
            continue
        segments.append(Segment(
            text=text,
            meta={"type": "docx", "para_idx": para_idx},
        ))

    # All tables including nested ones (doc.tables only returns top-level)
    tbl_elems = doc.element.body.findall('.//' + qn('w:tbl'))
    for tbl_idx, tbl_elem in enumerate(tbl_elems):
        table = Table(tbl_elem, doc.element.body)
        for row_idx, row in enumerate(table.rows):
            seen_tc_ids: set[int] = set()
            for col_idx, cell in enumerate(row.cells):
                tc_id = id(cell._tc)
                if tc_id in seen_tc_ids:
                    continue  # skip duplicate from horizontal cell merge
                seen_tc_ids.add(tc_id)
                for cp_idx, para in enumerate(cell.paragraphs):
                    text = para.text.strip()
                    if not text:
                        continue
                    segments.append(Segment(
                        text=text,
                        meta={
                            "type": "docx_table",
                            "tbl": tbl_idx,
                            "row": row_idx,
                            "col": col_idx,
                            "para": cp_idx,
                        },
                    ))
    return segments


def save_docx(original_path: str, segments: list[Segment], translations: list[str], out_path: str):
    from docx import Document
    from docx.table import Table
    from docx.oxml.ns import qn
    doc = Document(original_path)

    para_map: dict[int, str] = {}
    table_map: dict[tuple[int, int, int, int], str] = {}
    for seg, tr in zip(segments, translations):
        t = seg.meta.get("type")
        if t == "docx":
            para_map[seg.meta["para_idx"]] = tr
        elif t == "docx_table":
            key = (seg.meta["tbl"], seg.meta["row"], seg.meta["col"], seg.meta["para"])
            table_map[key] = tr

    for para_idx, para in enumerate(doc.paragraphs):
        tr = para_map.get(para_idx)
        if tr:  # skip empty — preserve original text
            _replace_paragraph_text(para, tr)

    tbl_elems = doc.element.body.findall('.//' + qn('w:tbl'))
    for tbl_idx, tbl_elem in enumerate(tbl_elems):
        table = Table(tbl_elem, doc.element.body)
        for row_idx, row in enumerate(table.rows):
            seen_tc_ids: set[int] = set()
            for col_idx, cell in enumerate(row.cells):
                tc_id = id(cell._tc)
                if tc_id in seen_tc_ids:
                    continue
                seen_tc_ids.add(tc_id)
                for cp_idx, para in enumerate(cell.paragraphs):
                    key = (tbl_idx, row_idx, col_idx, cp_idx)
                    tr = table_map.get(key)
                    if tr:  # skip empty — preserve original text
                        _replace_paragraph_text(para, tr)

    doc.save(out_path)


def _replace_paragraph_text(para, new_text: str):
    """Replace all paragraph content with new_text, preserving paragraph and first-run formatting."""
    from copy import deepcopy
    from docx.oxml.ns import qn
    p = para._p
    pPr = p.find(qn('w:pPr'))

    # Save first run's character properties before clearing
    first_r = p.find(qn('w:r'))
    rPr = deepcopy(first_r.find(qn('w:rPr'))) if first_r is not None else None

    # Remove ALL content except paragraph properties (clears runs, SDT, hyperlinks, etc.)
    for child in list(p):
        if child is not pPr:
            p.remove(child)

    # Build fresh run with translation
    from lxml import etree
    W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    r = etree.SubElement(p, f'{{{W}}}r')
    if rPr is not None:
        r.append(rPr)
    t = etree.SubElement(r, f'{{{W}}}t')
    t.text = new_text
    if new_text != new_text.strip() or '  ' in new_text:
        t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')


# ─────────────────────────── PPTX ────────────────────────────

def read_pptx(path: str) -> list[Segment]:
    from pptx import Presentation
    from pptx.util import Pt
    prs = Presentation(path)
    segments = []
    for slide_idx, slide in enumerate(prs.slides):
        for shape_idx, shape in enumerate(slide.shapes):
            # Text frame shapes (text boxes, placeholders, etc.)
            if shape.has_text_frame:
                for para_idx, para in enumerate(shape.text_frame.paragraphs):
                    text = para.text.strip()
                    if not text:
                        continue
                    segments.append(Segment(
                        text=text,
                        meta={
                            "type": "pptx",
                            "slide": slide_idx,
                            "shape": shape_idx,
                            "para": para_idx,
                        },
                    ))

            # Table shapes
            if shape.has_table:
                for row_idx, row in enumerate(shape.table.rows):
                    for col_idx, cell in enumerate(row.cells):
                        for para_idx, para in enumerate(cell.text_frame.paragraphs):
                            text = para.text.strip()
                            if not text:
                                continue
                            segments.append(Segment(
                                text=text,
                                meta={
                                    "type": "pptx_table",
                                    "slide": slide_idx,
                                    "shape": shape_idx,
                                    "row": row_idx,
                                    "col": col_idx,
                                    "para": para_idx,
                                },
                            ))
    return segments


def save_pptx(original_path: str, segments: list[Segment], translations: list[str], out_path: str):
    from pptx import Presentation
    prs = Presentation(original_path)

    # Build mappings
    shape_map: dict[tuple[int, int, int], str] = {}
    table_map: dict[tuple[int, int, int, int, int], str] = {}
    for seg, tr in zip(segments, translations):
        t = seg.meta.get("type")
        if t == "pptx":
            key = (seg.meta["slide"], seg.meta["shape"], seg.meta["para"])
            shape_map[key] = tr
        elif t == "pptx_table":
            key = (seg.meta["slide"], seg.meta["shape"], seg.meta["row"], seg.meta["col"], seg.meta["para"])
            table_map[key] = tr

    for slide_idx, slide in enumerate(prs.slides):
        for shape_idx, shape in enumerate(slide.shapes):
            if shape.has_text_frame:
                for para_idx, para in enumerate(shape.text_frame.paragraphs):
                    key = (slide_idx, shape_idx, para_idx)
                    tr = shape_map.get(key)
                    if tr:
                        _replace_pptx_paragraph(para, tr)

            if shape.has_table:
                for row_idx, row in enumerate(shape.table.rows):
                    for col_idx, cell in enumerate(row.cells):
                        for para_idx, para in enumerate(cell.text_frame.paragraphs):
                            key = (slide_idx, shape_idx, row_idx, col_idx, para_idx)
                            tr = table_map.get(key)
                            if tr:
                                _replace_pptx_paragraph(para, tr)

    prs.save(out_path)


def _replace_pptx_paragraph(para, new_text: str):
    """Replace paragraph text while keeping the first run's formatting."""
    if not para.runs:
        return
    para.runs[0].text = new_text
    for run in para.runs[1:]:
        run.text = ""


# ─────────────────────────── XLSX / XLS ────────────────────────────

def read_xlsx(path: str) -> list[Segment]:
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    segments = []
    for sheet_idx, sheet in enumerate(wb.worksheets):
        for row in sheet.iter_rows():
            for cell in row:
                text = str(cell.value).strip() if cell.value is not None else ""
                if not text or text == "None":
                    continue
                segments.append(Segment(
                    text=text,
                    meta={
                        "type": "xlsx",
                        "sheet": sheet_idx,
                        "row": cell.row,
                        "col": cell.column,
                    },
                ))
    return segments


def save_xlsx(original_path: str, segments: list[Segment], translations: list[str], out_path: str):
    import openpyxl
    wb = openpyxl.load_workbook(original_path, data_only=True)
    sheets = wb.worksheets

    # Build mapping (sheet, row, col) -> translation
    trans_map: dict[tuple[int, int, int], str] = {}
    for seg, tr in zip(segments, translations):
        if seg.meta.get("type") == "xlsx":
            key = (seg.meta["sheet"], seg.meta["row"], seg.meta["col"])
            trans_map[key] = tr

    for sheet_idx, sheet in enumerate(sheets):
        for row in sheet.iter_rows():
            for cell in row:
                key = (sheet_idx, cell.row, cell.column)
                if key in trans_map:
                    cell.value = trans_map[key]

    wb.save(out_path)


def read_xls(path: str) -> list[Segment]:
    import xlrd
    wb = xlrd.open_workbook(path)
    segments = []
    for sheet_idx in range(wb.nsheets):
        sheet = wb.sheet_by_index(sheet_idx)
        for row_idx in range(sheet.nrows):
            for col_idx in range(sheet.ncols):
                value = sheet.cell_value(row_idx, col_idx)
                text = str(value).strip() if value != "" else ""
                if not text:
                    continue
                segments.append(Segment(
                    text=text,
                    meta={
                        "type": "xls",
                        "sheet": sheet_idx,
                        "row": row_idx,
                        "col": col_idx,
                    },
                ))
    return segments


def save_xls_as_xlsx(original_path: str, segments: list[Segment], translations: list[str], out_path: str):
    """XLS is read-only via xlrd; save translated version as XLSX."""
    import xlrd
    import openpyxl
    wb_in = xlrd.open_workbook(original_path)

    # Build mapping
    trans_map: dict[tuple[int, int, int], str] = {}
    for seg, tr in zip(segments, translations):
        if seg.meta.get("type") == "xls":
            key = (seg.meta["sheet"], seg.meta["row"], seg.meta["col"])
            trans_map[key] = tr

    wb_out = openpyxl.Workbook()
    wb_out.remove(wb_out.active)

    for sheet_idx in range(wb_in.nsheets):
        sheet_in = wb_in.sheet_by_index(sheet_idx)
        ws = wb_out.create_sheet(title=sheet_in.name)
        for row_idx in range(sheet_in.nrows):
            for col_idx in range(sheet_in.ncols):
                key = (sheet_idx, row_idx, col_idx)
                original_val = sheet_in.cell_value(row_idx, col_idx)
                new_val = trans_map.get(key, original_val)
                ws.cell(row=row_idx + 1, column=col_idx + 1, value=new_val)

    wb_out.save(out_path)


# ─────────────────────────── Dispatch ────────────────────────────

def read_file(path: str) -> list[Segment]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return read_pdf(path)
    elif ext == ".docx":
        return read_docx(path)
    elif ext == ".doc":
        return read_doc(path)
    elif ext in (".ppt", ".pptx"):
        return read_pptx(path)
    elif ext == ".xlsx":
        return read_xlsx(path)
    elif ext == ".xls":
        return read_xls(path)
    else:
        raise ValueError(f"不支援的格式：{ext}")


def save_file(original_path: str, segments: list[Segment], translations: list[str], out_path: str):
    ext = os.path.splitext(original_path)[1].lower()
    if ext == ".pdf":
        save_pdf(original_path, segments, translations, out_path)
    elif ext == ".docx":
        save_docx(original_path, segments, translations, out_path)
    elif ext == ".doc":
        # .doc is read-only binary; save translated version as .docx
        save_docx(original_path, segments, translations, out_path)
    elif ext in (".ppt", ".pptx"):
        save_pptx(original_path, segments, translations, out_path)
    elif ext == ".xlsx":
        save_xlsx(original_path, segments, translations, out_path)
    elif ext == ".xls":
        save_xls_as_xlsx(original_path, segments, translations, out_path)
    else:
        raise ValueError(f"不支援的格式：{ext}")
