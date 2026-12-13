"""Synthetic documents, made-up data with known answers, to measure anaksor.fields.

    python tools/synthetic.py make  OUT [--count 5] [--seed 0] [--chrome PATH]
    python tools/synthetic.py run   OUT [--variants clean,scan,photo,low,glare] [--scales 1.0]
    python tools/synthetic.py samples OUT docs/samples
    python tools/synthetic.py figures OUT docs/images [--variant photo] [--chrome PATH]

make     renders passports (TD3), ID cards (front and back, TD1), forms, tables, formula pages
         and two-page documents as HTML with Chromium (it shapes Khmer; PIL can't), and writes
         every answer to OUT/truth.json. Every person, number and place is made up; the
         issuing state is the test state UTO ("Utopia", ICAO's specimen code) and every page
         is marked SPECIMEN.
run      makes each variant of every page (clean; scan: a slight turn, paper tint, JPEG;
         photo: a perspective view on a desk, uneven light, blur, noise, JPEG; low: half the
         resolution; glare: a bright patch), reads it with OCR(regions=True), runs
         anaksor.fields.extract and scores it against the truth. Writes OUT/report.md and
         OUT/report.json, and each result to OUT/results/<variant>/<doc>.json.
samples  copies the first document of each kind (clean and photo) with its result and the
         report into a folder, images as small JPEGs.
figures  for the first document of each kind, one picture: the page with the lines and
         regions found, beside what anaksor.fields.extract returned (docs/images/fields-*.jpg).

Chromium: --chrome, else $CHROME, else Playwright's chrome-headless-shell in its cache.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import cv2
import numpy as np

VARIANTS = ("clean", "scan", "photo", "low", "glare")
_VALUE = {c: i for i, c in enumerate("0123456789")} | {c: 10 + i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")} | {"<": 0}
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
KHMER_DIGITS = str.maketrans("0123456789", "០១២៣៤៥៦៧៨៩")

SURNAMES = [
    ("សុខ", "SOK"),
    ("កែវ", "KEO"),
    ("ចាន់", "CHAN"),
    ("ហេង", "HENG"),
    ("លី", "LY"),
    ("មាស", "MEAS"),
    ("សៅ", "SAO"),
    ("នួន", "NUON"),
]
GIVEN = [
    ("សុភា", "SOPHEA"),
    ("ដារា", "DARA"),
    ("វិចិត្រ", "VICHET"),
    ("សុខា", "SOKHA"),
    ("រតនា", "RATANA"),
    ("បុប្ផា", "BOPHA"),
    ("ពិសិដ្ឋ", "PISETH"),
    ("សុវណ្ណ", "SOVANN"),
]
PLACES = [
    ("ខេត្តកណ្ដាល", "KANDAL"),
    ("ខេត្តតាកែវ", "TAKEO"),
    ("ខេត្តកំពត", "KAMPOT"),
    ("ខេត្តសៀមរាប", "SIEM REAP"),
    ("ខេត្តបាត់ដំបង", "BATTAMBANG"),
]
STREETS = ["ផ្លូវ ២៧១", "ផ្លូវ ៦០", "ផ្លូវ ១១០", "មហាវិថីព្រះនរោត្តម"]
JOBS = ["គ្រូបង្រៀន", "គិលានុបដ្ឋាក", "វិស្វករ", "គណនេយ្យករ", "និស្សិត"]
ITEMS = ["ក្រដាស A4", "ប៊ិចខៀវ", "ទឹកថ្នាំម៉ាស៊ីនព្រីន", "ឯកសារភ្ជាប់", "ថតឯកសារ", "កាវបិទ", "ខ្មៅដៃ"]

CSS = """
body { margin: 0; background: #fff; color: #111; font-family: 'Khmer OS Siemreap', sans-serif; }
.page { box-sizing: border-box; position: relative; overflow: hidden; }
.muol { font-family: 'Khmer OS Muol Light', serif; }
.c { text-align: center } .r { text-align: right }
.spec { position: absolute; top: 18px; right: 24px; border: 3px solid #b00; color: #b00; padding: 2px 12px; font-size: 20px; }
.mrz { font-family: 'OCR B', 'OCR-B', 'Courier New', monospace; font-weight: bold;
       letter-spacing: 2px; line-height: 1.45; white-space: pre; }
.photo { background: #d9dde2; display: grid; place-items: center; color: #667; }
table.grid { border-collapse: collapse; width: 100%; font-size: 26px }
table.grid td, table.grid th { border: 2px solid #222; padding: 10px 14px; }
"""


def check_digit(s: str) -> str:
    return str(sum(_VALUE[c] * (7, 3, 1)[i % 3] for i, c in enumerate(s)) % 10)


def _pad(s: str, n: int) -> str:
    return (s + "<" * n)[:n]


def _yymmdd(d: dt.date) -> str:
    return d.strftime("%y%m%d")


def td3(p: dict) -> list[str]:
    l1 = _pad(f"P<UTO{p['surname']}<<{p['given'].replace(' ', '<')}", 44)
    num, per = _pad(p["number"], 9), _pad("", 14)
    dob, exp = _yymmdd(p["birth"]), _yymmdd(p["expiry"])
    body = num + check_digit(num) + "UTO" + dob + check_digit(dob) + p["sex"] + exp + check_digit(exp) + per + check_digit(per)
    return [
        l1,
        body + check_digit(num + check_digit(num) + dob + check_digit(dob) + exp + check_digit(exp) + per + check_digit(per)),
    ]


def td1(p: dict) -> list[str]:
    num = _pad(p["number"], 9)
    l1 = _pad("IDUTO" + num + check_digit(num), 30)
    dob, exp = _yymmdd(p["birth"]), _yymmdd(p["expiry"])
    l2 = dob + check_digit(dob) + p["sex"] + exp + check_digit(exp) + "UTO" + "<" * 11
    l2 += check_digit(l1[5:30] + l2[0:7] + l2[8:15] + l2[18:29])
    return [l1, l2, _pad(f"{p['surname']}<<{p['given'].replace(' ', '<')}", 30)]


def _date(rng: random.Random, y0: int, y1: int) -> dt.date:
    return dt.date(y0, 1, 1) + dt.timedelta(days=rng.randrange((dt.date(y1, 12, 31) - dt.date(y0, 1, 1)).days))


def person(rng: random.Random, kind: str) -> dict:
    (sur_km, sur), (giv_km, giv) = rng.choice(SURNAMES), rng.choice(GIVEN)
    issue = _date(rng, 2018, 2025)
    expiry = issue.replace(year=issue.year + 10) - dt.timedelta(days=1)
    place_km, place = rng.choice(PLACES)
    number = (
        rng.choice("NK") + "".join(rng.choice("0123456789") for _ in range(8))
        if kind == "passport"
        else "".join(rng.choice("0123456789") for _ in range(9))
    )
    return {
        "surname": sur,
        "given": giv,
        "name_km": f"{sur_km} {giv_km}",
        "sex": rng.choice("MF"),
        "birth": _date(rng, 1960, 2005),
        "issue": issue,
        "expiry": expiry,
        "place_km": place_km,
        "place": place,
        "number": number,
        "height": rng.randrange(150, 186),
        "address": f"ផ្ទះលេខ {str(rng.randrange(1, 200)).translate(KHMER_DIGITS)} {rng.choice(STREETS)} រាជធានីភ្នំពេញ",
    }


def _dmy(d: dt.date) -> str:
    return f"{d.day:02d} {MONTHS[d.month - 1]} {d.year}"


def _dots(d: dt.date) -> str:
    return d.strftime("%d.%m.%Y")


def _page(body: str, width: int, height: int) -> str:
    size = f"width:{width}px;height:{height}px"
    return f"<!doctype html><meta charset=utf-8><style>{CSS}</style><div class=page style='{size}'>{body}</div>"


def passport(rng: random.Random) -> tuple[list[tuple[str, str, int, int]], dict]:
    p = person(rng, "passport")
    mrz = "\n".join(html.escape(s) for s in td3(p))
    rows = [
        "ប្រភេទ / Type: P &nbsp;&nbsp; លេខកូដប្រទេស / Code: UTO",
        f"លេខលិខិតឆ្លងដែន / Passport No.: {p['number']}",
        f"នាមត្រកូល / Surname: {p['surname']}",
        f"នាមខ្លួន / Given names: {p['given']}",
        "សញ្ជាតិ / Nationality: UTOPIAN",
        f"ថ្ងៃខែឆ្នាំកំណើត / Date of birth: {_dmy(p['birth'])}",
        f"ភេទ / Sex: {p['sex']}",
        f"ទីកន្លែងកំណើត / Place of birth: {p['place']}",
        f"ថ្ងៃចេញ / Date of issue: {_dmy(p['issue'])}",
        f"ថ្ងៃផុតកំណត់ / Date of expiry: {_dmy(p['expiry'])}",
    ]
    body = f"""<div style="padding:40px 50px">
<div class=spec>គំរូ SPECIMEN</div>
<div class=c style="font-size:26px">រដ្ឋអូតូពី / UTOPIA</div>
<div class='c muol' style="font-size:30px;margin:6px 0 24px">លិខិតឆ្លងដែន / PASSPORT</div>
<div style="display:flex;gap:40px;font-size:{rng.choice((22, 23, 24))}px;line-height:1.55">
 <div class=photo style="width:260px;height:330px">PHOTO</div>
 <div style="flex:1">{"".join(f"<div>{r}</div>" for r in rows)}</div>
</div>
<div class=mrz style="position:absolute;left:50px;bottom:36px;font-size:31px">{mrz}</div></div>"""
    truth = {
        "kind": "passport",
        "fields": {
            "document_code": "P",
            "issuing_country": "UTO",
            "document_number": p["number"],
            "surname": p["surname"],
            "given_names": p["given"],
            "nationality": "UTO",
            "birth_date": p["birth"].isoformat(),
            "sex": p["sex"],
            "expiry_date": p["expiry"].isoformat(),
            "issue_date": p["issue"].isoformat(),
            "place_of_birth": p["place"],
        },
    }
    return [("page", _page(body, 1250, 880), 1250, 880)], truth


def id_card(rng: random.Random) -> tuple[list[tuple[str, str, int, int]], dict]:
    p = person(rng, "id_card")
    sex_km = "ប្រុស" if p["sex"] == "M" else "ស្រី"
    front = f"""<div style="padding:26px 36px">
<div class=spec>គំរូ SPECIMEN</div>
<div class='c muol' style="font-size:26px">អត្តសញ្ញាណប័ណ្ណ រដ្ឋអូតូពី</div>
<div class=r style="font-size:30px;margin:4px 30px 10px 0;letter-spacing:2px">{p["number"]}</div>
<div style="display:flex;gap:30px;font-size:21px;line-height:1.75">
 <div class=photo style="width:210px;height:270px">PHOTO</div>
 <div style="flex:1">
  <div>គោត្តនាមនិងនាម: {p["name_km"]}</div>
  <div style="letter-spacing:1px">{p["surname"]} {p["given"]}</div>
  <div>ថ្ងៃខែឆ្នាំកំណើត: {_dots(p["birth"])} &nbsp;&nbsp; ភេទ: {sex_km} &nbsp;&nbsp; កម្ពស់: {p["height"]} ស.ម</div>
  <div>ទីកន្លែងកំណើត: {p["place_km"]}</div>
  <div>អាសយដ្ឋាន: {p["address"]}</div>
  <div>សុពលភាព: {_dots(p["issue"])} ដល់ថ្ងៃ {_dots(p["expiry"])}</div>
 </div>
</div></div>"""
    mrz = "\n".join(html.escape(s) for s in td1(p))
    back = f"""<div class=spec>គំរូ SPECIMEN</div>
<div style="position:absolute;left:40px;top:40px;font-size:20px;line-height:1.7">ភិនភាគ: ប្រជ្រុយលើចិញ្ចើមខាងស្ដាំ</div>
<div class=mrz style="position:absolute;left:40px;bottom:34px;font-size:33px">{mrz}</div>"""
    truth = {
        "kind": "id_card",
        "fields": {
            "document_code": "ID",
            "issuing_country": "UTO",
            "document_number": p["number"],
            "name": p["name_km"],
            "name_latin": f"{p['surname']} {p['given']}",
            "surname": p["surname"],
            "given_names": p["given"],
            "nationality": "UTO",
            "birth_date": p["birth"].isoformat(),
            "sex": p["sex"],
            "height_cm": p["height"],
            "place_of_birth": p["place_km"],
            "address": p["address"],
            "issue_date": p["issue"].isoformat(),
            "expiry_date": p["expiry"].isoformat(),
        },
    }
    return [("front", _page(front, 1012, 638), 1012, 638), ("back", _page(back, 1012, 638), 1012, 638)], truth


A4 = (1240, 1754)


def form(rng: random.Random) -> tuple[list[tuple[str, str, int, int]], dict]:
    p = person(rng, "id_card")
    job = rng.choice(JOBS)
    lettered = rng.random() < 0.5
    heads = (
        ["ក. ព័ត៌មានផ្ទាល់ខ្លួន", "ខ. ព័ត៌មានការងារ", "គ. អ្នកទាក់ទងពេលអាសន្ន"]
        if lettered
        else ["ផ្នែកទី១ ព័ត៌មានផ្ទាល់ខ្លួន", "ផ្នែកទី២ ព័ត៌មានការងារ", "ផ្នែកទី៣ អ្នកទាក់ទងពេលអាសន្ន"]
    )
    phone = f"0{rng.randrange(10, 99)} {rng.randrange(100, 999)} {rng.randrange(100, 999)}"
    sections = [
        (
            heads[0],
            [
                ("ឈ្មោះ", p["name_km"]),
                ("ភេទ", "ប្រុស" if p["sex"] == "M" else "ស្រី"),
                ("ថ្ងៃខែឆ្នាំកំណើត", _dots(p["birth"])),
                ("លេខអត្តសញ្ញាណប័ណ្ណ", p["number"]),
                ("លេខទូរសព្ទ", phone),
                ("អាសយដ្ឋាន", p["address"]),
            ],
        ),
        (heads[1], [("មុខរបរ", job), ("ស្ថាប័ន", "ក្រុមហ៊ុនគំរូ"), ("ប្រាក់ចំណូលប្រចាំខែ", f"{rng.randrange(3, 20)}០០ ដុល្លារ")]),
        (
            heads[2],
            [
                ("ឈ្មោះអ្នកទាក់ទង", f"{rng.choice(SURNAMES)[0]} {rng.choice(GIVEN)[0]}"),
                ("ត្រូវជា", rng.choice(["បងប្រុស", "ម្ដាយ", "ឪពុក", "ប្អូនស្រី"])),
                ("ទូរសព្ទ", f"0{rng.randrange(10, 99)} {rng.randrange(100, 999)} {rng.randrange(100, 999)}"),
            ],
        ),
    ]
    style = rng.choice(["colon", "khcolon", "mixed"])
    out, pairs = [], []
    for head, rows in sections:
        out.append(f"<div class=muol style='font-size:25px;margin:34px 0 10px'>{head}</div>")
        for k, (label, value) in enumerate(rows):
            sep = {"colon": ": ", "khcolon": "៖ "}.get(style) or (": " if k % 2 else "៖ ")
            out.append(f"<div>{label}{sep}{value}</div>")
            pairs.append({"label": label, "value": value, "section": head})
    body = f"""<div style="padding:110px 120px">
<div class=spec>គំរូ SPECIMEN</div>
<div class='c muol' style="font-size:32px;margin-bottom:20px">ពាក្យស្នើសុំបើកគណនី</div>
<div style="font-size:25px;line-height:2.0">{"".join(out)}</div></div>"""
    return [("page", _page(body, *A4), *A4)], {"kind": "form", "pairs": pairs}


def table(rng: random.Random) -> tuple[list[tuple[str, str, int, int]], dict]:
    n = rng.randrange(4, 7)
    items = rng.sample(ITEMS, n)
    rows = [["ល.រ", "បរិយាយ", "ចំនួន", "តម្លៃឯកតា", "សរុប"]]
    for k, item in enumerate(items, 1):
        qty, price = rng.randrange(1, 30), rng.randrange(5, 400) * 100
        rows.append(
            [
                str(k).translate(KHMER_DIGITS),
                item,
                str(qty).translate(KHMER_DIGITS),
                f"{price:,}".translate(KHMER_DIGITS),
                f"{qty * price:,}".translate(KHMER_DIGITS),
            ]
        )
    cells = "".join(
        "<tr>" + "".join(f"<{'th' if r == 0 else 'td'}>{c}</{'th' if r == 0 else 'td'}>" for c in row) + "</tr>"
        for r, row in enumerate(rows)
    )
    body = f"""<div style="padding:110px 120px">
<div class=spec>គំរូ SPECIMEN</div>
<div class='c muol' style="font-size:30px;margin-bottom:20px">វិក្កយបត្រ / INVOICE</div>
<div style="font-size:25px;line-height:2;margin-bottom:30px">
 <div>កាលបរិច្ឆេទ៖ {_dots(_date(rng, 2024, 2026))}</div>
 <div>អតិថិជន៖ ហាងគំរូ</div>
</div>
<table class=grid>{cells}</table></div>"""
    return [("page", _page(body, *A4), *A4)], {"kind": "document", "table": rows}


MATH = "font-family:'STIX Two Math','Cambria Math',serif;font-size:40px"
FORMULAS = [
    "<mi>x</mi><mo>=</mo><mfrac><mrow><mo>−</mo><mi>b</mi><mo>±</mo><msqrt><msup><mi>b</mi><mn>2</mn></msup><mo>−</mo><mn>4</mn><mi>a</mi><mi>c</mi></msqrt></mrow><mrow><mn>2</mn><mi>a</mi></mrow></mfrac>",
    "<mi>Δ</mi><mo>=</mo><msup><mi>b</mi><mn>2</mn></msup><mo>−</mo><mn>4</mn><mi>a</mi><mi>c</mi>",
    "<mi>S</mi><mo>=</mo><mfrac><mrow><mi>n</mi><mo>(</mo><mi>n</mi><mo>+</mo><mn>1</mn><mo>)</mo></mrow><mn>2</mn></mfrac>",
    "<msup><mi>a</mi><mn>2</mn></msup><mo>+</mo><msup><mi>b</mi><mn>2</mn></msup><mo>=</mo><msup><mi>c</mi><mn>2</mn></msup>",
    "<mi>V</mi><mo>=</mo><mfrac><mn>4</mn><mn>3</mn></mfrac><mi>π</mi><msup><mi>r</mi><mn>3</mn></msup>",
]


def formula(rng: random.Random) -> tuple[list[tuple[str, str, int, int]], dict]:
    a, b = rng.sample(FORMULAS, 2)
    block = """<div style="display:flex;align-items:center;margin:40px 0">
 <div style="flex:1;text-align:center"><math display=block style="{m}">{f}</math></div>
 <div style="font-size:28px">({n})</div></div>"""
    body = f"""<div style="padding:110px 120px">
<div class=spec>គំរូ SPECIMEN</div>
<div class='c muol' style="font-size:30px;margin-bottom:20px">
មេរៀនទី{str(rng.randrange(1, 9)).translate(KHMER_DIGITS)} រូបមន្តគណិតវិទ្យា</div>
<div style="font-size:26px;line-height:1.9">រូបមន្តខាងក្រោមត្រូវបានប្រើក្នុងលំហាត់ទាំងអស់នៃមេរៀននេះ។</div>
{block.format(m=MATH, f=a, n=1)}
<div style="font-size:26px;line-height:1.9">ហើយរូបមន្តទីពីរគឺ៖</div>
{block.format(m=MATH, f=b, n=2)}</div>"""
    return [("page", _page(body, *A4), *A4)], {"kind": "document", "formulas": ["1", "2"]}


PARA = "ក្រសួងនឹងរៀបចំ និងគ្រប់គ្រងឯកសាររដ្ឋបាលទាំងអស់ ឱ្យមានសណ្ដាប់ធ្នាប់ និងងាយស្រួលក្នុងការស្វែងរក ដោយប្រើប្រព័ន្ធលេខកូដរួមមួយ។"
TOPICS = ["គោលបំណង", "វិសាលភាព", "និយមន័យ", "ការដាក់លេខកូដ", "ការរក្សាទុក", "ការបំផ្លាញ", "ការត្រួតពិនិត្យ", "អនុប្បញ្ញត្តិ"]


def document(rng: random.Random) -> tuple[list[tuple[str, str, int, int]], dict]:
    title = "សេចក្តីណែនាំស្តីពីការគ្រប់គ្រងឯកសារ"
    topics = iter(rng.sample(TOPICS, 4))
    heads, pages = [(title, 0)], []
    article = 1
    for n, chapter in enumerate(("បទប្បញ្ញត្តិទូទៅ", "ការអនុវត្ត"), 1):
        num = str(n).translate(KHMER_DIGITS)
        body = (
            (f"<div class=muol style='font-size:34px;text-align:center'>{title}</div>" if n == 1 else "")
            + f"<div class=muol style='font-size:28px;text-align:center;margin:30px 0 6px'>ជំពូកទី {num}</div>"
            + f"<div class=c style='font-size:27px;font-weight:bold'>{chapter}</div>"
        )
        heads.append((f"ជំពូកទី {num} {chapter}", 1))
        for _ in range(2):
            head = f"មាត្រា {str(article).translate(KHMER_DIGITS)} {next(topics)}"
            heads.append((head, 2))
            body += f"<div style='font-weight:bold;font-size:27px;margin:26px 0 6px'>{head}</div>"
            body += f"<div style='text-indent:60px'>{PARA}</div>"
            article += 1
        page = f"""<div style="padding:110px 120px">
<div class=spec>គំរូ SPECIMEN</div>
<div class=c style="position:absolute;top:50px;left:0;right:0;font-size:20px;color:#444">{title}</div>
<div style="font-size:26px;line-height:1.95">{body}</div>
<div class=c style="position:absolute;bottom:60px;left:0;right:0;font-size:22px">ទំព័រ {num}</div></div>"""
        pages.append((f"p{n}", _page(page, *A4), *A4))
    return pages, {"kind": "document", "sections": heads}


KINDS = {"passport": passport, "id_card": id_card, "form": form, "table": table, "formula": formula, "document": document}


def find_chrome(given: str | None) -> str:
    for c in (given, os.environ.get("CHROME")):
        if c:
            return c
    caches = [Path.home() / "Library/Caches/ms-playwright", Path.home() / ".cache/ms-playwright"]
    found = sorted(p for c in caches if c.is_dir() for p in c.glob("chromium_headless_shell-*/*/chrome-headless-shell"))
    if not found:
        sys.exit("no Chromium: pass --chrome or set CHROME")
    return str(found[-1])


def render(chrome: str, page_html: str, width: int, height: int, dst: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "page.html"
        src.write_text(page_html, encoding="utf-8")
        subprocess.run(
            [
                chrome,
                "--headless",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                f"--window-size={width},{height}",
                "--virtual-time-budget=3000",
                f"--screenshot={dst}",
                src.as_uri(),
            ],
            check=True,
            capture_output=True,
        )


def make(out: Path, count: int, seed: int, chrome: str) -> None:
    rng = random.Random(seed)
    (out / "clean").mkdir(parents=True, exist_ok=True)
    truth = {}
    for kind, build in KINDS.items():
        for n in range(count):
            doc = f"{kind}-{n}"
            pages, t = build(rng)
            t["images"] = []
            for part, page_html, w, h in pages:
                name = f"{doc}-{part}.png"
                render(chrome, page_html, w, h, out / "clean" / name)
                t["images"].append(name)
            truth[doc] = t
            print(doc, flush=True)
    (out / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1))


def _jpeg(img: np.ndarray, quality: int) -> np.ndarray:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def degrade(img: np.ndarray, variant: str, rng: np.random.Generator) -> np.ndarray:
    """One variant of a clean page (BGR)."""
    h, w = img.shape[:2]
    if variant == "clean":
        return img
    if variant == "scan":
        m = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(-1.5, 1.5), 1.0)
        out = cv2.warpAffine(img, m, (w, h), borderValue=(236, 240, 242))
        out = (out.astype(np.float32) * np.array([0.93, 0.96, 0.98])).clip(0, 255).astype(np.uint8)
        return _jpeg(out, 70)
    if variant == "photo":
        bw, bh = int(w * 1.3), int(h * 1.3)
        desk = np.full((bh, bw, 3), (70, 95, 125), np.float32) + rng.normal(0, 10, (bh, bw, 1))
        x0, y0 = (bw - w) / 2, (bh - h) / 2
        j = 0.05 * min(w, h)
        dst = np.float32([[x0, y0], [x0 + w, y0], [x0 + w, y0 + h], [x0, y0 + h]]) + rng.uniform(-j, j, (4, 2)).astype(np.float32)
        m = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), dst)
        warped = cv2.warpPerspective(img, m, (bw, bh)).astype(np.float32)
        mask = cv2.warpPerspective(np.ones((h, w), np.float32), m, (bw, bh))[..., None]
        out = warped * mask + desk * (1 - mask)
        light = np.linspace(rng.uniform(0.7, 0.85), rng.uniform(1.0, 1.08), bw, dtype=np.float32)[None, :, None]
        out = cv2.GaussianBlur(out * light, (0, 0), 0.9) + rng.normal(0, 5, out.shape)
        return _jpeg(out.clip(0, 255).astype(np.uint8), 60)
    if variant == "low":
        return _jpeg(cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA), 55)
    if variant == "glare":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        cx, cy = rng.uniform(0.25, 0.75) * w, rng.uniform(0.15, 0.5) * h
        spot = np.exp(-(((xx - cx) / (0.18 * w)) ** 2 + ((yy - cy) / (0.12 * h)) ** 2))[..., None] * 0.75
        return _jpeg((img.astype(np.float32) * (1 - spot) + 255 * spot).clip(0, 255).astype(np.uint8), 80)
    raise ValueError(variant)


def norm(v) -> str:
    """For comparing: Khmer digits as ASCII, no spaces or punctuation, capitals, and subscript
    ដ as subscript ត (they look the same; the recogniser writes ត)."""
    s = str(v if v is not None else "").translate(str.maketrans("០១២៣៤៥៦៧៨៩", "0123456789")).replace("្ដ", "្ត")
    return re.sub(r"[\s៖:.\-,/()]", "", s).upper()


def score(t: dict, data: dict) -> list[tuple[str, bool, str]]:
    """Checks of one document: (what, right, detail)."""
    rows = [("kind", data["kind"] == t["kind"], f"{data['kind']} (want {t['kind']})")]
    if t["kind"] in ("passport", "id_card"):
        z = data.get("mrz") or {}
        rows.append(("mrz valid", bool(z.get("valid")), "valid" if z.get("valid") else str(z.get("checks"))))
        for k, want in t["fields"].items():
            got = data["fields"].get(k)
            rows.append((f"field {k}", norm(got) == norm(want), f"{got!r} (want {want!r})"))
    for want in t.get("pairs", []):
        got = next((p for p in data["pairs"] if norm(p["label"]) == norm(want["label"])), None)
        rows.append(
            (
                f"pair {want['label']}",
                got is not None and norm(got["value"]) == norm(want["value"]),
                f"{got and got['value']!r} (want {want['value']!r})",
            )
        )
        rows.append(
            (
                f"section of {want['label']}",
                got is not None and norm(got.get("section")) == norm(want["section"]),
                f"{got and got.get('section')!r}",
            )
        )
    if "table" in t:
        got = data["tables"][0]["rows"] if data["tables"] else []
        want = t["table"]
        for r, row in enumerate(want):
            for c, v in enumerate(row):
                g = got[r][c] if r < len(got) and c < len(got[r]) else None
                rows.append((f"cell {r},{c}", norm(g) == norm(v), f"{g!r} (want {v!r})"))
    if "formulas" in t:
        shown = [f for f in data["formulas"] if not f["inline"]]
        rows.append(("display formulas found", len(shown) == len(t["formulas"]), f"{len(shown)} (want {len(t['formulas'])})"))
        rows.append(
            ("formula numbers", sorted(f["number"] or "" for f in shown) == t["formulas"], str([f["number"] for f in shown]))
        )
    for title, level in t.get("sections", []):
        got = next((s for s in data["sections"] if norm(s["title"]) == norm(title)), None)
        rows.append(
            (f"heading {title}", got is not None and got["level"] == level, f"level {got and got['level']} (want {level})")
        )
    return rows


def run(out: Path, variants: list[str], scales: tuple[float, ...]) -> None:
    import anaksor
    from anaksor.fields import extract

    truth = json.loads((out / "truth.json").read_text())
    ocr = anaksor.OCR(regions=True)
    report: dict = {"anaksor": anaksor.__version__, "scales": list(scales), "variants": variants, "documents": {}}
    for variant in variants:
        vdir, rdir = out / variant, out / "results" / variant
        vdir.mkdir(parents=True, exist_ok=True)
        rdir.mkdir(parents=True, exist_ok=True)
        for doc, t in truth.items():
            rng = np.random.default_rng(zlib.crc32(f"{doc}/{variant}".encode()))
            pages = []
            for k, name in enumerate(t["images"]):
                img = degrade(cv2.imread(str(out / "clean" / name)), variant, rng)
                path = vdir / (Path(name).stem + (".png" if variant == "clean" else ".jpg"))
                if variant != "clean":
                    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
                page = ocr(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), scales=scales)
                page["page"] = k + 1
                pages.append(page)
            data = extract(pages)
            (rdir / f"{doc}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
            rows = score(t, data)
            report["documents"].setdefault(doc, {})[variant] = [{"check": c, "ok": ok, "detail": d} for c, ok, d in rows]
            print(variant, doc, f"{sum(ok for _, ok, _ in rows)}/{len(rows)}", flush=True)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    (out / "report.md").write_text(markdown(report))


def markdown(report: dict) -> str:
    variants = report["variants"]
    docs = report["documents"]
    kinds = sorted({d.rsplit("-", 1)[0] for d in docs}, key=list(KINDS).index)
    lines = [
        f"# anaksor {report['anaksor']} on synthetic documents",
        "",
        f"Made-up documents (tools/synthetic.py), read with `OCR(regions=True)`, detection scales {report['scales']}, then "
        "`anaksor.fields.extract`. A cell: checks passed, and in brackets the documents with every check right.",
        "",
        "| Kind | " + " | ".join(variants) + " |",
        "|---|" + "---|" * len(variants),
    ]
    for kind in kinds:
        cells = []
        for v in variants:
            runs = [docs[d][v] for d in docs if d.rsplit("-", 1)[0] == kind and v in docs[d]]
            ok = sum(r["ok"] for run_ in runs for r in run_)
            n = sum(len(run_) for run_ in runs)
            whole = sum(all(r["ok"] for r in run_) for run_ in runs)
            cells.append(f"{100 * ok / max(n, 1):.0f}% ({whole}/{len(runs)})")
        lines.append(f"| {kind} | " + " | ".join(cells) + " |")
    for kind in ("passport", "id_card"):
        names = [r["check"] for d in docs if d.rsplit("-", 1)[0] == kind for r in next(iter(docs[d].values()))]
        names = list(dict.fromkeys(names))
        if not names:
            continue
        lines += [
            "",
            f"## {kind}: right per field",
            "",
            "| Check | " + " | ".join(variants) + " |",
            "|---|" + "---|" * len(variants),
        ]
        for name in names:
            cells = []
            for v in variants:
                got = [
                    r["ok"]
                    for d in docs
                    if d.rsplit("-", 1)[0] == kind and v in docs[d]
                    for r in docs[d][v]
                    if r["check"] == name
                ]
                cells.append(f"{sum(got)}/{len(got)}")
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "## Failures", ""]
    for d, by_variant in docs.items():
        for v, rows in by_variant.items():
            for r in rows:
                if not r["ok"]:
                    lines.append(f"- {d} / {v}: {r['check']}: {r['detail']}")
    return "\n".join(lines) + "\n"


def samples(out: Path, dst: Path) -> None:
    truth = json.loads((out / "truth.json").read_text())
    dst.mkdir(parents=True, exist_ok=True)
    for kind in KINDS:
        doc = f"{kind}-0"
        if doc not in truth:
            continue
        for variant in ("clean", "photo"):
            for name in truth[doc]["images"]:
                stem = Path(name).stem
                src = out / variant / (stem + (".png" if variant == "clean" else ".jpg"))
                img = cv2.imread(str(src))
                scale = min(1.0, 1100 / max(img.shape[:2]))
                img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(dst / f"{stem}.{variant}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 78])
            shutil.copy(out / "results" / variant / f"{doc}.json", dst / f"{doc}.{variant}.json")
    shutil.copy(out / "report.md", dst / "report.md")


ROLE_COLOR = {"title": "#15803d", "header": "#ea580c", "footer": "#ea580c", "page_number": "#ea580c", "caption": "#0d9488"}
TYPE_COLOR = {"table": "#2563eb", "figure": "#c026d3", "formula": "#9333ea", "text": "#64748b"}
NAMES = {
    "passport": "passport",
    "id_card": "ID card, front and back",
    "form": "form",
    "table": "invoice",
    "formula": "page with formulas",
    "document": "two-page document",
}
FIGURE_CSS = """
body { margin: 0; background: #fff; font: 19px/1.45 -apple-system, 'Helvetica Neue', Arial, 'Khmer OS Siemreap', sans-serif;
       color: #0f172a; }
.wrap { padding: 28px 32px; width: 1536px; box-sizing: border-box; }
.top { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 18px; }
.top b { font-size: 24px; } .top code { font-size: 22px; background: #f1f5f9; padding: 3px 10px; border-radius: 6px; }
.cols { display: flex; gap: 32px; align-items: flex-start; }
.left { width: 860px; display: flex; gap: 14px; flex-shrink: 0; align-items: flex-start; }
.left.stack { flex-direction: column; } .left > * { flex: 1; min-width: 0; }
.shot { position: relative; border: 1px solid #cbd5e1; } .shot img { display: block; width: 100%; }
.shot svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.right { flex: 1; min-width: 0; }
h3 { font-size: 17px; text-transform: uppercase; letter-spacing: .06em; color: #475569; margin: 0 0 8px; }
h3 + * { margin-bottom: 20px; }
table.kv { border-collapse: collapse; width: 100%; }
table.kv td { border-bottom: 1px solid #e2e8f0; padding: 5px 6px; vertical-align: top; word-break: break-word; }
td.k { color: #475569; font-family: ui-monospace, Menlo, monospace; font-size: 16px; width: 36%; }
.badge { font-size: 14px; padding: 1px 8px; border-radius: 10px; white-space: nowrap; }
.mrz { background: #dcfce7; color: #166534; } .printed { background: #e0e7ff; color: #3730a3; }
.zone { background: #fef3c7; color: #92400e; }
.ok { color: #166534; } .warn { color: #b45309; }
table.cells { border-collapse: collapse; width: 100%; font-size: 17px; }
table.cells td { border: 1px solid #94a3b8; padding: 4px 8px; }
table.cells tr:first-child td { background: #f1f5f9; font-weight: 600; }
.sec { font-weight: 600; margin: 10px 0 4px; }
.legend span { display: inline-block; margin-right: 14px; font-size: 15px; }
.legend i { display: inline-block; width: 12px; height: 12px; border: 2px solid; margin-right: 5px; vertical-align: -1px; }
"""


def _color(block: dict) -> str:
    return ROLE_COLOR.get(block.get("role") or "") or TYPE_COLOR.get(block.get("type") or "", "#64748b")


def _points(quad) -> str:
    if len(quad) == 4 and not isinstance(quad[0], (list, tuple)):
        x0, y0, x1, y1 = quad
        quad = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return " ".join(f"{x},{y}" for x, y in quad)


def _shot(img: np.ndarray, page: dict) -> str:
    import base64

    h, w = img.shape[:2]
    stroke = max(2.0, w / 450)
    x0, y0, x1, y1 = 0, 0, w, h
    if h > w and page["lines"]:
        pts = np.array([p for line in page["lines"] for q in (line.get("quads") or [line["box"]]) for p in q], float)
        m = 0.04 * h
        x0, y0 = int(max(0, pts[:, 0].min() - m)), int(max(0, pts[:, 1].min() - m))
        x1, y1 = int(min(w, pts[:, 0].max() + m)), int(min(h, pts[:, 1].max() + m))
    shapes = []
    for b in page["blocks"]:
        if b.get("type") in ("table", "figure", "formula"):
            c, width = _color(b), stroke * 1.6
            shapes.append(
                f'<polygon points="{_points(b["box"])}" fill="{c}" fill-opacity="0.07" stroke="{c}" stroke-width="{width}"/>'
            )
    for line in page["lines"]:
        b = page["blocks"][line["block"]] if line.get("block") is not None else {}
        for q in line.get("quads") or [line["box"]]:
            shapes.append(f'<polygon points="{_points(q)}" fill="none" stroke="{_color(b)}" stroke-width="{stroke}"/>')
    ok, buf = cv2.imencode(".jpg", img[y0:y1, x0:x1], [cv2.IMWRITE_JPEG_QUALITY, 90])
    src = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
    svg = f'<svg viewBox="{x0} {y0} {x1 - x0} {y1 - y0}" preserveAspectRatio="none">{"".join(shapes)}</svg>'
    return f'<div class=shot><img src="{src}">{svg}</div>'


def _e(v) -> str:
    return html.escape("" if v is None else str(v))


def _warnings_html(data: dict) -> str:
    if not data["warnings"]:
        return "<div class=ok>none</div>"
    items = []
    for w in data["warnings"]:
        rest = ", ".join(f"{k} {_e(v)}" for k, v in w.items() if k != "code")
        items.append(f"<div class=warn><b>{_e(w['code'])}</b>{' · ' + rest if rest else ''}</div>")
    return "<div>" + "".join(items) + "</div>"


def _card_html(data: dict) -> str:
    zone = data.get("mrz")
    if zone:
        bad = [f"{k} {'unreadable' if v is None else 'wrong'}" for k, v in zone["checks"].items() if v is not True]
        state = "every check digit holds" if zone["valid"] else ", ".join(bad)
        head = f"<div class={'ok' if zone['valid'] else 'warn'}>{zone['format']} · {state}</div>"
    else:
        head = "<div class=warn>not found</div>"
    rows = []
    for name, d in data["details"].items():
        if d["source"] == "mrz":
            proven = d["check"] is True or (d["check"] is None and zone and zone["valid"])
            badge = "<span class='badge mrz'>zone ✓</span>" if proven else "<span class='badge zone'>zone</span>"
        else:
            badge = "<span class='badge printed'>printed</span>"
        rows.append(f"<tr><td class=k>{_e(name)}</td><td>{_e(d['value'])}</td><td>{badge}</td></tr>")
    return (
        f"<h3>Machine-readable zone</h3>{head}"
        f"<h3>fields</h3><table class=kv>{''.join(rows)}</table>"
        f"<h3>warnings</h3>{_warnings_html(data)}"
    )


def _form_html(data: dict) -> str:
    out, section = [], object()
    for p in data["pairs"]:
        if p["section"] != section:
            if out:
                out.append("</table>")
            section = p["section"]
            out.append(f"<div class=sec>{_e(section)}</div><table class=kv>")
        out.append(f"<tr><td class=k>{_e(p['label'])}</td><td>{_e(p['value'])}</td></tr>")
    return "<h3>pairs, by section</h3><div>" + "".join(out) + "</table></div>"


def _table_html(data: dict) -> str:
    parts = []
    for t in data["tables"]:
        rows = "".join("<tr>" + "".join(f"<td>{_e(c)}</td>" for c in row) + "</tr>" for row in t["rows"])
        parts.append(f"<table class=cells>{rows}</table>")
    pairs = "".join(f"<tr><td class=k>{_e(p['label'])}</td><td>{_e(p['value'])}</td></tr>" for p in data["pairs"])
    return f"<h3>tables</h3><div>{''.join(parts)}</div><h3>pairs</h3><table class=kv>{pairs}</table>"


def _outline_html(data: dict) -> str:
    rows = "".join(
        f"<div style='padding-left:{22 * (s['level'] or 0)}px'>{_e(s['title'])} "
        f"<span class='badge printed'>level {_e(s['level'])} · page {_e(s['page'])}</span></div>"
        for s in data["sections"]
    )
    return f"<h3>sections</h3><div>{rows}</div>"


def _formula_html(data: dict) -> str:
    rows = "".join(
        f"<tr><td class=k>{'inline' if f['inline'] else 'display'}</td><td>number {_e(f['number'])}</td>"
        f"<td>box {_e(', '.join(str(round(v)) for v in f['box']))}</td></tr>"
        for f in data["formulas"]
    )
    return f"<h3>formulas</h3><table class=kv>{rows}</table>" + _outline_html(data)


PANELS = {
    "passport": _card_html,
    "id_card": _card_html,
    "form": _form_html,
    "table": _table_html,
    "formula": _formula_html,
    "document": _outline_html,
}
CAPTIONS = {
    "clean": "as made",
    "scan": "scanned",
    "photo": "photographed on a desk",
    "low": "half resolution",
    "glare": "with glare",
}


def figures(out: Path, dst: Path, variant: str, chrome: str) -> None:
    import anaksor
    from anaksor.fields import extract

    truth = json.loads((out / "truth.json").read_text())
    ocr = anaksor.OCR(regions=True)
    dst.mkdir(parents=True, exist_ok=True)
    legend = "".join(
        f"<span><i style='border-color:{c}'></i>{n}</span>"
        for n, c in (
            ("text", "#64748b"),
            ("title", "#15803d"),
            ("header / footer", "#ea580c"),
            ("table", "#2563eb"),
            ("formula", "#9333ea"),
        )
    )
    for kind, panel in PANELS.items():
        doc = f"{kind}-0"
        rng = np.random.default_rng(zlib.crc32(f"{doc}/{variant}".encode()))
        shots, pages, landscape = [], [], True
        for k, name in enumerate(truth[doc]["images"]):
            img = degrade(cv2.imread(str(out / "clean" / name)), variant, rng)
            page = ocr(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            page["page"] = k + 1
            pages.append(page)
            shots.append(_shot(img, page))
            landscape = landscape and img.shape[1] > img.shape[0]
        data = extract(pages)
        body = (
            f"<div class=wrap><div class=top><b>Made-up {NAMES[kind]}, {CAPTIONS[variant]}"
            f"{'' if landscape else ' (cropped to its text)'}</b>"
            f'<code>anaksor.fields.extract → kind: "{_e(data["kind"])}"</code></div>'
            f"<div class=cols><div><div class='left{' stack' if landscape else ''}'>{''.join(shots)}</div>"
            f"<div class=legend style='margin-top:10px'>{legend}</div></div>"
            f"<div class=right>{panel(data)}</div></div></div>"
        )
        page_html = f"<!doctype html><meta charset=utf-8><style>{FIGURE_CSS}</style>{body}"
        png = dst / f"fields-{kind}.png"
        render(chrome, page_html, 1536, 2400, png)
        img = cv2.imread(str(png))
        ink = np.where((img < 250).any(axis=(1, 2)))[0]
        img = img[: min(img.shape[0], int(ink.max()) + 28)] if len(ink) else img
        cv2.imwrite(str(dst / f"fields-{kind}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 84])
        png.unlink()
        print(kind, data["kind"], img.shape[:2], flush=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("out", type=Path)
    m.add_argument("--count", type=int, default=5)
    m.add_argument("--seed", type=int, default=0)
    m.add_argument("--chrome")
    r = sub.add_parser("run")
    r.add_argument("out", type=Path)
    r.add_argument("--variants", default=",".join(VARIANTS))
    r.add_argument("--scales", default="1.0")
    s = sub.add_parser("samples")
    s.add_argument("out", type=Path)
    s.add_argument("dst", type=Path)
    f = sub.add_parser("figures")
    f.add_argument("out", type=Path)
    f.add_argument("dst", type=Path)
    f.add_argument("--variant", default="photo", choices=VARIANTS)
    f.add_argument("--chrome")
    a = p.parse_args()
    if a.cmd == "make":
        make(a.out, a.count, a.seed, find_chrome(a.chrome))
    elif a.cmd == "run":
        run(a.out, a.variants.split(","), tuple(float(x) for x in a.scales.split(",")))
    elif a.cmd == "figures":
        figures(a.out, a.dst, a.variant, find_chrome(a.chrome))
    else:
        samples(a.out, a.dst)


if __name__ == "__main__":
    main()
