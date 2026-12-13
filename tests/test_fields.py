"""Fields: machine-readable zones, label: value pairs, cards, forms, tables, formulas, outline."""

import datetime

from conftest import rect

from anaksor import fields
from anaksor.fields import cards, mrz, outline, pairs, tables

W, H = 1000, 1400

TD3 = ["P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<", "L898902C36UTO7408122F1204159ZE184226B<<<<<10"]
TD1 = ["I<UTOD231458907<<<<<<<<<<<<<<<", "7408122F1204159UTO<<<<<<<<<<<6", "ERIKSSON<<ANNA<MARIA<<<<<<<<<<"]


def _line(text, x0, y0, x1, y1, parts=None):
    """A line; ``parts``: [(text, x0, x1)], each with its own box on the line's height."""
    parts = parts or [(text, x0, x1)]
    return {
        "text": text,
        "box": rect(x0, y0, x1, y1),
        "parts": [p[0] for p in parts],
        "quads": [rect(a, y0, b, y1) for _, a, b in parts],
    }


def _page(lines, groups, **extra):
    """``groups``: [(line indices, type, role)]; each block's box is its lines' box."""
    blocks = []
    for idx, kind, role in groups:
        xs = [p[0] for i in idx for p in lines[i]["box"]]
        ys = [p[1] for i in idx for p in lines[i]["box"]]
        blocks.append({"type": kind, "role": role, "lines": list(idx), "box": rect(min(xs), min(ys), max(xs), max(ys))})
    return {"lines": lines, "blocks": blocks, "width": W, "height": H, **extra}


def _text_page(rows, **extra):
    """One text block per line: [(text, x0, y0, x1, role)]."""
    lines = [_line(t, x0, y0, x1, y0 + 30) for t, x0, y0, x1, _ in rows]
    return _page(lines, [([i], "text", r[4]) for i, r in enumerate(rows)], **extra)


def test_check_digits_and_td3():
    assert mrz.check_digit("L898902C3") == "6" and mrz.check_digit("740812") == "2"
    fmt, lines, idx = mrz.find(["REPUBLIC OF UTOPIA", *TD3])
    assert fmt == "TD3" and idx == [1, 2]
    z = mrz.parse(fmt, lines)
    assert z["valid"] and z["surname"] == "ERIKSSON" and z["given_names"] == "ANNA MARIA"
    assert (z["document_number"], z["birth_date"], z["expiry_date"], z["sex"]) == ("L898902C3", "1974-08-12", "2012-04-15", "F")
    assert z["optional"] == "ZE184226B"


def test_td1_with_misreads():
    read = ["T<UTOD23I458907<<<<<<<<<<<<<{<", "74O8122F1204159UTO<<<<<<<<<<<6", "ERIKSSON<<ANNA<MARIA<<<<<<<<<<"]
    z = mrz.parse(*mrz.find(read)[:2])
    assert z["document_code"] == "I" and z["document_number"] == "D23145890"
    assert z["birth_date"] == "1974-08-12" and z["valid"]
    broken = mrz.parse("TD1", [TD1[0].replace("D231", "D232"), *TD1[1:]])
    assert not broken["checks"]["number"] and not broken["valid"]
    assert mrz.find(["a short line", "ថ្ងៃខែឆ្នាំកំណើត 15.01.1990 ភេទ ស្រី"]) is None


def test_fillers_read_wrong():
    collapsed = ["PUTOERIKSSON<ANNA<MARIA<<<<<<<<<<<<<<<<<<<", TD3[1]]
    fmt, lines, _ = mrz.find(collapsed)
    z = mrz.parse(fmt, lines)
    assert fmt == "TD3" and z["valid"] and (z["document_code"], z["issuing_country"]) == ("P", "UTO")
    assert (z["surname"], z["given_names"], z["names_certain"]) == ("ERIKSSON", "ANNA MARIA", False)

    garbled = ["I<UTOD231458907<<<<<<<<<<<<", "7408122F1204159UTO<<tttttt6", "ERIKSSON<<ANNA<MARIA<<<<<{"]
    fmt, lines, _ = mrz.find(garbled)
    z = mrz.parse(fmt, lines)
    assert fmt == "TD1" and z["valid"] and z["document_number"] == "D23145890" and z["names_certain"]
    unreadable = mrz.parse(*mrz.find([garbled[0], "7408122F1204159UTO<<tttttttt)", garbled[2]])[:2])
    assert unreadable["checks"]["composite"] is None and unreadable["checks"]["number"] is True
    assert not unreadable["valid"]
    assert mrz.find(["This guide sets out how offices keep their records", "Passport No.: K64759382 and more"]) is None


def test_verdicts_and_warnings():
    page = _text_page(
        [
            ("PASSPORT", 300, 40, 700, "title"),
            ("Surname: ERIKSSON", 100, 100, 500, "text"),
            ("Given names: ANNA MARIA", 100, 140, 500, "text"),
            ("Date of birth: 13 AUG 1974", 100, 180, 500, "text"),
            ("PUTOERIKSSON<ANNA<MARIA<<<<<<<<<<<<<<<<<<<", 100, 900, 900, "text"),
            (TD3[1], 100, 940, 900, "text"),
        ]
    )
    data = fields.extract(page, today=datetime.date(2026, 12, 13))
    d = data["details"]
    assert data["schema"] == 1 and data["kind"] == "passport"
    assert d["surname"]["source"] == "printed" and d["surname"]["agree"] is True
    assert d["birth_date"] == {
        "value": "1974-08-12",
        "source": "mrz",
        "printed": "1974-08-13",
        "mrz": "1974-08-12",
        "check": True,
        "agree": False,
        "score": None,
    }
    codes = [(w["code"], w.get("field") or w.get("check")) for w in data["warnings"]]
    assert ("fields_disagree", "birth_date") in codes and ("expired", None) in codes
    assert not any(c in ("names_guessed", "missing", "no_mrz") for c, _ in codes)
    assert data["fields"]["given_names"] == "ANNA MARIA" and data["fields"]["nationality"] == "UTO"

    for line, score in zip(page["lines"], (0.99, 0.6, 0.99, 0.99, 0.5, 0.5)):
        line["rec_score"] = score
    data = fields.extract(page, today=datetime.date(2026, 12, 13))
    low = [w["field"] for w in data["warnings"] if w["code"] == "low_confidence"]
    assert data["details"]["birth_date"]["score"] == 0.5 and low == ["surname"]


def test_split_pairs():
    assert pairs.split_pairs("ប្រភេទ / Type: P   លេខកូដប្រទេស / Code: UTO") == [("ប្រភេទ / Type", "P"), ("លេខកូដប្រទេស / Code", "UTO")]
    assert pairs.split_pairs("ឈ្មោះ៖ សុខ សុភា") == [("ឈ្មោះ", "សុខ សុភា")]
    assert pairs.split_pairs("Name: SOK  Sex: F") == [("Name", "SOK"), ("Sex", "F")]
    assert pairs.split_pairs("ហត្ថលេខា: ..........") == [("ហត្ថលេខា", "")]
    assert pairs.split_pairs("Account ........ 0012 345") == [("Account", "0012 345")]
    assert pairs.split_pairs("The applicant agrees to the terms set out below:") == []
    assert pairs.split_pairs("see https://example.com") == []
    assert pairs.split_pairs("x = b: 2") == []


def test_page_pairs_partner_and_wrap():
    lines = [
        _line("ភេទ", 100, 100, 160, 130),
        _line("អាសយដ្ឋាន: ផ្ទះលេខ ១២ ផ្លូវ ២៧១", 100, 150, 600, 180),
        _line("រាជធានីភ្នំពេញ", 240, 185, 450, 215),
        _line("ស្រី", 400, 102, 450, 128),
        _line("Name", 100, 240, 170, 270, parts=[("Name", 100, 170), ("SOK SOPHEA", 400, 560)]),
    ]
    page = _page(lines, [([0], "text", "text"), ([1, 2], "text", "text"), ([3], "text", "text"), ([4], "text", "text")])
    got = [(p["label"], p["value"], p["lines"]) for p in pairs.page_pairs(page)]
    assert got == [
        ("ភេទ", "ស្រី", [0, 3]),
        ("អាសយដ្ឋាន", "ផ្ទះលេខ ១២ ផ្លូវ ២៧១ រាជធានីភ្នំពេញ", [1, 2]),
        ("Name", "SOK SOPHEA", [4]),
    ]


def test_card_labels():
    assert cards.field_of("នាមត្រកូល / Surname") == "surname"
    assert cards.field_of("កិនភាគ") == "marks"
    assert cards.field_of("Date of expiry") == "expiry_date"
    assert cards.field_of("ពណ៌សម្បុរ") is None


def test_id_card_front_and_back():
    front = _text_page(
        [
            ("អត្តសញ្ញាណប័ណ្ណសញ្ជាតិខ្មែរ", 300, 40, 700, "title"),
            ("012345678", 700, 90, 900, "text"),
            ("គោត្តនាមនិងនាម: សុខ សុភា", 100, 140, 600, "text"),
            ("SOK SOPHEA", 100, 180, 400, "text"),
            ("ថ្ងៃខែឆ្នាំកំណើត: ១៥.០១.១៩៩០", 100, 220, 600, "text"),
            ("ភេទៈ ស្រី", 100, 260, 300, "text"),
            ("កម្ពស់: 160 ស.ម", 100, 300, 400, "text"),
            ("សុពលភាព: 01.02.2021 ដល់ថ្ងៃ 31.01.2031", 100, 340, 800, "text"),
        ]
    )
    back = _text_page(
        [
            ("IDKHM0123456784<<<<<<<<<<<<<<<", 100, 900, 900, "text"),
            ("9001158F3101311KHM<<<<<<<<<<<8", 100, 940, 900, "text"),
            ("SOK<<SOPHEA<<<<<<<<<<<<<<<<<<<", 100, 980, 900, "text"),
        ]
    )
    data = fields.extract([front, back])
    f = data["fields"]
    assert data["kind"] == "id_card" and data["mrz"]["valid"]
    assert f["name"] == "សុខ សុភា" and f["name_latin"] == "SOK SOPHEA"
    assert (f["birth_date"], f["sex"], f["height_cm"]) == ("1990-01-15", "F", 160)
    assert (f["issue_date"], f["expiry_date"]) == ("2021-02-01", "2031-01-31")
    assert (f["document_number"], f["surname"], f["given_names"], f["nationality"]) == ("012345678", "SOK", "SOPHEA", "KHM")


def test_passport_without_a_readable_zone():
    page = _text_page(
        [
            ("PASSPORT", 300, 40, 700, "title"),
            ("Surname: SOK", 100, 100, 500, "text"),
            ("Given names: SOPHEA", 100, 140, 500, "text"),
            ("Date of birth: 15 JAN 1990", 100, 180, 500, "text"),
            ("P<KHMSOK<<SOPH", 100, 900, 400, "text"),
        ]
    )
    data = fields.extract(page)
    assert data["kind"] == "passport" and data["mrz"] is None
    assert data["fields"] == {"surname": "SOK", "given_names": "SOPHEA", "birth_date": "1990-01-15"}


def test_form_with_sections():
    page = _text_page(
        [
            ("ពាក្យស្នើសុំបើកគណនី", 300, 40, 700, "title"),
            ("ផ្នែកទី១ ព័ត៌មានផ្ទាល់ខ្លួន", 100, 100, 500, "text"),
            ("ឈ្មោះ៖ សុខ សុភា", 100, 140, 500, "text"),
            ("លេខអត្តសញ្ញាណប័ណ្ណ: 012345678", 100, 180, 700, "text"),
            ("ផ្នែកទី២ ព័ត៌មានការងារ", 100, 240, 500, "text"),
            ("មុខរបរ៖ គ្រូបង្រៀន", 100, 280, 500, "text"),
            ("ប្រាក់ចំណូលប្រចាំខែ: ៨០០ ដុល្លារ", 100, 320, 600, "text"),
        ]
    )
    data = fields.extract(page)
    assert data["kind"] == "form" and data["fields"] == {}
    got = [(p["section"], p["label"], p["value"]) for p in data["pairs"]]
    assert got == [
        ("ផ្នែកទី១ ព័ត៌មានផ្ទាល់ខ្លួន", "ឈ្មោះ", "សុខ សុភា"),
        ("ផ្នែកទី១ ព័ត៌មានផ្ទាល់ខ្លួន", "លេខអត្តសញ្ញាណប័ណ្ណ", "012345678"),
        ("ផ្នែកទី២ ព័ត៌មានការងារ", "មុខរបរ", "គ្រូបង្រៀន"),
        ("ផ្នែកទី២ ព័ត៌មានការងារ", "ប្រាក់ចំណូលប្រចាំខែ", "៨០០ ដុល្លារ"),
    ]
    assert [(s["title"], s["level"]) for s in data["sections"]] == [
        ("ពាក្យស្នើសុំបើកគណនី", 0),
        ("ផ្នែកទី១ ព័ត៌មានផ្ទាល់ខ្លួន", 1),
        ("ផ្នែកទី២ ព័ត៌មានការងារ", 1),
    ]


def test_heading_first_in_a_block():
    lines = [_line("ផ្នែកទី២ ព័ត៌មានការងារ", 100, 100, 500, 130), _line("មុខរបរ៖ គ្រូបង្រៀន", 100, 140, 500, 170)]
    s = outline.sections([_page(lines, [([0, 1], "text", "text")])])
    assert [(x["title"], x["text"]) for x in s] == [("ផ្នែកទី២ ព័ត៌មានការងារ", "មុខរបរ៖ គ្រូបង្រៀន")]


def test_outline_over_pages():
    one = _text_page(
        [
            ("សេចក្តីណែនាំ", 300, 20, 700, "text"),
            ("ជំពូកទី ១", 400, 150, 600, "title"),
            ("បទប្បញ្ញត្តិទូទៅ", 350, 190, 650, "title"),
            ("មាត្រា ១ គោលបំណង", 100, 250, 500, "title"),
            ("ក្រសួងនឹងរៀបចំឯកសារ។", 100, 290, 900, "text"),
            ("1.1 Scope", 100, 340, 400, "title"),
            ("It applies to every unit.", 100, 380, 900, "text"),
            ("ទំព័រ ១", 450, 1350, 550, "page_number"),
        ]
    )
    two = _text_page(
        [
            ("សេចក្តីណែនាំ", 300, 22, 700, "text"),
            ("មាត្រា ២ វិសាលភាព", 100, 150, 500, "text"),
            ("ចំពោះគ្រប់អង្គភាព។", 100, 190, 900, "text"),
        ]
    )
    got = [(s["title"], s["level"], s["page"], s["text"]) for s in outline.sections([one, two])]
    assert got == [
        ("ជំពូកទី ១ បទប្បញ្ញត្តិទូទៅ", 1, 1, ""),
        ("មាត្រា ១ គោលបំណង", 2, 1, "ក្រសួងនឹងរៀបចំឯកសារ។"),
        ("1.1 Scope", 3, 1, "It applies to every unit."),
        ("មាត្រា ២ វិសាលភាព", 2, 2, "ចំពោះគ្រប់អង្គភាព។"),
    ]
    assert fields.extract([one, two])["kind"] == "document"


def test_table_from_parts_and_html():
    cells = [("ល.រ", 100, 160), ("ឈ្មោះ", 200, 400), ("ចំណូល", 450, 600)]
    rows = [
        _line(" ".join(c[0] for c in cells), 100, 100, 600, 130, parts=cells),
        _line("១ ក្រុមហ៊ុន អេ ១២.៥០០", 100, 140, 600, 170, parts=[("១", 110, 130), ("ក្រុមហ៊ុន អេ", 210, 350), ("១២.៥០០", 470, 560)]),
        _line("២ ៩.២៨០", 100, 180, 600, 210, parts=[("២", 110, 130), ("៩.២៨០", 470, 560)]),
    ]
    page = _page(rows, [([0, 1, 2], "table", None)])
    got = tables.page_tables(page, page["blocks"])
    assert got[0]["rows"] == [["ល.រ", "ឈ្មោះ", "ចំណូល"], ["១", "ក្រុមហ៊ុន អេ", "១២.៥០០"], ["២", "", "៩.២៨០"]]

    wrapped = [
        _line("៤ ប្ល៊ែកវែល ១.២៨៩", 100, 300, 600, 330, parts=[("៤", 110, 130), ("ប្ល៊ែកវែល", 210, 350), ("១.២៨៩", 470, 560)]),
        _line("(ខេមបូឌា) ឯ.ក", 200, 325, 360, 355, parts=[("(ខេមបូឌា) ឯ.ក", 210, 360)]),
        _line("៥ អេសធី ៤៣៧", 100, 400, 600, 430, parts=[("៥", 110, 130), ("អេសធី", 210, 300), ("៤៣៧", 470, 560)]),
        _line("សរុប", 200, 440, 300, 470, parts=[("សរុប", 210, 300)]),
    ]
    long = _page(rows + wrapped, [([0, 1, 2, 3, 4, 5, 6], "table", None)])
    assert tables.page_tables(long, long["blocks"])[0]["rows"][3:] == [
        ["៤", "ប្ល៊ែកវែល\n(ខេមបូឌា) ឯ.ក", "១.២៨៩"],
        ["៥", "អេសធី", "៤៣៧"],
        ["", "សរុប", ""],
    ]

    html = "<table><tr><td colspan=2>A</td><td>B</td></tr><tr><td>1</td><td>2</td><td>3</td></tr></table>"
    page["tables"] = [{"box": [100, 100, 600, 210], "html": html}]
    assert tables.page_tables(page, page["blocks"])[0]["rows"] == [["A", "", "B"], ["1", "2", "3"]]


def test_formulas():
    lines = [
        _line("សមីការ", 100, 60, 400, 90),
        _line("x = 2a (1)", 300, 120, 900, 160, parts=[("x = 2a", 300, 500), ("(1)", 850, 900)]),
        _line("បើ Δ > 0 នោះមានឫសពីរ", 100, 200, 900, 230),
    ]
    page = _page(lines, [([0], "text", "text"), ([1], "formula", None), ([2], "text", "text")])
    page["blocks"].append({"type": "formula", "role": None, "lines": [], "box": rect(160, 200, 240, 230)})
    got = fields.extract(page)["formulas"]
    assert [(f["number"], f["ocr_text"], f["inline"], f["latex"]) for f in got] == [
        ("1", "x = 2a", False, None),
        (None, "", True, None),
    ]
    assert fields.extract(page)["pairs"] == []


def test_times_and_values_in_the_next_part():
    assert pairs.split_pairs("ចាប់ពីម៉ោង ៧:៣០ ព្រឹក") == []
    assert pairs.split_pairs("ម៉ោង៖ ៧:៣០") == [("ម៉ោង", "៧:៣០")]
    lines = [
        _line("កាលបរិច្ឆេទ៖ 13.12.2026", 100, 100, 700, 130, parts=[("កាលបរិច្ឆេទ៖", 100, 300), ("13.12.2026", 470, 700)]),
        _line("Date of birth: 15 JAN 1990", 100, 140, 700, 170, parts=[("Date of birth:", 100, 300), ("15 JAN 1990", 470, 700)]),
        _line(
            "Account ...... 0012 Sex: F",
            100,
            180,
            900,
            210,
            parts=[("Account ......", 100, 300), ("0012", 470, 600), ("Sex: F", 700, 900)],
        ),
    ]
    page = _page(lines, [([0, 1, 2], "text", "text")])
    assert [(p["label"], p["value"]) for p in pairs.page_pairs(page)] == [
        ("កាលបរិច្ឆេទ", "13.12.2026"),
        ("Date of birth", "15 JAN 1990"),
        ("Account", "0012"),
        ("Sex", "F"),
    ]


def test_dates_and_phone_numbers_are_no_headings():
    page = _text_page(
        [
            ("ក. ព័ត៌មានផ្ទាល់ខ្លួន", 100, 100, 500, "text"),
            ("១២ មេសា ១៩៩៨", 100, 140, 500, "text"),
            ("012 345 678", 100, 180, 500, "text"),
            ("13.12.2026 ថ្ងៃប្រជុំ", 100, 220, 500, "text"),
            ("ខ. ការងារ", 100, 280, 500, "text"),
            ("1. Scope", 100, 320, 500, "text"),
            ("1.2. Terms", 100, 360, 500, "text"),
        ]
    )
    assert [(s["title"], s["level"]) for s in outline.sections([page])] == [
        ("ក. ព័ត៌មានផ្ទាល់ខ្លួន", 1),
        ("ខ. ការងារ", 1),
        ("1. Scope", 2),
        ("1.2. Terms", 3),
    ]


def test_section_in_its_own_column():
    page = _text_page(
        [
            ("ក. ព័ត៌មានផ្ទាល់ខ្លួន", 60, 100, 450, "text"),
            ("ឈ្មោះ៖ ចាន់ សុភា", 60, 140, 450, "text"),
            ("ភេទ៖ ស្រី", 60, 180, 450, "text"),
            ("ខ. ការងារ", 550, 100, 940, "text"),
            ("ស្ថាប័ន៖ សាកលវិទ្យាល័យ", 550, 140, 940, "text"),
            ("តួនាទី៖ និស្សិត", 550, 180, 940, "text"),
        ]
    )
    got = [(p["label"], p["section"]) for p in fields.extract(page)["pairs"]]
    assert got == [
        ("ឈ្មោះ", "ក. ព័ត៌មានផ្ទាល់ខ្លួន"),
        ("ភេទ", "ក. ព័ត៌មានផ្ទាល់ខ្លួន"),
        ("ស្ថាប័ន", "ខ. ការងារ"),
        ("តួនាទី", "ខ. ការងារ"),
    ]


def test_letters_and_invoices_are_no_forms():
    letter = _text_page(
        [
            ("សេចក្តីជូនដំណឹង", 300, 100, 700, "title"),
            ("អគ្គនាយកដ្ឋានសូមជូនដំណឹងដល់សាលារៀនទាំងអស់។", 100, 200, 900, "text"),
            ("អាសយដ្ឋាន៖ មហាវិថីព្រះនរោត្តម", 100, 1250, 600, "footer"),
            ("Address: Preah Norodom Blvd", 100, 1285, 600, "footer"),
            ("ទូរសព្ទ៖ 023 123 456", 600, 1250, 900, "footer"),
            ("Email: info@example.edu.kh", 600, 1285, 900, "footer"),
        ]
    )
    assert fields.extract(letter)["kind"] == "document"

    rows = [("វិក្កយបត្រ / INVOICE", 100, 40, 700, "title")]
    rows += [(t, 100, 100 + 40 * k, 700, "text") for k, t in enumerate(("លេខ៖ 0142", "កាលបរិច្ឆេទ៖ 13.12.2026", "អតិថិជន៖ ហាង"))]
    rows += [(f"{k} ក្រដាស {k}0 ៤,៥០០", 100, 300 + 40 * k, 700, "text") for k in range(1, 6)]
    rows += [("សរុបរួម៖ ១៣១,០០០ ៛", 500, 560, 900, "text")]
    invoice = _text_page(rows)
    invoice["blocks"] = (
        invoice["blocks"][:4] + [{**invoice["blocks"][4], "type": "table", "lines": list(range(4, 9))}] + invoice["blocks"][9:]
    )
    data = fields.extract(invoice)
    assert data["kind"] == "document" and len(data["pairs"]) == 4 and len(data["tables"]) == 1


def test_api_shape():
    page = _text_page([("Name: SOK", 100, 100, 400, "text"), ("Sex: F", 100, 140, 400, "text")])
    page["results"] = page.pop("blocks")
    assert [p["label"] for p in fields.extract(page)["pairs"]] == ["Name", "Sex"]
