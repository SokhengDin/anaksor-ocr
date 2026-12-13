"""Label and value pairs, as forms, cards and passports print them.

    label: value          ``:``, ``៖`` or ``ៈ`` after the label (a ``:`` between digits, as in a
                          time "៧:៣០", is none); a part of the line that ends in one takes
                          the line's next parts as its value
    label ...... value    a run of dots or underscores between them
    label        value    the value far to the right: another part of the line, or another
                          line at the same height (a dotted leader the recogniser doesn't read)
    A: x   B: y   C: z    several labels on one line, split at each label
    label: value          a value that wraps: the next line of the block, in the same script,
           ...more        with no label of its own, joins it

A label is short (a few words, no full stop, no "="); an empty value counts only for a one-word
label ("លេខគណនីចាស់:"), so a sentence ending in a colon isn't taken for one. A heading (a title
block, or a line that reads like one: "ក. ...", "ផ្នែកទី២ ...") is neither a bare label nor a value.
"""

from __future__ import annotations

import re

from .common import blocks_of, is_khmer, segments, v_overlap
from .outline import heading_rank

SEPARATOR = re.compile(r"\s*(?:(?<![0-9០-៩]):(?!//|[0-9០-៩])|[៖ៈ]|\.{3,}|…+|_{3,})\s*")
ENDS_IN_SEPARATOR = re.compile(r"(?:" + SEPARATOR.pattern + r")$")
LEADERS = re.compile(r"^[\s.…_\-]*$")
MAX_LABEL_WORDS = 5
MAX_LABEL_CHARS = 48
HEADING_ROLES = ("title", "doc_title")


def _is_label(s: str, empty_value: bool = False) -> bool:
    s = s.strip()
    if not s or "។" in s or "=" in s or len(s) > MAX_LABEL_CHARS or s[0].isdigit():
        return False
    words = len(s.split())
    return words == 1 if empty_value else words <= MAX_LABEL_WORDS


def _value(s: str) -> str:
    s = s.strip()
    return "" if LEADERS.match(s) else s.strip(" .…_")


def split_pairs(text: str) -> list[tuple[str, str]]:
    """``label: value`` pairs in one piece of text; several when it holds several labels
    (the label before each separator is the last word before it, or the last three when they
    read "Khmer / English")."""
    pieces = SEPARATOR.split(text)
    if len(pieces) < 2:
        return []
    out = []
    label = pieces[0]
    for k, piece in enumerate(pieces[1:], start=1):
        last = k == len(pieces) - 1
        value, nxt = piece, ""
        if not last:
            words = piece.split()
            cut = 3 if len(words) >= 3 and words[-2] == "/" else 1
            value, nxt = " ".join(words[:-cut]), " ".join(words[-cut:])
        value = _value(value)
        if not _is_label(label, empty_value=not value):
            return out
        out.append((label.strip(), value))
        label = nxt
    return out


def _line_pairs(line: dict, heading: bool) -> list[tuple[str, str]]:
    segs = segments(line)
    found, k = [], 0
    while k < len(segs):
        text = segs[k]["text"]
        k += 1
        if ENDS_IN_SEPARATOR.search(text):
            while k < len(segs) and not SEPARATOR.search(segs[k]["text"]):
                text += " " + segs[k]["text"]
                k += 1
        found += split_pairs(text)
    if not found and len(segs) >= 2 and not heading and _is_label(segs[0]["text"]):
        found = [(segs[0]["text"], " ".join(s["text"] for s in segs[1:]))]
    return found


def _bare_label(line: dict, heading: bool) -> bool:
    text = line["text"].strip()
    return not heading and len(segments(line)) == 1 and _is_label(text) and len(text.split()) <= 3


def page_pairs(page: dict, page_no: int = 1) -> list[dict]:
    """Every pair on a page: ``{"label", "value", "page", "lines"}`` in reading order."""
    lines = page["lines"]
    order, heading, block_of = [], {}, {}
    for k, b in enumerate(blocks_of(page)):
        if b.get("type") in ("table", "figure", "seal", "formula"):
            continue
        for i in b["lines"]:
            order.append(i)
            heading[i] = b.get("role") in HEADING_ROLES or heading_rank(lines[i]["text"].strip()) is not None
            block_of[i] = k
    found = {i: _line_pairs(lines[i], heading[i]) for i in order}

    partner: dict[int, int] = {}
    taken: set[int] = set()
    for i in order:
        if i in taken:
            continue
        empty = found[i] and not found[i][-1][1]
        if not (empty or not found[i] and _bare_label(lines[i], heading[i])):
            continue
        own = segments(lines[i])[-1]["box"]
        best = None
        for j in order:
            if j == i or j in taken or j in partner or found[j] or heading[j]:
                continue
            box = segments(lines[j])[0]["box"]
            if box[0] > own[2] and v_overlap(box, own) >= 0.5 and (best is None or box[0] < best[1]):
                best = (j, box[0])
        if best is not None:
            partner[i] = best[0]
            taken.add(best[0])

    out: list[dict] = []
    for pos, i in enumerate(order):
        if i in taken:
            continue
        text = lines[i]["text"].strip()
        if found[i] or i in partner:
            pairs = found[i] or [(text, "")]
            for label, value in pairs:
                out.append({"label": label, "value": value, "page": page_no, "lines": [i]})
            if i in partner:
                out[-1]["value"] = lines[partner[i]]["text"].strip()
                out[-1]["lines"].append(partner[i])
            continue
        prev = out[-1] if out else None
        if (
            prev
            and prev["value"]
            and pos > 0
            and prev["lines"][-1] == order[pos - 1]
            and block_of[order[pos - 1]] == block_of[i]
            and not heading[i]
            and is_khmer(prev["value"]) == is_khmer(text)
        ):
            prev["value"] += " " + text
            prev["lines"].append(i)
    return out
