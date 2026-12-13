"""Fields from OCR results: what a passport, an ID card, a form or a document says, as data.

    import anaksor
    pages = anaksor.OCR(regions=True).read("card.jpg")
    data = anaksor.fields.extract(pages)
    data["kind"]           # "passport", "id_card", "form" or "document"
    data["fields"]         # passport and ID card: surname, birth_date, document_number...

Takes what ``OCR.read`` returns (one page, or a list: a card's front and back, a long form, a
document) or the OCR API's JSON (blocks under ``results``). Tables and formulas need page
regions (``OCR(regions=True)``); the rest works without them, better with.

    kind      passport (TD3 machine-readable zone, or a passport's title and fields), id_card
              (TD1/TD2 zone, or a card's title and fields), form (much of the body is
              label: value pairs, and more pairs than table rows: an address in the footer or
              an invoice's few lines over its table don't make a form), else document
    fields    named fields of a passport or ID card (anaksor.fields.cards)
    mrz       the machine-readable zone: its fields, each check digit's verdict, ``valid``
    pairs     every label: value pair, with the section it falls in: the nearest heading
              above it, in its own column first (anaksor.fields.pairs)
    sections  headings with their level and text (anaksor.fields.outline)
    tables    rows of cell texts (anaksor.fields.tables)
    formulas  where formulas are, their number and rough reading (anaksor.fields.formulas)

Nothing here reads signatures, checkboxes or handwriting.
"""

from __future__ import annotations

from . import cards, mrz
from .common import blocks_of, rect
from .formulas import page_formulas
from .outline import located
from .pairs import page_pairs
from .tables import page_tables

__all__ = ["extract"]

FORM_PAIRS = 4
FORM_SHARE = 0.3
EDGE_ROLES = ("header", "footer", "page_number")


def _section(outline: list[dict], starts: list[tuple], p: int, box) -> str | None:
    """The title of the nearest heading above ``box`` on page ``p`` or before it, one in the
    same column first: on a page in two columns, reading order isn't top to bottom."""
    above = [k for k, s in enumerate(starts) if s[:2] <= (p, box[1])]
    column = [k for k in above if starts[k][2] < box[2] and box[0] < starts[k][3]]
    pick = column or above
    return outline[max(pick, key=lambda k: starts[k][:2])]["title"] if pick else None


def extract(pages: dict | list[dict]) -> dict:
    """``{"kind", "fields", "mrz", "pairs", "sections", "tables", "formulas"}``; see the
    module docstring."""
    if isinstance(pages, dict):
        pages = [pages]
    given = [p.get("page") for p in pages]
    numbers = given if all(given) and len(set(given)) == len(given) else list(range(1, len(pages) + 1))

    zone = None
    for page in pages:
        found = mrz.find([ln["text"] for ln in page["lines"]])
        if found:
            zone = mrz.parse(found[0], found[1])
            break

    outline, starts = located(pages, numbers)
    pairs, printed, tables, formulas, loose = [], {}, [], [], []
    body_pairs = body_lines = body_paired = 0
    for p, page in enumerate(pages):
        blocks = blocks_of(page)
        here = page_pairs(page, numbers[p])
        paired = {i for pair in here for i in pair["lines"]}
        edge = {i for b in blocks if b.get("role") in EDGE_ROLES for i in b["lines"]}
        loose += [ln["text"] for i, ln in enumerate(page["lines"]) if i not in paired]
        for pair in here:
            pair["section"] = _section(outline, starts, p, rect(page["lines"][pair["lines"][0]]["box"]))
        body_pairs += sum(1 for pair in here if pair["lines"][0] not in edge)
        body_paired += len(paired - edge)
        body_lines += len(page["lines"]) - len(edge)
        pairs += here
        for k, v in cards.printed_fields(here, [ln["text"] for ln in page["lines"]]).items():
            printed.setdefault(k, v)
        tables += page_tables(page, blocks, numbers[p])
        formulas += page_formulas(page, blocks, numbers[p])

    kind = cards.kind_of(loose, zone, printed)
    if kind is None:
        table_rows = sum(len(t["rows"]) for t in tables)
        form = body_pairs >= FORM_PAIRS and body_paired >= FORM_SHARE * body_lines and body_pairs > table_rows
        kind = "form" if form else "document"
    return {
        "kind": kind,
        "fields": cards.merge(printed, zone) if kind in ("passport", "id_card") else {},
        "mrz": zone,
        "pairs": pairs,
        "sections": outline,
        "tables": tables,
        "formulas": formulas,
    }
