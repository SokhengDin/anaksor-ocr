"""What the field readers share: digits, dates, and line parts with their boxes."""

from __future__ import annotations

import datetime as dt
import re

KHMER_DIGITS = str.maketrans("០១២៣៤៥៦៧៨៩", "0123456789")
MONTHS = {
    **{m: i + 1 for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"))},
    **{
        m: i + 1
        for i, m in enumerate(("មករា", "កុម្ភៈ", "មីនា", "មេសា", "ឧសភា", "មិថុនា", "កក្កដា", "សីហា", "កញ្ញា", "តុលា", "វិច្ឆិកា", "ធ្នូ"))
    },
}
_NUMERIC_DATE = re.compile(r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})")
_WORD_DATE = re.compile(r"(\d{1,2})\s+([^\s\d]+)\s+(\d{4})")
NO_OBJECT = ("table", "figure", "seal", "formula")


def digits(s: str) -> str:
    """Khmer digits as ASCII ones."""
    return s.translate(KHMER_DIGITS)


def is_khmer(s: str) -> bool:
    return any("ក" <= c <= "៿" for c in s)


def dates(s: str) -> list[str]:
    """Every day-month-year date in ``s``, as ISO dates: 15.01.1990, 15/01/1990,
    15 JAN 1990, ១៥ មករា ១៩៩០."""
    s = digits(s)
    found = []
    for m in _NUMERIC_DATE.finditer(s):
        found.append((m.start(), int(m[1]), int(m[2]), int(m[3])))
    for m in _WORD_DATE.finditer(s):
        month = MONTHS.get(m[2].upper()[:3]) or MONTHS.get(m[2])
        if month:
            found.append((m.start(), int(m[1]), month, int(m[3])))
    out = []
    for _, d, mth, y in sorted(found):
        try:
            out.append(dt.date(y, mth, d).isoformat())
        except ValueError:
            continue
    return out


def rect(pts) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def segments(line: dict) -> list[dict]:
    """A line's parts, each with its own box: ``{"text", "box": (x0, y0, x1, y1)}``. A line
    whose parts don't match its quads is one segment."""
    parts, quads = line.get("parts") or [], line.get("quads") or []
    if len(parts) > 1 and len(parts) == len(quads):
        return [{"text": t.strip(), "box": rect(q)} for t, q in zip(parts, quads) if t.strip()]
    return [{"text": line["text"].strip(), "box": rect(line["box"])}]


def v_overlap(a, b) -> float:
    """How much two boxes share vertically, as a fraction of the lower one's height."""
    inter = min(a[3], b[3]) - max(a[1], b[1])
    return max(inter, 0.0) / max(min(a[3] - a[1], b[3] - b[1]), 1.0)


def blocks_of(page: dict) -> list[dict]:
    """The page's blocks under either name: ``blocks`` (the package) or ``results`` (the API)."""
    return page.get("blocks") if page.get("blocks") is not None else page.get("results", [])


def text_lines(page: dict) -> list[int]:
    """Indices of lines that sit in text blocks (not in a table, figure, stamp or formula),
    in reading order."""
    out = []
    for b in blocks_of(page):
        if b.get("type") not in NO_OBJECT:
            out.extend(b["lines"])
    return out
