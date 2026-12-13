"""Machine-readable zones (ICAO 9303) of passports and ID cards.

    TD3  passport      2 lines of 44
    TD2  card / visa   2 lines of 36
    TD1  ID card       3 lines of 30

A line is a candidate when, without spaces, it is long enough and almost only A-Z, 0-9 and
the filler ``<``; other characters the recogniser puts in a filler's place become ``<``.
Digits misread as letters (and the reverse) are put back by field: a date or a check digit is
digits only, a name or a country letters only. Check digits are verified, not trusted.
"""

from __future__ import annotations

import datetime as dt
import re

FORMATS = {"TD3": (2, 44), "TD2": (2, 36), "TD1": (3, 30)}
WEIGHTS = (7, 3, 1)
_VALUE = {c: i for i, c in enumerate("0123456789")} | {c: 10 + i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")} | {"<": 0}
TO_DIGIT = str.maketrans("OQDIZSBGT", "001125867")
TO_LETTER = str.maketrans("01258", "OIZSB")
_MRZ_CHARS = re.compile(r"[A-Z0-9<]")


def check_digit(field: str) -> str:
    return str(sum(_VALUE.get(c, 0) * WEIGHTS[i % 3] for i, c in enumerate(field)) % 10)


def clean_line(text: str) -> str | None:
    """The line as MRZ characters, or None when it doesn't look like one."""
    raw = re.sub(r"\s+", "", text.upper())
    if len(raw) < 28:
        return None
    good = sum(1 for c in raw if _MRZ_CHARS.fullmatch(c))
    if good < 0.85 * len(raw) or "<" not in raw and not raw.isalnum():
        return None
    return "".join(c if _MRZ_CHARS.fullmatch(c) else "<" for c in raw)


def _fit(line: str, n: int) -> str:
    return line[:n] if len(line) >= n else line + "<" * (n - len(line))


def find(texts: list[str]) -> tuple[str, list[str], list[int]] | None:
    """The first run of consecutive MRZ lines of one format: (format, lines, their indices)."""
    cand = [(i, clean_line(t)) for i, t in enumerate(texts)]
    cand = [(i, c) for i, c in cand if c]
    for k in range(len(cand)):
        for fmt, (rows, width) in FORMATS.items():
            run = cand[k : k + rows]
            if len(run) < rows or any(run[j + 1][0] != run[j][0] + 1 for j in range(rows - 1)):
                continue
            if all(abs(len(c) - width) <= 2 for _, c in run):
                return fmt, [_fit(c, width) for _, c in run], [i for i, _ in run]
    return None


def _digits(s: str) -> str:
    return s.translate(TO_DIGIT)


def _letters(s: str) -> str:
    return s.translate(TO_LETTER)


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


def _names(field: str) -> tuple[str, str]:
    field = _letters(field).rstrip("<")
    surname, _, given = field.partition("<<")
    given = given.split("<<")[0]
    return surname.replace("<", " ").strip(), given.replace("<", " ").strip()


def _number(field: str, digit: str) -> tuple[str, bool]:
    """A document number and whether its check digit holds; a number that fails is tried with
    O and 0, I and 1 swapped."""
    if check_digit(field) == digit:
        return field, True
    for a, b in (("O", "0"), ("0", "O"), ("I", "1"), ("1", "I")):
        alt = field.replace(a, b)
        if alt != field and check_digit(alt) == digit:
            return alt, True
    return field, False


def _code(field: str) -> str:
    code = _letters(field)
    return "I" + code[1:] if code[0] == "T" else code


def parse(fmt: str, lines: list[str]) -> dict:
    """Fields of a machine-readable zone, each check digit's verdict and ``valid`` (all hold)."""
    if fmt == "TD1":
        l1, l2, l3 = lines
        code, state = _code(l1[0:2]), _letters(l1[2:5])
        number, num_ok = _number(l1[5:14], _digits(l1[14]))
        dob, dob_cd = _digits(l2[0:6]), _digits(l2[6])
        sex, exp, exp_cd = l2[7], _digits(l2[8:14]), _digits(l2[14])
        nat, optional = _letters(l2[15:18]), l1[15:30].strip("<")
        composite = l1[5:30] + dob + dob_cd + exp + exp_cd + l2[18:29]
        comp_ok = check_digit(composite.replace(l1[5:14], number, 1)) == _digits(l2[29])
        surname, given = _names(l3)
        checks = {
            "number": num_ok,
            "birth_date": check_digit(dob) == dob_cd,
            "expiry_date": check_digit(exp) == exp_cd,
            "composite": comp_ok,
        }
    else:
        l1, l2 = lines
        code, state = _code(l1[0:2]), _letters(l1[2:5])
        surname, given = _names(l1[5:])
        number, num_ok = _number(l2[0:9], _digits(l2[9]))
        nat, dob, dob_cd = _letters(l2[10:13]), _digits(l2[13:19]), _digits(l2[19])
        sex, exp, exp_cd = l2[20], _digits(l2[21:27]), _digits(l2[27])
        end = 42 if fmt == "TD3" else 35
        optional = l2[28:end].strip("<")
        checks = {"number": num_ok, "birth_date": check_digit(dob) == dob_cd, "expiry_date": check_digit(exp) == exp_cd}
        if fmt == "TD3":
            checks["personal_number"] = check_digit(l2[28:42]) == _digits(l2[42]) or not optional and l2[42] in "<0"
        composite = number + _digits(l2[9]) + dob + dob_cd + exp + exp_cd + l2[28:end]
        if fmt == "TD3":
            composite += l2[42]
        checks["composite"] = check_digit(composite) == _digits(l2[-1])
    return {
        "format": fmt,
        "lines": lines,
        "document_code": code.rstrip("<"),
        "issuing_country": state.rstrip("<"),
        "surname": surname,
        "given_names": given,
        "document_number": number.rstrip("<"),
        "nationality": nat.rstrip("<"),
        "birth_date": _date(dob, future=False),
        "sex": {"M": "M", "F": "F"}.get(sex),
        "expiry_date": _date(exp, future=True),
        "optional": optional.replace("<", " ").strip(),
        "checks": checks,
        "valid": all(checks.values()),
    }
