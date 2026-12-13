"""Machine-readable zones (ICAO 9303) of passports and ID cards.

    TD3  passport      2 lines of 44
    TD2  card / visa   2 lines of 36
    TD1  ID card       3 lines of 30

The recogniser reads letters and digits well and runs of the filler ``<`` badly: it drops one,
merges two, or reads a run as other characters ("tttt", ")", "{"). So:

- a line is a candidate when, without spaces, it is almost only A-Z, 0-9 and ``<``; lowercase
  letters touching a ``<`` and any other character stand for ``<``;
- a line may come back up to 30% shorter than its format (filler lost) or a little longer;
- fields are read by position from the start of a line, and the check digits that end a line
  from its end, so a filler run of the wrong length between them moves nothing;
- the first line of a passport or TD2 card is lined up on its issuing state, found by the
  second line's nationality, when a filler next to the document code was lost or added;
- without ``<<`` between them, surname and given names split at the first ``<``, and
  ``names_certain`` is False.

Digits misread as letters (and the reverse) are put back by field: a date or a check digit is
digits only, a name or a country letters only. Check digits are verified, never trusted: each
check is True, False, or None when its digit can't be read; ``valid`` is every check True.
"""

from __future__ import annotations

import datetime as dt
import re

FORMATS = {"TD1": (3, 30), "TD3": (2, 44), "TD2": (2, 36)}
WEIGHTS = (7, 3, 1)
_VALUE = {c: i for i, c in enumerate("0123456789")} | {c: 10 + i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")} | {"<": 0}
TO_DIGIT = str.maketrans("OQDIZSBGT", "001125867")
TO_LETTER = str.maketrans("01258", "OIZSB")
_MRZ_CHARS = re.compile(r"[A-Z0-9<]")
_FILLER_LIKE = re.compile(r"(?<=<)[a-z]+|[a-z]+(?=<)")
MIN_CHARS = 20
SHORT = 0.7
LONG = 3


def check_digit(field: str) -> str:
    return str(sum(_VALUE.get(c, 0) * WEIGHTS[i % 3] for i, c in enumerate(field)) % 10)


def clean_line(text: str) -> str | None:
    """The line as MRZ characters, or None when it doesn't look like one."""
    raw = _FILLER_LIKE.sub(lambda m: "<" * len(m[0]), re.sub(r"\s+", "", text)).upper()
    if len(raw) < MIN_CHARS:
        return None
    good = sum(1 for c in raw if _MRZ_CHARS.fullmatch(c))
    digits = sum(c.isdigit() for c in raw)
    if good < 0.85 * len(raw) or "<" not in raw and (digits < 0.4 * len(raw) or len(raw) < 26):
        return None
    return "".join(c if _MRZ_CHARS.fullmatch(c) else "<" for c in raw)


def _fit(line: str, n: int) -> str:
    return line[:n] if len(line) >= n else line + "<" * (n - len(line))


def _fits(line: str, width: int) -> bool:
    return SHORT * width <= len(line) <= width + LONG


def find(texts: list[str]) -> tuple[str, list[str], list[int]] | None:
    """The first run of consecutive MRZ lines: (format, lines as read, their indices). Where
    several formats fit, the one whose widths are nearest the lines' lengths."""
    cand = [(i, clean_line(t)) for i, t in enumerate(texts)]
    cand = [(i, c) for i, c in cand if c]
    for k in range(len(cand)):
        best = None
        for fmt, (rows, width) in FORMATS.items():
            run = cand[k : k + rows]
            if len(run) < rows or any(run[j + 1][0] != run[j][0] + 1 for j in range(rows - 1)):
                continue
            if not all(_fits(c, width) for _, c in run):
                continue
            cost = sum(abs(len(c) - width) for _, c in run) / rows
            if best is None or cost < best[0]:
                best = (cost, fmt, run)
        if best is not None:
            return best[1], [c for _, c in best[2]], [i for i, _ in best[2]]
    return None


def _digits(s: str) -> str:
    return s.translate(TO_DIGIT)


def _letters(s: str) -> str:
    return s.translate(TO_LETTER)


def _anchor(line: str, width: int, head: int, tail: int = 0) -> str:
    """``head`` characters from the line's start and ``tail`` from its end, filler between."""
    if len(line) == width or len(line) < head + tail:
        return _fit(line, width)
    return line[:head] + _fit(line[head : len(line) - tail], width - head - tail) + (line[len(line) - tail :] if tail else "")


def _align(l1: str, nationality: str) -> str:
    """The first line with its issuing state at 2:5, when the nationality shows it one place
    off (a filler after the document code lost or added)."""
    if not nationality.isalpha() or _letters(l1[2:5]) == nationality:
        return l1
    for start, code in ((1, l1[:1] + "<"), (3, l1[:2])):
        if _letters(l1[start : start + 3]) == nationality:
            return code + l1[start:]
    return l1


def _date(yymmdd: str, future: bool) -> str | None:
    if not yymmdd.isdigit():
        return None
    yy, mm, dd = int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:])
    now = dt.date.today().year % 100
    century = (2000 if yy < 70 else 1900) if future else (1900 if yy > now else 2000)
    try:
        return dt.date(century + yy, mm, dd).isoformat()
    except ValueError:
        return None


def _names(field: str) -> tuple[str, str, bool]:
    field = _letters(field).strip("<")
    if "<<" in field:
        surname, _, given = field.partition("<<")
        given, certain = given.split("<<")[0], True
    else:
        surname, _, given = field.partition("<")
        certain = not given
    return surname.replace("<", " ").strip(), given.replace("<", " ").strip(), certain


def _verdict(field: str, digit: str) -> bool | None:
    digit = _digits(digit)
    return check_digit(field) == digit if digit.isdigit() else None


def _number(field: str, digit: str) -> tuple[str, bool | None]:
    """A document number and its check; a number that fails is tried with O and 0, I and 1
    swapped."""
    ok = _verdict(field, digit)
    if ok is not False:
        return field, ok
    for a, b in (("O", "0"), ("0", "O"), ("I", "1"), ("1", "I")):
        alt = field.replace(a, b)
        if alt != field and _verdict(alt, digit):
            return alt, True
    return field, False


def _code(field: str) -> str:
    code = _letters(field)
    return "I" + code[1:] if code[0] == "T" else code


def parse(fmt: str, lines: list[str]) -> dict:
    """Fields of a machine-readable zone, each check's verdict and ``valid`` (all True)."""
    if fmt == "TD1":
        l2 = _anchor(lines[1], 30, 18, 1)
        nat = _letters(l2[15:18])
        l1, l3 = _anchor(_align(lines[0], nat), 30, 15), _fit(lines[2], 30)
        code, state = _code(l1[0:2]), _letters(l1[2:5])
        number, num_ok = _number(l1[5:14], l1[14])
        dob, sex, exp = _digits(l2[0:6]), l2[7], _digits(l2[8:14])
        optional = l1[15:30].strip("<")
        composite = number + l1[14:30] + dob + _digits(l2[6]) + exp + _digits(l2[14]) + l2[18:29]
        surname, given, certain = _names(l3)
        checks = {
            "number": num_ok,
            "birth_date": _verdict(dob, l2[6]),
            "expiry_date": _verdict(exp, l2[14]),
            "composite": _verdict(composite, l2[29]),
        }
        lines = [l1, l2, l3]
    else:
        width = FORMATS[fmt][1]
        end = 42 if fmt == "TD3" else 35
        l2 = _anchor(lines[1], width, 28, width - end)
        nat = _letters(l2[10:13])
        l1 = _fit(_align(lines[0], nat), width)
        code, state = _code(l1[0:2]), _letters(l1[2:5])
        surname, given, certain = _names(l1[5:])
        number, num_ok = _number(l2[0:9], l2[9])
        dob, sex, exp = _digits(l2[13:19]), l2[20], _digits(l2[21:27])
        optional = l2[28:end].strip("<")
        checks = {"number": num_ok, "birth_date": _verdict(dob, l2[19]), "expiry_date": _verdict(exp, l2[27])}
        if fmt == "TD3":
            personal = _verdict(l2[28:42], l2[42])
            checks["personal_number"] = True if not optional and l2[42] in "<0" else personal
        composite = number + _digits(l2[9]) + dob + _digits(l2[19]) + exp + _digits(l2[27]) + l2[28:end]
        if fmt == "TD3":
            composite += l2[42]
        checks["composite"] = _verdict(composite, l2[-1])
        lines = [l1, l2]
    return {
        "format": fmt,
        "lines": lines,
        "document_code": code.rstrip("<"),
        "issuing_country": state.rstrip("<"),
        "surname": surname,
        "given_names": given,
        "names_certain": certain,
        "document_number": number.rstrip("<"),
        "nationality": nat.rstrip("<"),
        "birth_date": _date(dob, future=False),
        "sex": {"M": "M", "F": "F"}.get(sex),
        "expiry_date": _date(exp, future=True),
        "optional": optional.replace("<", " ").strip(),
        "checks": checks,
        "valid": all(v is True for v in checks.values()),
    }
