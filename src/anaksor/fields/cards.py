"""Named fields of identity cards and passports.

Printed labels (Khmer or English, or both: "នាមត្រកូល / Surname") are matched to field names
loosely, so one misread letter ("កិនភាគ" for "ភិនភាគ") still finds its field. Dates become ISO
dates, sex M or F. The machine-readable zone and the printed fields are weighed field by field
(:func:`verify`): a zone value whose check digit holds wins; printed fields fill in what the
zone doesn't carry (address, height...).
Card-only details: a lone 9-digit number is the card number, an all-capitals Latin line right
under the Khmer name is the name in Latin letters.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from .common import dates, digits

LABELS = {
    "document_code": ("ប្រភេទ", "Type"),
    "issuing_country": ("លេខកូដប្រទេស", "Code", "Country code"),
    "document_number": ("លេខលិខិតឆ្លងដែន", "Passport No", "Passport number", "អត្តលេខ", "លេខអត្តសញ្ញាណប័ណ្ណ", "ID No", "Card No"),
    "name": ("គោត្តនាមនិងនាម", "ឈ្មោះ", "Name"),
    "surname": ("នាមត្រកូល", "Surname"),
    "given_names": ("នាមខ្លួន", "Given names"),
    "nationality": ("សញ្ជាតិ", "Nationality"),
    "birth_date": ("ថ្ងៃខែឆ្នាំកំណើត", "Date of birth"),
    "sex": ("ភេទ", "Sex"),
    "height": ("កម្ពស់", "Height"),
    "place_of_birth": ("ទីកន្លែងកំណើត", "Place of birth"),
    "address": ("អាសយដ្ឋាន", "Address"),
    "issue_date": ("ថ្ងៃចេញ", "Date of issue"),
    "expiry_date": ("ថ្ងៃផុតកំណត់", "Date of expiry"),
    "validity": ("សុពលភាព", "Validity"),
    "marks": ("ភិនភាគ", "Distinguishing marks"),
}
MIN_MATCH = 0.8
PASSPORT_WORDS = ("លិខិតឆ្លងដែន", "PASSPORT")
ID_CARD_WORDS = ("អត្តសញ្ញាណប័ណ្ណ", "IDENTITY CARD")
SEX = {"ស្រី": "F", "ប្រុស": "M", "F": "F", "M": "M", "FEMALE": "F", "MALE": "M"}
_LATIN_NAME = re.compile(r"^[A-Z][A-Z' -]+$")
_CARD_NUMBER = re.compile(r"^\d{9}$")


def _key(s: str) -> str:
    return re.sub(r"[\s.:៖ៈ]", "", s).lower()


def field_of(label: str) -> str | None:
    """The field a printed label names, if any: every side of "Khmer / English" is tried."""
    best, best_score = None, 0.0
    for side in label.split("/"):
        k = _key(side)
        if not k:
            continue
        for name, names in LABELS.items():
            for known in names:
                score = SequenceMatcher(None, k, _key(known)).ratio()
                if score > best_score:
                    best, best_score = name, score
    return best if best_score >= MIN_MATCH else None


def _clean(name: str, value: str) -> dict:
    if name in ("birth_date", "issue_date", "expiry_date"):
        found = dates(value)
        return {name: found[0] if found else value}
    if name == "validity":
        found = dates(value)
        out = {}
        if found:
            out["issue_date"] = found[0]
        if len(found) > 1:
            out["expiry_date"] = found[-1]
        return out
    if name == "sex":
        for word, code in SEX.items():
            if word in value.upper() or word in value:
                return {"sex": code}
        return {"sex": value}
    if name == "height":
        m = re.search(r"\d+", digits(value))
        return {"height_cm": int(m[0])} if m else {}
    if name == "document_number":
        return {name: re.sub(r"\s", "", value)}
    return {name: value}


def printed(pairs: list[dict], lines: list[str]) -> dict[str, tuple]:
    """Named fields from the printed label: value pairs, plus a lone card number and the Latin
    name line: ``{field: (value, line indices)}``."""
    out: dict = {}
    for p in pairs:
        name = field_of(p["label"])
        if name is None or not p["value"]:
            continue
        for k, v in _clean(name, p["value"]).items():
            out.setdefault(k, (v, p["lines"]))
    texts = [t.strip() for t in lines]
    if "document_number" not in out:
        i = next((i for i, t in enumerate(texts) if _CARD_NUMBER.match(digits(t))), None)
        if i is not None:
            out["document_number"] = (digits(texts[i]), [i])
    name_pair = next((p for p in pairs if field_of(p["label"]) == "name"), None)
    if name_pair and "name_latin" not in out:
        after = name_pair["lines"][-1] + 1
        if after < len(texts) and _LATIN_NAME.match(texts[after]):
            out["name_latin"] = (texts[after], [after])
    return out


def printed_fields(pairs: list[dict], lines: list[str]) -> dict:
    """Named fields from the printed label: value pairs, plus a lone card number and the Latin
    name line."""
    return {k: v for k, (v, _) in printed(pairs, lines).items()}


def kind_of(texts: list[str], mrz: dict | None, fields: dict) -> str | None:
    """passport or id_card, from the machine-readable zone or the card's printed title and
    fields; None for neither. ``texts`` are the lines outside any pair, so a form's "ID card
    number:" label is no card title."""
    if mrz:
        return "passport" if mrz["format"] == "TD3" or mrz["document_code"].startswith("P") else "id_card"
    joined = " ".join(texts).upper()
    if any(w.upper() in joined for w in PASSPORT_WORDS) and len(fields) >= 3:
        return "passport"
    if any(w.upper() in joined for w in ID_CARD_WORDS) and len(fields) >= 3:
        return "id_card"
    return None


MRZ_FIELDS = (
    "document_code",
    "issuing_country",
    "surname",
    "given_names",
    "document_number",
    "nationality",
    "birth_date",
    "sex",
    "expiry_date",
)


CHECKED = {"document_number": "number", "birth_date": "birth_date", "expiry_date": "expiry_date"}
NAMES = ("surname", "given_names")
CODES = ("nationality", "issuing_country")


def _plain(v) -> str:
    return re.sub(r"[^0-9A-Z]", "", digits(str(v)).upper())


def _agree(k: str, m, p) -> bool | None:
    if m in (None, "") or p in (None, ""):
        return None
    if k in CODES and len(_plain(p)) != 3:
        return None
    return _plain(m) == _plain(p)


def verify(printed: dict, mrz: dict | None) -> dict:
    """Each field's value and why: ``{field: {"value", "source", "printed", "mrz", "check",
    "agree"}}``. ``source`` is "mrz" or "printed"; ``check`` the check digit's verdict for the
    document number and the dates (True, False, None: none or unreadable); ``agree`` whether
    the printed value and the zone's say the same (None: only one of them, or not comparable,
    as a nationality printed in words).

    A zone value whose check digit holds wins. Names, sex and codes carry no check digit of
    their own: the zone's win when every check holds, else the printed ones. When the zone's
    surname / given names split is a guess (``names_certain`` False) and the printed names
    hold the same letters, the printed split is taken."""
    out: dict = {}
    names_from_print = (
        mrz is not None
        and not mrz.get("names_certain", True)
        and all(printed.get(k) for k in NAMES)
        and _plain(mrz["surname"] + mrz["given_names"]) == _plain(printed["surname"] + printed["given_names"])
    )
    for k in MRZ_FIELDS:
        m = mrz.get(k) if mrz else None
        p = printed.get(k)
        if not m and not p:
            continue
        check = mrz["checks"].get(CHECKED[k]) if mrz and k in CHECKED else None
        if k in NAMES and names_from_print:
            value, source = p, "printed"
        elif m and (check is True or k not in CHECKED and mrz["valid"] or not p):
            value, source = m, "mrz"
        else:
            value, source = p, "printed"
        agree = True if k in NAMES and names_from_print else _agree(k, m, p)
        out[k] = {"value": value, "source": source, "printed": p, "mrz": m, "check": check, "agree": agree}
    for k, p in printed.items():
        if k not in out:
            out[k] = {"value": p, "source": "printed", "printed": p, "mrz": None, "check": None, "agree": None}
    return out


def merge(printed: dict, mrz: dict | None) -> dict:
    """Each field's value as :func:`verify` chooses it."""
    return {k: d["value"] for k, d in verify(printed, mrz).items()}
