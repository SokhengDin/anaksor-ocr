"""Formulas found on a page.

The layout model finds where formulas are; nothing reads them as mathematics yet, so
``latex`` is None. ``ocr_text`` is what the text recogniser made of the formula's lines, a
rough reading. A formula whose box holds no line of its own takes the line parts that lie in
it. ``number`` is the formula's equation number: a "(1)" part level with it on its right, or
a formula-number block there. A formula inside a sentence's line is ``inline``.
"""

from __future__ import annotations

import re

from .common import digits, rect, segments, v_overlap

NUMBER = re.compile(r"^\(\s*([0-9០-៩]+(?:\.[0-9០-៩]+)*[a-z]?)\s*\)$")
SAME_FORMULA = 0.7


def _inside(box, outer, slack: float) -> bool:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return outer[0] - slack <= cx <= outer[2] + slack and outer[1] - slack <= cy <= outer[3] + slack


def _area(b) -> float:
    return max(b[2] - b[0], 0) * max(b[3] - b[1], 0)


def _contained(a, b) -> float:
    inter = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    return inter / _area(a) if _area(a) else 0.0


def page_formulas(page: dict, blocks: list[dict], page_no: int = 1) -> list[dict]:
    """Every formula on a page: ``{"page", "block", "box", "number", "ocr_text", "latex", "inline"}``."""
    lines = page["lines"]
    found = [(k, rect(b["box"]), b) for k, b in enumerate(blocks) if b.get("type") == "formula"]
    found = [
        f
        for f in found
        if not any(g is not f and _area(g[1]) > _area(f[1]) and _contained(f[1], g[1]) >= SAME_FORMULA for g in found)
    ]
    number_blocks = [rect(b["box"]) + (b.get("text", ""),) for b in blocks if b.get("role") == "formula_number"]
    slack = 0.005 * max(page.get("width") or 0, page.get("height") or 0)
    out = []
    for k, box, b in found:
        idx = list(b.get("lines") or [])
        pieces = [s for i in idx for s in segments(lines[i])]
        if not idx:
            for ln in lines:
                pieces += [s for s in segments(ln) if _inside(s["box"], box, slack)]
        number = None
        side = [s for i, ln in enumerate(lines) for s in segments(ln) if NUMBER.match(s["text"]) and s["box"][0] >= box[0]]
        side += [{"text": t, "box": nb[:4]} for *nb, t in number_blocks if NUMBER.match(t.strip())]
        level = [s for s in side if v_overlap(s["box"], box) >= 0.5]
        if level:
            near = min(level, key=lambda s: abs(s["box"][0] - box[2]))
            number = digits(NUMBER.match(near["text"].strip())[1])
        text = "\n".join(
            s["text"] for s in sorted(pieces, key=lambda s: (s["box"][1], s["box"][0])) if not NUMBER.match(s["text"])
        )
        inline = any(
            not _inside(s["box"], box, slack) and not NUMBER.match(s["text"]) and s["box"][2] - s["box"][0] > box[2] - box[0]
            for i, ln in enumerate(lines)
            if i not in idx and _contained(box, rect(ln["box"])) >= 0.8
            for s in segments(ln)
        )
        out.append(
            {
                "page": page_no,
                "block": k,
                "box": [int(v) for v in box],
                "number": number,
                "ocr_text": text or b.get("ocr_text", ""),
                "latex": b.get("latex"),
                "inline": inline,
            }
        )
    return out
