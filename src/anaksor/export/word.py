"""Word (.docx) from the OCR layout, rebuilt from geometry only (``anaksor-ocr[docx]``).

* headings: one or two lines clearly taller than the page's body text;
* alignment: centred and right-aligned blocks from their margins in the text area;
* indentation: left and first-line indents from x positions;
* prose versus lists and forms: lines that run to the block's right edge are reflowed into
  one paragraph (Khmer lines join without a space, other scripts with one); short or
  ragged lines (addresses, receipts, poems) keep their line breaks;
* receipts and forms: a value far to the right of its label, at the right margin, goes
  after a right-aligned tab stop, so prices line up on the right as on the paper;
* one Word page per input page.

With page regions (``OCR(regions=True)``): one section per page, its header, footer and
page-number blocks in that section's Word header and footer, a footer of side-by-side columns
as a borderless row of cells; titles as headings; tables as Word tables, their rows and cells
from ``anaksor.fields.tables``; figures, stamps and formulas cropped from the page image
(needs "image") as pictures.
"""

from __future__ import annotations

import io

import numpy as np

from ..geometry import line_geometry

LOW_SCORE = 0.7
KHMER_FONT = "Khmer OS Siemreap"  # the usual Khmer body font in Cambodian offices


def _is_khmer(c: str) -> bool:
    return "ក" <= c <= "៿" or "᧠" <= c <= "᧿"


def _join(a: str, b: str) -> str:
    """Join two reflowed lines: Khmer words carry no spaces, so a Khmer line break is
    a word boundary and joins without one; anything else gets a space."""
    if not a or not b:
        return ""
    return "" if _is_khmer(a[-1]) and _is_khmer(b[0]) else " "


def _font(run_or_style, size_pt=None, bold=None):
    from docx.oxml.ns import qn
    from docx.shared import Pt

    f = run_or_style.font
    f.name = KHMER_FONT
    rpr = (run_or_style.element if hasattr(run_or_style, "element") else run_or_style._element).get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), KHMER_FONT)
    if size_pt:
        f.size = Pt(size_pt)
        szcs = rpr.find(qn("w:szCs"))
        if szcs is None:
            szcs = rpr.makeelement(qn("w:szCs"), {})
            rpr.append(szcs)
        szcs.set(qn("w:val"), str(int(round(size_pt * 2))))
    if bold is not None:
        f.bold = bold
        f.cs_bold = bold


def _max_gap(quads) -> float:
    """Widest horizontal gap between consecutive boxes of a line (px)."""
    xs = sorted((min(p[0] for p in q), max(p[0] for p in q)) for q in quads)
    return max([b[0] - a[1] for a, b in zip(xs, xs[1:])] or [0.0])


PICTURE_TYPES = ("figure", "seal", "formula")


def _picture(b) -> dict:
    r = [min(p[0] for p in b["box"]), min(p[1] for p in b["box"]), max(p[0] for p in b["box"]), max(p[1] for p in b["box"])]
    return {"picture": r, "kind": b.get("kind") or b["type"], "lines": []}


def _place(x0: float, x1: float, area) -> str:
    """Where a span stands in the text area: centre, right or left."""
    aw = max(area[1] - area[0], 1.0)
    lm, rm = (x0 - area[0]) / aw, (area[1] - x1) / aw
    if lm > 0.08 and rm > 0.08 and abs(lm - rm) < 0.06:
        return "center"
    if lm > 0.3 and rm < 0.04:
        return "right"
    return "left"


def _blocks_layout(page):
    """Per block: dict(lines, heading level, role, alignment, indents, reflow, size), a picture,
    or a table's rows (``table``)."""
    from ..fields.tables import page_tables

    lines = page["lines"]
    if not lines:
        return [_picture(b) for b in page["blocks"] if b.get("type") in PICTURE_TYPES]
    rows = {t["block"]: t["rows"] for t in page_tables(page, page["blocks"]) if t["rows"]}
    geo = [line_geometry(l["quads"]) for l in lines]
    hs = np.array([g[3] for g in geo])
    med = float(np.median(hs)) or 1.0
    x0s = np.array([min(p[0] for p in l["box"]) for l in lines])
    x1s = np.array([max(p[0] for p in l["box"]) for l in lines])
    ax0, ax1 = float(x0s.min()), float(x1s.max())
    aw = max(ax1 - ax0, 1.0)
    out = []
    for k, b in enumerate(page["blocks"]):
        if b.get("type") in PICTURE_TYPES:
            out.append(_picture(b))
            continue
        idx = [i for i in b["lines"] if lines[i].get("text", "").strip()]
        if not idx:
            continue
        bh = float(np.median(hs[idx]))
        ratio = bh / med
        if k in rows:
            out.append(
                {"table": rows[k], "lines": idx, "role": "table", "size": float(np.clip(round(12 * ratio * 2) / 2, 8, 12))}
            )
            continue
        bx0, bx1 = float(x0s[idx].min()), float(x1s[idx].max())
        bw = max(bx1 - bx0, 1.0)
        nchar = sum(len(lines[i]["text"]) for i in idx)
        heading = 1 if ratio >= 1.7 else 2 if ratio >= 1.3 else 0
        if len(idx) > 2 or nchar > 120:
            heading = 0
        lm = (bx0 - ax0) / aw
        align = _place(bx0, bx1, (ax0, ax1))
        full = sum(1 for i in idx[:-1] if (x1s[i] - x0s[i]) >= 0.8 * bw)
        gapped = any(_max_gap(lines[i]["quads"]) > 2.5 * hs[i] for i in idx)  # label ...... value
        reflow = len(idx) >= 2 and full >= 0.6 * (len(idx) - 1) and align == "left" and not gapped
        first = (float(x0s[idx[0]]) - bx0) / aw if reflow and x0s[idx[0]] - bx0 > bh else 0.0
        role = b.get("role", "text")
        if role in ("title", "doc_title") and not heading:
            heading = 1 if role == "doc_title" else 2
        out.append(
            {
                "lines": idx,
                "heading": heading,
                "role": role,
                "align": align,
                "reflow": reflow,
                "area": (ax0, ax1),
                "left": lm if align == "left" and lm > 0.04 else 0.0,
                "first": first,
                "size": float(np.clip(round(12 * ratio * 2) / 2, 8, 28)),
            }
        )
    return out


def _add_picture(doc, page, rect, text_cm: float):
    """Crop ``rect`` (page pixels) from the page image, as wide on the text column as on the
    page, aligned where it stood."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm

    img = page["image"]
    k = img.width / float(page["width"])
    box = (
        max(0, int(rect[0] * k)),
        max(0, int(rect[1] * k)),
        min(img.width, int(rect[2] * k) + 1),
        min(img.height, int(rect[3] * k) + 1),
    )
    if box[2] - box[0] < 2 or box[3] - box[1] < 2:
        return None
    buf = io.BytesIO()
    img.crop(box).convert("RGB").save(buf, "PNG")
    buf.seek(0)
    frac = (rect[2] - rect[0]) / float(page["width"])
    doc.add_picture(buf, width=Cm(round(max(min(frac * 21.0, text_cm), 0.8), 2)))
    par = doc.paragraphs[-1]
    cx = (rect[0] + rect[2]) / 2 / float(page["width"])
    par.alignment = (
        WD_ALIGN_PARAGRAPH.CENTER if 0.4 < cx < 0.6 else WD_ALIGN_PARAGRAPH.RIGHT if cx >= 0.6 else WD_ALIGN_PARAGRAPH.LEFT
    )
    return par


def _add_table(doc, rows, size: float) -> None:
    """A bordered Word table, one cell per table cell, its first row bold."""
    from docx.shared import Pt

    table = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows))
    table.style = "Table Grid"
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            par = table.cell(r, c).paragraphs[0]
            par.paragraph_format.space_after = Pt(0)
            for k, part in enumerate(text.split("\n")):
                if k > 0:
                    par.add_run().add_break()
                _font(par.add_run(part), size, True if r == 0 else None)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def _tabbed(line, area) -> str:
    """Line text with a tab before a last part that sits alone at the right margin."""
    parts, quads = line.get("parts"), line["quads"]
    text = line["text"].strip()
    if not parts or len(parts) != len(quads) or len(parts) < 2:
        return text
    h = line_geometry(quads)[3]
    xs0 = [min(p[0] for p in q) for q in quads]
    xs1 = [max(p[0] for p in q) for q in quads]
    gap = xs0[-1] - xs1[-2]
    at_right = (area[1] - xs1[-1]) < 0.05 * max(area[1] - area[0], 1.0)
    if gap > 2.5 * h and at_right:
        return (" ".join(t for t in parts[:-1] if t).strip() + "\t" + parts[-1].strip()).strip("\t")
    return text


def _span(blk, lines) -> tuple[float, float]:
    xs = [p[0] for i in blk["lines"] for p in lines[i]["box"]]
    return min(xs), max(xs)


def _columns(blks, lines) -> list[dict]:
    """Footer blocks as they stand side by side: blocks whose spans overlap share a column;
    columns left to right, each one's blocks top to bottom."""
    cols: list[dict] = []
    for blk in sorted(blks, key=lambda b: _span(b, lines)[0]):
        x0, x1 = _span(blk, lines)
        if cols and x0 <= cols[-1]["x1"]:
            cols[-1]["blocks"].append(blk)
            cols[-1]["x1"] = max(cols[-1]["x1"], x1)
        else:
            cols.append({"x0": x0, "x1": x1, "blocks": [blk]})
    for c in cols:
        c["blocks"].sort(key=lambda b: min(p[1] for i in b["lines"] for p in lines[i]["box"]))
    return cols


def _edges(col, lines) -> str:
    """How a column's lines line up: on their left edges, centres or right edges."""
    boxes = [lines[i]["box"] for b in col["blocks"] for i in b["lines"]]
    x0 = [min(p[0] for p in q) for q in boxes]
    x1 = [max(p[0] for p in q) for q in boxes]
    spread = [max(v) - min(v) for v in (x0, [(a + b) / 2 for a, b in zip(x0, x1)], x1)]
    return ("left", "center", "right")[spread.index(min(spread))]


def _write_footer(part, blks, lines, area, text_cm: float, align) -> None:
    """The page's footer blocks in the Word footer, laid out as on the page. One column: its
    paragraphs placed where the column stands. Side-by-side columns (an address on the left,
    phone and e-mail on the right): a borderless row, one cell per column, cut halfway between
    columns, each cell's lines lined up as they are on the page."""
    from docx.shared import Cm, Pt

    def fill(par, blk):
        par.paragraph_format.space_after = Pt(0)
        for k, i in enumerate(blk["lines"]):
            if k > 0:
                par.add_run().add_break()
            _font(par.add_run(lines[i]["text"].strip()), min(blk["size"], 10))

    cols = _columns(blks, lines)
    first = part.paragraphs[0]
    if len(cols) == 1:
        place = _place(cols[0]["x0"], cols[0]["x1"], area)
        for k, blk in enumerate(cols[0]["blocks"]):
            par = first if k == 0 else part.add_paragraph()
            par.alignment = align[place]
            fill(par, blk)
        return
    aw = max(area[1] - area[0], 1.0)
    cuts = [area[0], *((a["x1"] + b["x0"]) / 2 for a, b in zip(cols, cols[1:])), area[1]]
    widths = [Cm(max(round((b - a) / aw * text_cm, 2), 1.0)) for a, b in zip(cuts, cuts[1:])]
    table = part.add_table(1, len(cols), Cm(text_cm))
    table.autofit = False
    first._p.addprevious(table._tbl)
    first.paragraph_format.space_after = Pt(0)
    first.paragraph_format.line_spacing = Pt(1)
    for k, (col, cell, width) in enumerate(zip(cols, table.rows[0].cells, widths)):
        table.columns[k].width = width
        cell.width = width
        edge = _edges(col, lines)
        for k, blk in enumerate(col["blocks"]):
            par = cell.paragraphs[0] if k == 0 else cell.add_paragraph()
            par.alignment = align[edge]
            fill(par, blk)


def build_docx(pages, title: str = "Khmer OCR", highlight_low: bool = False) -> bytes:
    """Word file rebuilt from the OCR layout (see the module docstring)."""
    try:
        from docx import Document
    except ImportError as e:
        raise ImportError("Word export needs python-docx: pip install 'anaksor-ocr[docx]'") from e
    from docx.enum.section import WD_SECTION
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX, WD_TAB_ALIGNMENT
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    doc.core_properties.title = title
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(2.5))
    text_cm = 16.0
    _font(doc.styles["Normal"], 12)
    for name in ("Heading 1", "Heading 2"):
        st = doc.styles[name]
        _font(st, None, True)
        st.font.color.rgb = RGBColor(0x16, 0x23, 0x2E)
    align = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER, "right": WD_ALIGN_PARAGRAPH.RIGHT}

    sections = any(b.get("type") for p in pages for b in p["blocks"])
    for pi, page in enumerate(pages):
        if pi > 0 and sections:
            new = doc.add_section(WD_SECTION.NEW_PAGE)
            new.header.is_linked_to_previous = False
            new.footer.is_linked_to_previous = False
        elif pi > 0:
            doc.add_page_break()
        sec = doc.sections[-1]
        lines = page["lines"]
        foot = []
        for blk in _blocks_layout(page):
            if "picture" in blk:
                if page.get("image") is not None:
                    _add_picture(doc, page, blk["picture"], text_cm)
                continue
            if "table" in blk:
                _add_table(doc, blk["table"], blk["size"])
                continue
            role = blk.get("role", "text")
            if role in ("footer", "page_number"):
                foot.append(blk)
                continue
            if role == "header":
                part = sec.header
                par = part.paragraphs[0] if not part.paragraphs[0].text else part.add_paragraph()
                par.alignment = align[blk["align"]]
                for k, i in enumerate(blk["lines"]):
                    if k > 0:
                        par.add_run().add_break()
                    _font(par.add_run(lines[i]["text"].strip()), min(blk["size"], 10))
                continue
            style = f"Heading {blk['heading']}" if blk["heading"] else None
            par = doc.add_paragraph(style=style)
            par.alignment = align[blk["align"]]
            pf = par.paragraph_format
            pf.space_after = Pt(6)
            if blk["left"]:
                pf.left_indent = Cm(round(blk["left"] * text_cm, 2))
            if blk["first"]:
                pf.first_line_indent = Cm(round(blk["first"] * text_cm, 2))
            prev = ""
            for k, i in enumerate(blk["lines"]):
                text = _tabbed(lines[i], blk["area"]) if not blk["reflow"] else lines[i]["text"].strip()
                if "\t" in text and not pf.tab_stops:
                    pf.tab_stops.add_tab_stop(Cm(text_cm - (blk["left"] * text_cm if blk["left"] else 0)), WD_TAB_ALIGNMENT.RIGHT)
                if k > 0:
                    if blk["reflow"]:
                        sep = _join(prev, text)
                        if sep:
                            par.add_run(sep)
                    else:
                        par.add_run().add_break()
                run = par.add_run(text)
                _font(run, blk["size"], True if blk["heading"] else None)
                if highlight_low and lines[i].get("rec_score", 1.0) < LOW_SCORE:
                    run.font.highlight_color = WD_COLOR_INDEX.YELLOW
                prev = text
        if foot:
            _write_footer(sec.footer, foot, lines, foot[0]["area"], text_cm, align)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
