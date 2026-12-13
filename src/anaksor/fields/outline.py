"""Headings and sections of a document over all its pages.

A heading is a block the layout model calls a title (``doc_title``, ``title``), or a short
line, with no full stop, that starts like one: "ក្បាលទី", "ជំពូកទី", "ផ្នែកទី", "មាត្រា",
"ប្រការ", "Chapter", "Part", "Section", "Article", a letter such as "ក." or "A.", or a number
with a dot such as "1." or "2.3" (a bare number, as in a date "១២ មេសា" or a phone number, is
none). Levels follow that order (Khmer laws: ក្បាល > ជំពូក > ផ្នែក > មាត្រា), then letters,
then numbers by their depth; only the levels a document uses are counted, from 1; the
document's title is level 0 (with no ``doc_title``, the first title without a number). A
heading that is only a number ("ជំពូកទី ១") takes the title right under it as its name. A block
whose first line is a heading gives the rest of its lines to that heading's section.

Running heads and feet, the same text at the same height near the top or bottom of several
pages, are left out, as are headers, footers and page numbers. Each section holds the text up
to the next heading.
"""

from __future__ import annotations

import re

from .common import blocks_of, digits, rect

RANKS = (
    (re.compile(r"^(ក្បាល\s*ទី|ភាគ\s*ទី|Part\b|PART\b|Title\b|TITLE\b)"), 1),
    (re.compile(r"^(ជំពូក\s*ទី|Chapter\b|CHAPTER\b)"), 2),
    (re.compile(r"^(ផ្នែក\s*ទី|Section\b|SECTION\b)"), 3),
    (re.compile(r"^(មាត្រា|ប្រការ|Article\b|ARTICLE\b)"), 4),
)
NUMBERED = re.compile(r"^(\d{1,2}\.(?:\d{1,2}\.)*\d{0,2})\s+\S")
LETTERED = re.compile(r"^(?:[ក-អ][.)]\s*|[A-Z][.)]\s+)\S")
LETTERED_RANK = 9
BARE = re.compile(r"^(ក្បាល|ភាគ|ជំពូក|ផ្នែក|មាត្រា|ប្រការ)\s*ទី?\s*[0-9០-៩]+\s*$|^(Part|Chapter|Section|Article)\s+\w+\s*$", re.I)
EDGE_ROLES = ("header", "footer", "page_number")
MAX_HEADING = 80
RUNNING_Y = 0.03
RUNNING_BAND = 0.15
UNNAMED = 5


def _rank(text: str) -> int | None:
    for pattern, rank in RANKS:
        if pattern.match(text):
            return rank
    if LETTERED.match(text):
        return LETTERED_RANK
    m = NUMBERED.match(digits(text))
    if m:
        return 10 + m[1].rstrip(".").count(".")
    return None


def heading_rank(text: str) -> int | None:
    """The rank of a line that reads like a heading, else None."""
    return _rank(text) if len(text) <= MAX_HEADING and not text.endswith(("។", ".")) else None


def _key(text: str) -> str:
    return re.sub(r"\s+", "", digits(text))


def running(pages: list[dict]) -> set[tuple[int, int]]:
    """(page, line) of running heads and feet: text in the top or bottom band of the page, seen
    at about the same height on two pages or more."""
    if len(pages) < 2:
        return set()
    seen: dict[str, list[tuple[int, int, float]]] = {}
    for p, page in enumerate(pages):
        h = float(page.get("height") or 1)
        for i, ln in enumerate(page["lines"]):
            y = rect(ln["box"])[1] / h
            if y <= RUNNING_BAND or y >= 1 - RUNNING_BAND:
                seen.setdefault(_key(ln["text"]), []).append((p, i, y))
    out = set()
    for hits in seen.values():
        for p, i, y in hits:
            if any(q != p and abs(y - y2) <= RUNNING_Y for q, _, y2 in hits):
                out.add((p, i))
    return out


def sections(pages: list[dict], page_numbers: list[int] | None = None) -> list[dict]:
    """``[{"title", "level", "page", "text"}]`` in reading order; text before the first heading
    is a section with no title."""
    return located(pages, page_numbers)[0]


def located(pages: list[dict], page_numbers: list[int] | None = None) -> tuple[list[dict], list[tuple[int, float, float, float]]]:
    """The sections, and where each starts: (page index, top, left and right of its heading)."""
    skip = running(pages)
    found: list[dict] = []
    current = {"title": None, "rank": None, "page": (page_numbers or [1])[0], "text": [], "at": (0, -1.0, 0.0, float("inf"))}
    for p, page in enumerate(pages):
        page_no = page_numbers[p] if page_numbers else p + 1
        for b in blocks_of(page):
            if b.get("role") in EDGE_ROLES or b.get("type", "text") != "text":
                continue
            idx = [i for i in b["lines"] if (p, i) not in skip]
            if not idx:
                continue
            texts = [page["lines"][i]["text"].strip() for i in idx]
            role = b.get("role")
            rank = heading_rank(texts[0])
            if rank is not None:
                n = 2 if BARE.match(texts[0]) and len(texts) > 1 else 1
            elif role in ("doc_title", "title") and len(" ".join(texts)) <= MAX_HEADING:
                n = len(texts)
                if role == "doc_title":
                    rank = 0
                elif current["title"] and BARE.match(current["title"]) and not current["text"]:
                    current["title"] += " " + " ".join(texts)
                    continue
                else:
                    rank = UNNAMED
            else:
                current["text"].append("\n".join(texts))
                continue
            if current["title"] is not None or current["text"]:
                found.append(current)
            rest = ["\n".join(texts[n:])] if texts[n:] else []
            x0, top, x1, _ = rect(page["lines"][idx[0]]["box"])
            current = {"title": " ".join(texts[:n]), "rank": rank, "page": page_no, "text": rest, "at": (p, top, x0, x1)}
    if current["title"] is not None or current["text"]:
        found.append(current)
    titled = [s for s in found if s["title"] is not None]
    if titled and titled[0]["rank"] == UNNAMED and all(s["rank"] != 0 for s in titled):
        titled[0]["rank"] = 0
    ranks = sorted({s["rank"] for s in found if s["rank"]})
    level = {r: k + 1 for k, r in enumerate(ranks)}
    out = [
        {
            "title": s["title"],
            "level": 0 if s["rank"] == 0 else level.get(s["rank"]),
            "page": s["page"],
            "text": "\n\n".join(s["text"]),
        }
        for s in found
    ]
    return out, [s["at"] for s in found]
