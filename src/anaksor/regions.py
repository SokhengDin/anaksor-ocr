"""Page regions: the layout model's boxes route an OCR result's blocks (``OCR(regions=True)``).

    regions = LayoutDetector()(image)                     # [{label, score, box}]
    merge_regions(result, regions, width, height)         # roles and object blocks, in place

Text regions (header, footer, titles, footnotes, page numbers, captions) keep their lines
and give the block a ``role``. Object regions become blocks of their own:

    figure   image / chart          kind: "logo" | "image" | "chart"
    seal     round or square stamp  round ones are read again from their unwrapped ring (read_seal)
    formula  display formula        latex is None (no formula model); ocr_text keeps the
                                    recogniser's reading, the page text leaves it out
    table    table                  its lines' text, no structure (no html)

A line belongs to the smallest region holding its centre; a block splits where its lines
change region. A footnote level with the footer or below it is footer, and so is body text
set apart at the foot of a portrait page (footer_by_position). No torch here: only the boxes
are used.
"""

from __future__ import annotations

import cv2
import numpy as np

TEXT_ROLES = {
    "text": "text",
    "abstract": "text",
    "content": "text",
    "reference": "text",
    "reference_content": "text",
    "aside_text": "text",
    "algorithm": "text",
    "paragraph_title": "title",
    "doc_title": "doc_title",
    "header": "header",
    "footer": "footer",
    "footnote": "footnote",
    "number": "page_number",
    "figure_title": "caption",
    "formula_number": "formula_number",
}

OBJECT_TYPES = {
    "image": "figure",
    "chart": "figure",
    "seal": "seal",
    "formula": "formula",
    "table": "table",
}

MIN_SCORE = {"formula": 0.6}
DEFAULT_MIN_SCORE = 0.5

LOGO_MAX_AREA = 0.06
LOGO_TOP_BAND = 0.22


def _rect(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


def _poly(r):
    return [[int(r[0]), int(r[1])], [int(r[2]), int(r[1])], [int(r[2]), int(r[3])], [int(r[0]), int(r[3])]]


def _area(r):
    return max(r[2] - r[0], 0.0) * max(r[3] - r[1], 0.0)


def figure_kind(region: dict, width: int, height: int) -> str:
    """chart, logo (at most 6% of the page, centre in its top 22%) or image."""
    if region["label"] == "chart":
        return "chart"
    b = region["box"]
    small = _area(b) <= LOGO_MAX_AREA * width * height
    top = (b[1] + b[3]) / 2 <= LOGO_TOP_BAND * height
    return "logo" if small and top else "image"


def usable_regions(regions: list[dict]) -> list[dict]:
    """Regions with a known label, at or above their score floor (formula 0.6, others 0.5)."""
    return [
        r
        for r in regions
        if (r["label"] in TEXT_ROLES or r["label"] in OBJECT_TYPES) and r["score"] >= MIN_SCORE.get(r["label"], DEFAULT_MIN_SCORE)
    ]


def line_owners(lines: list[dict], regions: list[dict], margin: float = 0.0) -> list[int | None]:
    """Index of the smallest region holding each line's centre (None: no region)."""
    owners = []
    for ln in lines:
        r = _rect(ln["box"])
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        best, best_area = None, None
        for k, reg in enumerate(regions):
            b = reg["box"]
            if b[0] - margin <= cx <= b[2] + margin and b[1] - margin <= cy <= b[3] + margin:
                a = _area(b)
                if best is None or a < best_area:
                    best, best_area = k, a
        owners.append(best)
    return owners


def _scores(idx: list[int], lines: list[dict]) -> dict:
    lens = [max(len(lines[i]["text"]), 1) for i in idx]
    out = {}
    if all("rec_score" in lines[i] for i in idx):
        out["rec_score"] = round(float(np.average([lines[i]["rec_score"] for i in idx], weights=lens)), 3)
    if all("det_score" in lines[i] for i in idx):
        out["det_score"] = round(float(np.mean([lines[i]["det_score"] for i in idx])), 3)
    return out


def _text_block(base: dict, idx: list[int], lines: list[dict], role: str) -> dict:
    if idx == base.get("lines"):
        return {**base, "type": "text", "role": role}
    r = [
        min(_rect(lines[i]["box"])[0] for i in idx),
        min(_rect(lines[i]["box"])[1] for i in idx),
        max(_rect(lines[i]["box"])[2] for i in idx),
        max(_rect(lines[i]["box"])[3] for i in idx),
    ]
    out = {k: v for k, v in base.items() if k not in ("rec_score", "det_score")}
    out.update(
        {
            "type": "text",
            "role": role,
            "box": _poly(r),
            "boxes": [q for i in idx for q in lines[i]["quads"]],
            "text": "\n".join(lines[i]["text"] for i in idx),
            "lines": idx,
        }
    )
    out.update(_scores(idx, lines))
    return out


def _object_block(reg: dict, width: int, height: int) -> dict:
    typ = OBJECT_TYPES[reg["label"]]
    blk = {
        "type": typ,
        "box": _poly([int(v) for v in reg["box"]]),
        "boxes": [],
        "text": "",
        "lines": [],
        "score": round(float(reg["score"]), 3),
    }
    if typ == "figure":
        blk["kind"] = figure_kind(reg, width, height)
    if typ == "formula":
        blk["latex"] = None
        blk["ocr_text"] = ""
    return blk


def _top(blk) -> float:
    return min(p[1] for p in blk["box"])


def _left(blk) -> float:
    return min(p[0] for p in blk["box"])


def _bottom(blk) -> float:
    return max(p[1] for p in blk["box"])


FOOTER_SLACK = 0.01
FOOTER_BAND = 0.15
FOOTER_GAP = 0.05
PORTRAIT = 1.2
EDGE_ROLES = ("header", "footer", "page_number", "footnote")


def footer_by_position(blocks: list[dict], width: int, height: int) -> None:
    """Text the layout model left as body at the foot of a portrait page is footer: it starts in
    the page's bottom 15%, no body text or table is level with it or below it, and it stands at
    least 5% of the page below the body (a letterhead's address, a phone number). Cards and
    landscape pages are left alone."""
    if height < PORTRAIT * width:
        return
    low = [b for b in blocks if b.get("role") == "text" and _top(b) >= (1 - FOOTER_BAND) * height]
    if not low:
        return
    first = min(_top(b) for b in low)
    body = [
        b
        for b in blocks
        if all(b is not c for c in low)
        and (b.get("type") == "table" or b.get("type", "text") == "text" and b.get("role") not in EDGE_ROLES)
    ]
    if any(_bottom(b) > first for b in body):
        return
    if first - max((_bottom(b) for b in body), default=0.0) < FOOTER_GAP * height:
        return
    for b in low:
        b["role"] = "footer"


def footnotes_in_footer(blocks: list[dict], height: int) -> None:
    """A footnote that starts at or below the top of the page's footer is part of that footer:
    the layout model can call one column of a two-column footer a footnote. Footnotes above
    the footer stay footnotes."""
    tops = [_top(b) for b in blocks if b.get("role") == "footer"]
    if not tops:
        return
    floor = min(tops) - FOOTER_SLACK * height
    for b in blocks:
        if b.get("role") == "footnote" and _top(b) >= floor:
            b["role"] = "footer"


def merge_regions(res: dict, regions: list[dict], width: int, height: int) -> dict:
    """Give text blocks their role and add object blocks (figure, seal, formula, table), in
    reading order. ``res`` is an OCR result; changed in place. Every line stays in
    ``res["lines"]``, pointing at its new block."""
    regions = usable_regions(regions)
    if not regions:
        for blk in res["blocks"]:
            blk["type"] = "text"
            blk["role"] = "text"
        res["text"] = page_text(res["blocks"])
        return res

    lines = res["lines"]
    owners = line_owners(lines, regions, 0.005 * min(width, height))
    objects: dict[int, dict] = {}
    out: list[dict] = []

    for blk in res["blocks"]:
        runs: list[tuple[int | None, list[int]]] = []
        for i in blk["lines"]:
            o = owners[i]
            if runs and runs[-1][0] == o:
                runs[-1][1].append(i)
            else:
                runs.append((o, [i]))
        for o, idx in runs:
            reg = regions[o] if o is not None else None
            if reg is not None and reg["label"] in OBJECT_TYPES:
                if o not in objects:
                    objects[o] = _object_block(reg, width, height)
                    out.append(objects[o])
                objects[o]["lines"].extend(idx)
                continue
            role = TEXT_ROLES[reg["label"]] if reg is not None else "text"
            out.append(_text_block(blk, idx, lines, role))

    for k, reg in enumerate(regions):
        if reg["label"] not in OBJECT_TYPES or k in objects:
            continue
        ob = _object_block(reg, width, height)
        pos = next(
            (
                j
                for j, b in enumerate(out)
                if _top(b) > _top(ob) + 1e-6 or (abs(_top(b) - _top(ob)) < 1e-6 and _left(b) > _left(ob))
            ),
            len(out),
        )
        out.insert(pos, ob)
        objects[k] = ob

    footer_by_position(out, width, height)
    footnotes_in_footer(out, height)
    for blk in out:
        text = "\n".join(lines[i]["text"] for i in blk["lines"])
        if blk["type"] in ("figure", "seal"):
            blk["text"] = text
        elif blk["type"] == "formula":
            blk["ocr_text"] = text
        elif blk["type"] == "table":
            blk["text"] = text
            blk["boxes"] = [q for i in blk["lines"] for q in lines[i]["quads"]]
            if blk["lines"]:
                blk.update(_scores(blk["lines"], lines))
    for b, blk in enumerate(out):
        for i in blk["lines"]:
            lines[i]["block"] = b
    res["blocks"] = out
    res["text"] = page_text(out)
    return res


def page_text(blocks: list[dict]) -> str:
    """Text of a page: every block's text in order; a formula gives its LaTeX when read, else nothing."""
    parts = []
    for b in blocks:
        t = (b.get("latex") or "") if b.get("type") == "formula" else b.get("text", "")
        if t:
            parts.append(t)
    return "\n\n".join(parts)


def is_round(crop: np.ndarray, max_aspect: float = 1.3) -> bool:
    """About as wide as tall: a round stamp. Long rectangular stamps are read as they are."""
    h, w = crop.shape[:2]
    return max(h, w) <= max_aspect * min(h, w)


def unwrap_seal(crop: np.ndarray, inner: float = 0.5, outer: float = 0.98, start_deg: float = 90.0) -> np.ndarray:
    """Round stamp -> horizontal strip of its ring text, upright, left to right.

    warpPolar gives rows = angle (clockwise from 3 o'clock, y down) and columns = radius. Ring
    text reads clockwise with its top outward, so the strip is that image transposed (angle ->
    x) and flipped (outer radius -> top), cut at ``start_deg`` (90 = 6 o'clock)."""
    h, w = crop.shape[:2]
    r = min(h, w) / 2.0
    circ = max(int(round(2 * np.pi * r)), 8)
    polar = cv2.warpPolar(crop, (int(round(r)), circ), (w / 2.0, h / 2.0), r, cv2.WARP_POLAR_LINEAR + cv2.INTER_LINEAR)
    polar = np.roll(polar, -int(round(circ * start_deg / 360.0)), axis=0)
    band = polar[:, int(inner * r) : max(int(outer * r), int(inner * r) + 1)]
    return np.ascontiguousarray(band.transpose(1, 0, 2)[::-1])


def read_seal(block: dict, page: np.ndarray, read, min_score: float = 0.6) -> dict:
    """Read a round stamp again from its unwrapped ring (``read``: image -> OCR result). Sets
    ring_text / ring_score, and text when the ring reads longer than the straight lines found."""
    r = _rect(block["box"])
    x0, y0 = max(int(r[0]), 0), max(int(r[1]), 0)
    x1, y1 = min(int(r[2]), page.shape[1]), min(int(r[3]), page.shape[0])
    if x1 - x0 < 24 or y1 - y0 < 24:
        return block
    crop = np.ascontiguousarray(page[y0:y1, x0:x1])
    if not is_round(crop):
        return block
    out = read(unwrap_seal(crop))
    lines = [ln for ln in out.get("lines", []) if ln.get("text", "").strip()]
    if not lines:
        return block
    score = float(np.mean([ln.get("rec_score", 0.0) for ln in lines]))
    if score < min_score:
        return block
    block["ring_text"] = " ".join(ln["text"] for ln in lines)
    block["ring_score"] = round(score, 3)
    if not block.get("text") or len(block["ring_text"]) > len(block["text"]):
        block["text"] = block["ring_text"]
    return block
