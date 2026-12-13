"""Word and rebuilt PDF from a page with a header, a title, a table and a footer."""

import io

import pytest
from conftest import rect

from anaksor import export

W, H = 1000, 1400


def _line(text, x0, y0, x1, y1, parts=None):
    parts = parts or [(text, x0, x1)]
    return {
        "text": text,
        "box": rect(x0, y0, x1, y1),
        "parts": [p[0] for p in parts],
        "quads": [rect(a, y0, b, y1) for _, a, b in parts],
        "rec_score": 0.95,
    }


def _page():
    cells = [[("ល.រ", 110, 160), ("ឈ្មោះ", 210, 400), ("ចំនួន", 470, 600)]]
    cells += [[("១", 110, 130), ("ក្រុមហ៊ុន អេ ឯ.ក", 210, 420), ("៣៧.៧០៩,៨៦", 470, 600)]]
    cells += [[("២", 110, 130), ("ABC Trading Co.", 210, 420), ("៩.២៨១,៦២", 470, 600)]]
    lines = [
        _line("ព្រះរាជាណាចក្រកម្ពុជា", 350, 40, 650, 75),
        _line("សេចក្តីប្រកាសព័ត៌មាន", 330, 200, 670, 250),
        *[_line(" ".join(t for t, _, _ in row), 100, 300 + 50 * k, 600, 335 + 50 * k, row) for k, row in enumerate(cells)],
        _line("Phone: 855-23-885-611", 100, 1340, 500, 1370),
    ]
    blocks = [
        {"type": "text", "role": "header", "lines": [0]},
        {"type": "text", "role": "doc_title", "lines": [1]},
        {"type": "table", "role": None, "lines": [2, 3, 4]},
        {"type": "text", "role": "footer", "lines": [5]},
    ]
    for b in blocks:
        xs = [p[0] for i in b["lines"] for p in lines[i]["box"]]
        ys = [p[1] for i in b["lines"] for p in lines[i]["box"]]
        b["box"] = rect(min(xs), min(ys), max(xs), max(ys))
        b["text"] = "\n".join(lines[i]["text"] for i in b["lines"])
    return {"lines": lines, "blocks": blocks, "width": W, "height": H, "text": ""}


ROWS = [["ល.រ", "ឈ្មោះ", "ចំនួន"], ["១", "ក្រុមហ៊ុន អេ ឯ.ក", "៣៧.៧០៩,៨៦"], ["២", "ABC Trading Co.", "៩.២៨១,៦២"]]


def test_word_table():
    docx = pytest.importorskip("docx")
    doc = docx.Document(io.BytesIO(export.to_docx([_page()])))
    assert [[c.text for c in r.cells] for r in doc.tables[0].rows] == ROWS
    assert doc.sections[0].header.paragraphs[0].text == "ព្រះរាជាណាចក្រកម្ពុជា"
    assert "Phone: 855-23-885-611" in [p.text for p in doc.sections[0].footer.paragraphs]


def test_rebuilt_pdf_text_is_the_ocr_text():
    pymupdf = pytest.importorskip("pymupdf")
    pdf = pymupdf.open("pdf", export.to_rebuilt_pdf([_page()], title="t"))
    assert pdf.page_count == 1 and pdf.metadata["title"] == "t"
    page = pdf[0]
    text = page.get_text()
    order = ["ព្រះរាជាណាចក្រកម្ពុជា", "សេចក្តីប្រកាសព័ត៌មាន", *[c for r in ROWS for c in r], "Phone: 855-23-885-611"]
    assert [text.find(t) for t in order] == sorted(text.find(t) for t in order)
    assert min(text.find(t) for t in order) >= 0
    assert page.search_for("ក្រុមហ៊ុន អេ")
    assert len(page.get_drawings()) > 50
