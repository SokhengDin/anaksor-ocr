"""Table rows and cells.

A table block (``OCR(regions=True)``) holds its lines' text; the recogniser reads one row of a
table as one line with a part per cell, each part with its own box. Cells are those parts,
taken on a straightened table when the page is turned (by the median slope of the parts):

    rows     parts whose heights overlap, chained, so a two-line header cell or a cell set
             in the middle of a taller row stays in its row
    columns  the x-spans of the narrower parts merged where they overlap or nearly touch (a
             gap under 0.8 of the text height: a centred header over left-aligned numbers);
             each part goes to the column it overlaps most (spanning several: the first)
    wrapped  a row with no first cell, whose parts all fall in columns the row above fills
             and which touches that row (a gap under 0.25 of the text height), is that row's
             cells running on to a second line, and joins it
    cell     the parts of one row and column, top to bottom, one per line

A result that carries the table's structure as HTML (the OCR API's ``tables``) is read from
that instead.
"""

from __future__ import annotations

import math
import statistics
from html.parser import HTMLParser

from .common import rect, segments, v_overlap

ROW_OVERLAP = 0.3
WIDE = 0.6
COLUMN_GAP = 0.8
WRAP_GAP = 0.25
MIN_EDGE = 20
MIN_TILT = math.radians(0.2)


def _rows(segs: list[dict]) -> list[list[dict]]:
    rows: list[tuple[list[float], list[dict]]] = []
    for s in sorted(segs, key=lambda s: (s["box"][1], s["box"][0])):
        b = s["box"]
        if rows and v_overlap(b, (0, rows[-1][0][0], 0, rows[-1][0][1])) >= ROW_OVERLAP:
            span, members = rows[-1]
            span[0], span[1] = min(span[0], b[1]), max(span[1], b[3])
            members.append(s)
        else:
            rows.append(([b[1], b[3]], [s]))
    return [m for _, m in rows]


def _columns(segs: list[dict], width: float) -> list[list[float]]:
    spans = sorted([s["box"][0], s["box"][2]] for s in segs if s["box"][2] - s["box"][0] <= WIDE * width)
    gap = COLUMN_GAP * statistics.median(s["box"][3] - s["box"][1] for s in segs)
    cols: list[list[float]] = []
    for x0, x1 in spans:
        if cols and x0 <= cols[-1][1] + gap:
            cols[-1][1] = max(cols[-1][1], x1)
        else:
            cols.append([x0, x1])
    return cols


def _column_of(box, cols) -> int:
    overlaps = [min(box[2], c[1]) - max(box[0], c[0]) for c in cols]
    best = max(range(len(cols)), key=lambda k: overlaps[k])
    if overlaps[best] > 0:
        return best
    centre = (box[0] + box[2]) / 2
    return min(range(len(cols)), key=lambda k: abs(centre - (cols[k][0] + cols[k][1]) / 2))


def _join_wrapped(rows: list[list[dict]], cols, height: float) -> list[list[dict]]:
    out: list[list[dict]] = []
    for row in rows:
        if out:
            prev = out[-1]
            mine = {_column_of(s["box"], cols) for s in row}
            above = {_column_of(s["box"], cols) for s in prev}
            gap = min(s["box"][1] for s in row) - max(s["box"][3] for s in prev)
            if 0 in above and 0 not in mine and mine < above and gap < WRAP_GAP * height:
                prev.extend(row)
                continue
        out.append(list(row))
    return out


def _tilt(lines: list[dict], idx: list[int]) -> float:
    """The table's tilt in radians: the median slope of its parts' top edges."""
    angles = [
        math.atan2(q[1][1] - q[0][1], q[1][0] - q[0][0])
        for i in idx
        for q in (lines[i].get("quads") or [lines[i]["box"]])
        if q[1][0] - q[0][0] > MIN_EDGE
    ]
    return statistics.median(angles) if angles else 0.0


def _straight(line: dict, angle: float) -> dict:
    """The line turned back by ``angle`` (its box and quads)."""
    c, s = math.cos(angle), math.sin(angle)

    def turn(pts):
        return [[x * c + y * s, -x * s + y * c] for x, y in pts]

    return {**line, "box": turn(line["box"]), "quads": [turn(q) for q in line.get("quads") or []]}


def rows_from_lines(lines: list[dict], idx: list[int]) -> list[list[str]]:
    """A table's rows of cell texts from its lines, straightened first when the page is
    turned."""
    angle = _tilt(lines, idx)
    if abs(angle) > MIN_TILT:
        lines = {i: _straight(lines[i], angle) for i in idx}
    segs = [s for i in idx for s in segments(lines[i])]
    if not segs:
        return []
    x0 = min(s["box"][0] for s in segs)
    x1 = max(s["box"][2] for s in segs)
    cols = _columns(segs, max(x1 - x0, 1.0)) or [[x0, x1]]
    height = statistics.median(s["box"][3] - s["box"][1] for s in segs)
    out = []
    for row in _join_wrapped(_rows(segs), cols, height):
        cells: list[list[dict]] = [[] for _ in cols]
        for s in row:
            cells[_column_of(s["box"], cols)].append(s)
        out.append(["\n".join(s["text"] for s in sorted(c, key=lambda s: s["box"][1])) for c in cells])
    return out


class _HTMLTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows: list[list[str]] = []
        self._cell: list[str] | None = None
        self._span = 1

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self._cell = []
            self._span = int(dict(attrs).get("colspan") or 1)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append(" ".join("".join(self._cell).split()))
            self.rows[-1].extend([""] * (self._span - 1))
            self._cell = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def rows_from_html(html: str) -> list[list[str]]:
    """Rows of cell texts from a table's HTML; a cell spanning n columns is followed by n-1
    empty ones."""
    p = _HTMLTable()
    p.feed(html)
    return [r for r in p.rows if r]


def _iou(a, b) -> float:
    inter = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def page_tables(page: dict, blocks: list[dict], page_no: int = 1) -> list[dict]:
    """Every table block on a page: ``{"page", "block", "box", "rows"}``."""
    html = [(t["box"], t["html"]) for t in page.get("tables") or [] if t.get("html")]
    out = []
    for k, b in enumerate(blocks):
        if b.get("type") != "table":
            continue
        box = rect(b["box"])
        match = max(html, key=lambda t: _iou(box, t[0]), default=None)
        if match is not None and _iou(box, match[0]) > 0.5:
            rows = rows_from_html(match[1])
        else:
            rows = rows_from_lines(page["lines"], b["lines"])
        out.append({"page": page_no, "block": k, "box": [int(v) for v in box], "rows": rows})
    return out
