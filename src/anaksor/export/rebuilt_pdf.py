"""PDF rebuilt from the OCR layout, like the Word export (``anaksor-ocr[rebuilt-pdf]``, PyMuPDF).

MuPDF lays each page out as HTML, HarfBuzz shaping the Khmer: the Word export's blocks, header
and footer (``word._blocks_layout``), every line of the page on a line of its own, tables
bordered, pictures cropped from the page image (needs "image"). Khmer is set in Noto Sans
Khmer (shipped, SIL OFL), other text in MuPDF's sans-serif. A4, one or more pages per page.

* fit: a first pass measures every line; a block, footer column or table wider than its room
  is set smaller, so no line wraps or runs off the page; a body taller than the page is set
  smaller as a whole (down to 0.7), so a page stays one page where it can;
* text: MuPDF maps shaped Khmer glyphs to the wrong characters, so the drawn text becomes
  outlines and each line's OCR text is laid over it invisibly, as in the searchable PDF.
"""

from __future__ import annotations

import html
import io

from ..models import data_path
from .word import _blocks_layout, _columns, _edges, _place, _tabbed

W, H = 595.28, 841.89
MARGIN = 70.87
EDGE = 28.0
GAP = 6.0
TAB_GAP = 12.0
CELL_PAD = 9.0
BIG = 100000.0
MIN_ZOOM = 0.7
KHMER_FONT = "fonts/NotoSansKhmer-Regular.ttf"
CSS = """
@font-face {font-family: K; src: url(NotoSansKhmer-Regular.ttf);}
@font-face {font-family: K; src: url(NotoSansKhmer-Bold.ttf); font-weight: bold;}
body {font-family: K; font-size: 12pt; margin: 0; line-height: 1.6;}
p {margin: 0; white-space: nowrap;}
.l {font-family: sans-serif;}
table {border-collapse: collapse;}
table.grid td {border: 0.5pt solid black; padding: 2pt 4pt; vertical-align: middle;}
table.plain {width: 100%;}
table.plain td {padding: 0; vertical-align: top;}
"""


def _split(text: str, khmer) -> list[tuple[str, bool]]:
    """Runs of the text: (run, True where the Khmer font lacks its characters); spaces join
    the run they are in."""
    runs: list[tuple[str, bool]] = []
    for c in text:
        latin = runs[-1][1] if c.isspace() and runs else not c.isspace() and not khmer.has_glyph(ord(c))
        if runs and runs[-1][1] == latin:
            runs[-1] = (runs[-1][0] + c, latin)
        else:
            runs.append((c, latin))
    return runs


def _archive(pymupdf):
    archive = pymupdf.Archive()
    archive.add(str(data_path("fonts")))
    return archive


def _pymupdf():
    try:
        import pymupdf
    except ImportError as e:
        raise ImportError("the rebuilt PDF needs PyMuPDF: pip install 'anaksor-ocr[rebuilt-pdf]'") from e
    return pymupdf


class _Page:
    """One input page as HTML (header, body, footer), each line a ``<p id>`` whose text,
    group and room are kept for the fit and the invisible text."""

    def __init__(self, page, pi: int, khmer, archive, scale: dict, zoom: float = 1.0):
        self.page, self.pi, self.khmer, self.archive, self.scale, self.zoom = page, pi, khmer, archive, scale, zoom
        self.texts: dict[str, str] = {}
        self.lines: dict[str, list[tuple[str, float]]] = {}
        self.groups: dict[str, dict] = {}
        self.n = 0
        self.head, self.body, self.foot = [], [], []
        self._build()

    def _size(self, group: str, size: float) -> float:
        body = self.zoom if group[0] in "bt" else 1.0
        return round(size * self.scale.get(group, 1.0) * body, 2)

    def _runs(self, text: str) -> str:
        """The text, characters the Khmer font lacks set in the sans-serif."""
        return "".join(
            f'<span class="l">{html.escape(t)}</span>' if latin else html.escape(t) for t, latin in _split(text, self.khmer)
        )

    def _p(self, text: str, group: str, line: str, style: str = "", indent: float = 0.0) -> str:
        eid = f"e{self.pi}_{self.n}"
        self.n += 1
        self.texts[eid] = text
        self.lines.setdefault(line, []).append((eid, indent))
        self.groups[group].setdefault("lines", []).append(line)
        return f'<p id="{eid}" style="{style}">{self._runs(text)}</p>'

    def _block(self, blk, group: str, room: float, out: list, align: str, size: float, bold: bool, space: bool):
        lines = self.page["lines"]
        self.groups[group] = {"room": room}
        fs = self._size(group, size)
        weight = "font-weight: bold;" if bold else ""
        left = blk.get("left", 0.0) * room
        for k, i in enumerate(blk["lines"]):
            text = _tabbed(lines[i], blk["area"]) if "area" in blk else lines[i]["text"].strip()
            line = f"{group}/{k}"
            pad = "margin-bottom: 6pt;" if space and k == len(blk["lines"]) - 1 else ""
            if "\t" in text:
                a, b = text.split("\t", 1)
                out.append(
                    f'<table class="plain" style="{pad} font-size: {fs}pt; {weight}"><tr>'
                    f'<td style="padding-left: {left:.1f}pt;">{self._p(a, group, line, indent=left)}</td>'
                    f'<td style="text-align: right;">{self._p(b, group, line)}</td></tr></table>'
                )
                continue
            ind = left + (blk.get("first", 0.0) * room if k == 0 else 0.0)
            style = f"text-align: {align}; font-size: {fs}pt; margin-left: {ind:.1f}pt; {weight} {pad}"
            out.append(self._p(text, group, line, style, ind))

    def _table(self, blk, group: str):
        self.groups[group] = {"room": W - 2 * MARGIN, "table": True}
        fs = self._size(group, blk["size"])
        rows = []
        for r, row in enumerate(blk["table"]):
            cells = []
            for c, text in enumerate(row):
                weight = "font-weight: bold;" if r == 0 else ""
                parts = [self._p(t, group, f"{group}/c{c}/{r}/{k}") for k, t in enumerate(text.split("\n")) if t]
                cells.append(f'<td style="{weight}">{"".join(parts)}</td>')
            rows.append("<tr>" + "".join(cells) + "</tr>")
        self.body.append(f'<table class="grid" style="font-size: {fs}pt; margin-bottom: 6pt;">{"".join(rows)}</table>')

    def _picture(self, rect, k: int):
        img = self.page.get("image")
        if img is None:
            return
        page_w = float(self.page["width"])
        s = img.width / page_w
        box = (
            max(0, int(rect[0] * s)),
            max(0, int(rect[1] * s)),
            min(img.width, int(rect[2] * s) + 1),
            min(img.height, int(rect[3] * s) + 1),
        )
        if box[2] - box[0] < 2 or box[3] - box[1] < 2:
            return
        buf = io.BytesIO()
        img.crop(box).convert("RGB").save(buf, "PNG")
        name = f"img{self.pi}_{k}.png"
        self.archive.add((buf.getvalue(), name))
        width = max(min((rect[2] - rect[0]) / page_w * W, W - 2 * MARGIN) * self.zoom, 20.0)
        cx = (rect[0] + rect[2]) / 2 / page_w
        align = "center" if 0.4 < cx < 0.6 else "right" if cx >= 0.6 else "left"
        self.body.append(
            f'<p style="text-align: {align}; margin-bottom: 6pt;"><img src="{name}" style="width: {width:.1f}pt;"/></p>'
        )

    def _footer(self, blks):
        lines = self.page["lines"]
        room = W - 2 * MARGIN
        cols = _columns(blks, lines)
        area = blks[0]["area"]
        aw = max(area[1] - area[0], 1.0)
        if len(cols) == 1:
            align = _place(cols[0]["x0"], cols[0]["x1"], area)
            for k, blk in enumerate(cols[0]["blocks"]):
                group = f"f{self.pi}/0/{k}"
                self._block(blk, group, room, self.foot, align, min(blk["size"], 10), False, False)
            return
        cuts = [area[0], *((a["x1"] + b["x0"]) / 2 for a, b in zip(cols, cols[1:])), area[1]]
        cells = []
        for c, (col, a, b) in enumerate(zip(cols, cuts, cuts[1:])):
            frac = (b - a) / aw
            edge = _edges(col, lines)
            html_col: list[str] = []
            for k, blk in enumerate(col["blocks"]):
                group = f"f{self.pi}/{c}/{k}"
                self._block(blk, group, frac * room, html_col, edge, min(blk["size"], 10), False, False)
            cells.append(f'<td style="width: {frac * 100:.1f}%;">{"".join(html_col)}</td>')
        self.foot.append(f'<table class="plain"><tr>{"".join(cells)}</tr></table>')

    def _build(self):
        room = W - 2 * MARGIN
        foot = []
        for k, blk in enumerate(_blocks_layout(self.page)):
            if "picture" in blk:
                self._picture(blk["picture"], k)
            elif "table" in blk:
                self._table(blk, f"t{self.pi}/{k}")
            elif blk["role"] in ("footer", "page_number"):
                foot.append(blk)
            elif blk["role"] == "header":
                self._block(blk, f"h{self.pi}/{k}", room, self.head, blk["align"], min(blk["size"], 10), False, False)
            else:
                self._block(blk, f"b{self.pi}/{k}", room, self.body, blk["align"], blk["size"], bool(blk["heading"]), True)
        if foot:
            self._footer(foot)

    def html(self, part: list) -> str:
        return "".join(part)

    def needs(self, widths: dict) -> dict:
        """Per group, the width its widest line (or its table) takes at the size it was set."""
        out = {}
        for group, g in self.groups.items():
            if g.get("table"):
                cols: dict[int, float] = {}
                for line in g.get("lines", []):
                    c = int(line.split("/")[-3][1:])
                    for eid, _ in self.lines[line]:
                        cols[c] = max(cols.get(c, 0.0), widths.get(eid, 0.0))
                out[group] = sum(w + CELL_PAD for w in cols.values())
                continue
            need = 0.0
            for line in set(g.get("lines", [])):
                els = self.lines[line]
                need = max(need, sum(widths.get(e, 0.0) for e, _ in els) + max(i for _, i in els) + TAB_GAP * (len(els) - 1))
            out[group] = need
        return out


def _story(pymupdf, text: str, archive):
    return pymupdf.Story(f"<body>{text}</body>", user_css=CSS, archive=archive)


def _put(pymupdf, story, rect, dev, seen: list):
    more, filled = story.place(rect)
    story.element_positions(lambda p: seen.append((p.id, pymupdf.Rect(p.rect))) if p.id else None)
    if dev is not None:
        story.draw(dev)
    return more, pymupdf.Rect(filled)


def _height(pymupdf, text: str, archive) -> float:
    if not text:
        return 0.0
    _, filled = _story(pymupdf, text, archive).place(pymupdf.Rect(MARGIN, 0, W - MARGIN, BIG))
    return pymupdf.Rect(filled).height


def _extents(page, seen: list) -> dict:
    """Each element's drawn text: the union of the spans inside its box."""
    spans = [
        s["bbox"]
        for b in page.get_text("dict")["blocks"]
        for line in b.get("lines", [])
        for s in line["spans"]
        if s["text"].strip()
    ]
    out = {}
    for eid, r in seen:
        inside = [s for s in spans if r.y0 - 1 <= (s[1] + s[3]) / 2 <= r.y1 + 1 and r.x0 - 1 <= (s[0] + s[2]) / 2 <= r.x1 + 1]
        if inside:
            out[eid] = (min(s[0] for s in inside), r.y0, max(s[2] for s in inside), r.y1)
    return out


def _measure(pymupdf, pages, khmer) -> dict:
    """Each group's scale so that it fits its room: 1, or smaller."""
    scale: dict[str, float] = {}
    for pi, page in enumerate(pages):
        archive = _archive(pymupdf)
        doc = _Page(page, pi, khmer, archive, {})
        buf = io.BytesIO()
        writer = pymupdf.DocumentWriter(buf)
        dev = writer.begin_page(pymupdf.Rect(0, 0, BIG, BIG))
        seen: list = []
        y = 0.0
        for part in (doc.head, doc.body, doc.foot):
            if part:
                _, filled = _put(
                    pymupdf, _story(pymupdf, doc.html(part), archive), pymupdf.Rect(MARGIN, y, BIG - MARGIN, BIG), dev, seen
                )
                y = filled.y1 + 50
        writer.end_page()
        writer.close()
        ext = _extents(pymupdf.open("pdf", buf.getvalue())[0], seen)
        widths = {eid: e[2] - e[0] for eid, e in ext.items()}
        for group, need in doc.needs(widths).items():
            room = doc.groups[group]["room"]
            if need > room > 0:
                scale[group] = max(room / need * 0.98, 0.4)
    return scale


def _invisible(pymupdf, page, text: str, rect, khmer, latin) -> None:
    """The text laid invisibly over ``rect``, stretched to its width."""
    x0, y0, x1, y1 = rect
    fs = (y1 - y0) / (khmer.ascender - khmer.descender)
    base = pymupdf.Point(x0, y0 + khmer.ascender * fs)
    tw = pymupdf.TextWriter(page.rect)
    pos = base
    for run, is_latin in _split(text, khmer):
        _, pos = tw.append(pos, run, font=latin if is_latin else khmer, fontsize=fs)
    natural = pos.x - base.x
    if natural <= 0:
        return
    tw.write_text(page, render_mode=3, morph=(base, pymupdf.Matrix((x1 - x0) / natural, 1)))


def build_rebuilt_pdf(pages, title: str = "Khmer OCR") -> bytes:
    """PDF rebuilt from the OCR layout (see the module docstring)."""
    pymupdf = _pymupdf()
    khmer = pymupdf.Font(fontfile=str(data_path(KHMER_FONT)))
    latin = pymupdf.Font("helv")
    scale = _measure(pymupdf, pages, khmer)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    placed: list[tuple[list, dict]] = []
    for pi, page in enumerate(pages):
        archive = _archive(pymupdf)
        zoom = 1.0
        for _ in range(3):
            doc = _Page(page, pi, khmer, archive, scale, zoom)
            hh, fh = _height(pymupdf, doc.html(doc.head), archive), _height(pymupdf, doc.html(doc.foot), archive)
            top = max(MARGIN, EDGE + hh + GAP) if hh else MARGIN
            bottom = min(H - MARGIN, H - EDGE - fh - GAP) if fh else H - MARGIN
            need = _height(pymupdf, doc.html(doc.body), archive)
            if need <= bottom - top or zoom <= MIN_ZOOM:
                break
            zoom = max(zoom * (bottom - top) / need * 0.98, MIN_ZOOM)
        body = _story(pymupdf, doc.html(doc.body), archive)
        more = True
        while more:
            dev = writer.begin_page(pymupdf.Rect(0, 0, W, H))
            seen: list = []
            if hh:
                _put(
                    pymupdf,
                    _story(pymupdf, doc.html(doc.head), archive),
                    pymupdf.Rect(MARGIN, EDGE, W - MARGIN, EDGE + hh + 1),
                    dev,
                    seen,
                )
            more, _ = _put(pymupdf, body, pymupdf.Rect(MARGIN, top, W - MARGIN, bottom), dev, seen)
            if fh:
                _put(
                    pymupdf,
                    _story(pymupdf, doc.html(doc.foot), archive),
                    pymupdf.Rect(MARGIN, H - EDGE - fh - 1, W - MARGIN, H - EDGE),
                    dev,
                    seen,
                )
            writer.end_page()
            placed.append((seen, doc.texts))
    writer.close()
    drawn = pymupdf.open("pdf", buf.getvalue())
    out = pymupdf.open()
    for page, (seen, texts) in zip(drawn, placed):
        ext = _extents(page, seen)
        svg = pymupdf.open("svg", page.get_svg_image(text_as_path=True).encode())
        out.insert_pdf(pymupdf.open("pdf", svg.convert_to_pdf()))
        target = out[-1]
        for eid, rect in ext.items():
            if texts.get(eid, "").strip():
                _invisible(pymupdf, target, texts[eid], rect, khmer, latin)
    out.set_metadata({"title": title, "producer": "anaksor-ocr"})
    out.subset_fonts()
    return out.tobytes(garbage=3, deflate=True)
