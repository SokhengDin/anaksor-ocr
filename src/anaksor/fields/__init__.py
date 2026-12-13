"""Fields from OCR results: what a passport, an ID card, a form or a document says, as data.

    import anaksor
    pages = anaksor.OCR(regions=True).read("card.jpg")
    data = anaksor.fields.extract(pages)
    data["kind"]           # "passport", "id_card", "form" or "document"
    data["fields"]         # passport and ID card: surname, birth_date, document_number...

Takes what ``OCR.read`` returns (one page, or a list: a card's front and back, a long form, a
document) or the OCR API's JSON (blocks under ``results``). Tables and formulas need page
regions (``OCR(regions=True)``); the rest works without them, better with.

    schema    1; a key's meaning changes only with a new number
    kind      passport (TD3 machine-readable zone, or a passport's title and fields), id_card
              (TD1/TD2 zone, or a card's title and fields), form (much of the body is
              label: value pairs, and more pairs than table rows: an address in the footer or
              an invoice's few lines over its table don't make a form), else document
    fields    named fields of a passport or ID card (anaksor.fields.cards), as values
    details   per field: value, source ("mrz" or "printed"), the printed and zone values,
              check (its check digit: True, False, None), agree (printed and zone the same?),
              score (the lowest recogniser confidence of the lines it was read from)
    warnings  what a KYC check should look at, each {"code", ...}: no_mrz,
              mrz_check_failed / mrz_check_unreadable (+ check), names_guessed, missing
              (+ field), fields_disagree (+ field, printed, mrz), low_confidence (+ field,
              score under 0.85; not for a zone value its check digits prove), expired
              (+ expiry_date)
    mrz       the machine-readable zone: its fields, each check digit's verdict, ``valid``
    pairs     every label: value pair, with the section it falls in (the nearest heading
              above it, in its own column first) and its score (anaksor.fields.pairs)
    sections  headings with their level and text (anaksor.fields.outline)
    tables    rows of cell texts (anaksor.fields.tables)
    formulas  where formulas are, their number and rough reading (anaksor.fields.formulas)

This reads what a document says; it does not tell a genuine document from a forged one, or
its holder from someone else. Nothing here reads signatures, checkboxes or handwriting.
"""

from __future__ import annotations

import datetime as dt

from . import cards, mrz
from .common import blocks_of, rect
from .formulas import page_formulas
from .outline import located
from .pairs import page_pairs
from .tables import page_tables

__all__ = ["extract"]

SCHEMA = 1
FORM_PAIRS = 4
FORM_SHARE = 0.3
EDGE_ROLES = ("header", "footer", "page_number")
LOW_SCORE = 0.85
REQUIRED = {
    "passport": ("document_number", "surname", "given_names", "nationality", "birth_date", "sex", "expiry_date"),
    "id_card": ("document_number", "name|surname", "birth_date", "sex", "expiry_date"),
}


def _section(outline: list[dict], starts: list[tuple], p: int, box) -> str | None:
    """The title of the nearest heading above ``box`` on page ``p`` or before it, one in the
    same column first: on a page in two columns, reading order isn't top to bottom."""
    above = [k for k, s in enumerate(starts) if s[:2] <= (p, box[1])]
    column = [k for k in above if starts[k][2] < box[2] and box[0] < starts[k][3]]
    pick = column or above
    return outline[max(pick, key=lambda k: starts[k][:2])]["title"] if pick else None


def _score(page: dict, idx) -> float | None:
    scores = [page["lines"][i].get("rec_score") for i in idx]
    return round(min(scores), 3) if scores and None not in scores else None


def _warnings(kind: str, details: dict, zone: dict | None, today: dt.date) -> list[dict]:
    out: list[dict] = []
    if zone is None:
        out.append({"code": "no_mrz"})
    else:
        for name, ok in zone["checks"].items():
            if ok is not True:
                out.append({"code": "mrz_check_failed" if ok is False else "mrz_check_unreadable", "check": name})
        if not zone["names_certain"] and details.get("surname", {}).get("source") == "mrz":
            out.append({"code": "names_guessed"})
    for name in REQUIRED[kind]:
        if not any(details.get(n, {}).get("value") for n in name.split("|")):
            out.append({"code": "missing", "field": name})
    for name, d in details.items():
        if d["agree"] is False:
            out.append({"code": "fields_disagree", "field": name, "printed": d["printed"], "mrz": d["mrz"]})
        proven = d["source"] == "mrz" and (d["check"] is True or (d["check"] is None and zone and zone["valid"]))
        if d["score"] is not None and d["score"] < LOW_SCORE and not proven:
            out.append({"code": "low_confidence", "field": name, "score": d["score"]})
    expiry = details.get("expiry_date", {}).get("value")
    if isinstance(expiry, str) and len(expiry) == 10 and expiry < today.isoformat():
        out.append({"code": "expired", "expiry_date": expiry})
    return out


def extract(pages: dict | list[dict], today: dt.date | None = None) -> dict:
    """``{"schema", "kind", "fields", "details", "warnings", "mrz", "pairs", "sections",
    "tables", "formulas"}``; see the module docstring. ``today`` dates the expiry check."""
    if isinstance(pages, dict):
        pages = [pages]
    given = [p.get("page") for p in pages]
    numbers = given if all(given) and len(set(given)) == len(given) else list(range(1, len(pages) + 1))

    zone, zone_score = None, None
    for page in pages:
        found = mrz.find([ln["text"] for ln in page["lines"]])
        if found:
            zone, zone_score = mrz.parse(found[0], found[1]), _score(page, found[2])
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
            pair["score"] = _score(page, pair["lines"])
        body_pairs += sum(1 for pair in here if pair["lines"][0] not in edge)
        body_paired += len(paired - edge)
        body_lines += len(page["lines"]) - len(edge)
        pairs += here
        for k, (v, idx) in cards.printed(here, [ln["text"] for ln in page["lines"]]).items():
            printed.setdefault(k, (v, _score(page, idx)))
        tables += page_tables(page, blocks, numbers[p])
        formulas += page_formulas(page, blocks, numbers[p])

    values = {k: v for k, (v, _) in printed.items()}
    kind = cards.kind_of(loose, zone, values)
    if kind is None:
        table_rows = sum(len(t["rows"]) for t in tables)
        form = body_pairs >= FORM_PAIRS and body_paired >= FORM_SHARE * body_lines and body_pairs > table_rows
        kind = "form" if form else "document"
    details, warnings = {}, []
    if kind in ("passport", "id_card"):
        details = cards.verify(values, zone)
        for k, d in details.items():
            d["score"] = zone_score if d["source"] == "mrz" else printed[k][1]
        warnings = _warnings(kind, details, zone, today or dt.date.today())
    return {
        "schema": SCHEMA,
        "kind": kind,
        "fields": {k: d["value"] for k, d in details.items()},
        "details": details,
        "warnings": warnings,
        "mrz": zone,
        "pairs": pairs,
        "sections": outline,
        "tables": tables,
        "formulas": formulas,
    }
