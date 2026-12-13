"""Page regions: layout boxes route the blocks (roles, figures, stamps, formulas, tables)."""

import copy
import io
import json

import cv2
import numpy as np
import pytest
import torch
import yaml
from conftest import StubDetector, StubRecognizer, page, rect
from PIL import Image
from safetensors.torch import save_file

import anaksor.ocr
from anaksor import OCR, cli, export
from anaksor.layout_detector import NEEDS_TORCH, LayoutDetector
from anaksor.models import LAYOUT_DEFAULT, load_spec
from anaksor.nets import build_layout
from anaksor.nets.rtdetr import DEFAULT_CONFIG, LABELS, checkpoint_names
from anaksor.regions import (
    figure_kind,
    footer_by_position,
    is_round,
    merge_regions,
    page_text,
    read_seal,
    unwrap_seal,
    usable_regions,
)

W, H = 1000, 1400


def _line(text, x0, y0, x1, y1):
    return {
        "text": text,
        "box": rect(x0, y0, x1, y1),
        "quads": [rect(x0, y0, x1, y1)],
        "parts": [text],
        "rec_score": 0.95,
        "det_score": 0.9,
        "block": 0,
    }


def _page():
    """A letter: a header line glued to the title, a logo with text, a body paragraph, a
    formula line, a stamp, a footer."""
    lines = [
        _line("ព្រះរាជាណាចក្រកម្ពុជា", 300, 40, 700, 70),
        _line("ក្រសួងអប់រំ", 60, 120, 200, 150),
        _line("សេចក្តីជូនដំណឹង", 350, 200, 650, 240),
        _line("អត្ថបទទី១", 100, 300, 900, 330),
        _line("អត្ថបទទី២", 100, 340, 900, 370),
        _line("x = a + b", 300, 420, 700, 460),
        _line("ត្រា", 680, 1100, 760, 1130),
        _line("ទំព័រ ១", 450, 1340, 550, 1370),
    ]
    blocks = [
        {"box": rect(300, 40, 700, 240), "boxes": [], "lines": [0, 2], "rec_score": 0.9, "det_score": 0.9},
        {"box": rect(60, 120, 200, 150), "boxes": [], "lines": [1], "rec_score": 0.9, "det_score": 0.9},
        {"box": rect(100, 300, 900, 460), "boxes": [], "lines": [3, 4, 5], "rec_score": 0.9, "det_score": 0.9},
        {"box": rect(680, 1100, 760, 1130), "boxes": [], "lines": [6], "rec_score": 0.9, "det_score": 0.9},
        {"box": rect(450, 1340, 550, 1370), "boxes": [], "lines": [7], "rec_score": 0.9, "det_score": 0.9},
    ]
    for b in blocks:
        b["text"] = "\n".join(lines[i]["text"] for i in b["lines"])
    return {"blocks": blocks, "lines": lines, "text": "\n\n".join(b["text"] for b in blocks), "width": W, "height": H}


REGIONS = [
    {"label": "header", "score": 0.9, "box": [280, 30, 720, 80]},
    {"label": "image", "score": 0.9, "box": [40, 90, 220, 180]},
    {"label": "doc_title", "score": 0.9, "box": [330, 190, 670, 250]},
    {"label": "text", "score": 0.9, "box": [90, 290, 910, 380]},
    {"label": "formula", "score": 0.9, "box": [280, 410, 720, 470]},
    {"label": "seal", "score": 0.8, "box": [620, 1040, 820, 1200]},
    {"label": "footer", "score": 0.9, "box": [430, 1330, 570, 1380]},
    {"label": "seal", "score": 0.8, "box": [100, 1040, 260, 1200]},
]


def test_roles_and_objects_in_reading_order():
    res = merge_regions(_page(), REGIONS, W, H)
    kinds = [(b["type"], b.get("role") or b.get("kind")) for b in res["blocks"]]
    assert kinds == [
        ("text", "header"),
        ("text", "doc_title"),
        ("figure", "logo"),
        ("text", "text"),
        ("formula", None),
        ("seal", None),
        ("seal", None),
        ("text", "footer"),
    ]


def test_every_line_points_at_its_block():
    res = merge_regions(_page(), REGIONS, W, H)
    for b, blk in enumerate(res["blocks"]):
        for i in blk["lines"]:
            assert res["lines"][i]["block"] == b
    assert sorted(i for blk in res["blocks"] for i in blk["lines"]) == list(range(8))


def test_split_blocks_get_their_own_box_and_scores():
    res = merge_regions(_page(), REGIONS, W, H)
    header, title = res["blocks"][:2]
    assert header["box"] == rect(300, 40, 700, 70) and header["text"] == "ព្រះរាជាណាចក្រកម្ពុជា"
    assert title["lines"] == [2] and title["rec_score"] == 0.95 and title["det_score"] == 0.9


def test_formula_text_leaves_the_page_text():
    res = merge_regions(_page(), REGIONS, W, H)
    f = next(b for b in res["blocks"] if b["type"] == "formula")
    assert f["latex"] is None and f["ocr_text"] == "x = a + b"
    assert "x = a + b" not in res["text"]
    assert "អត្ថបទទី១\nអត្ថបទទី២" in res["text"]
    f["latex"] = "x = a + b"
    assert "x = a + b" in page_text(res["blocks"])


def test_figure_and_seal_keep_their_text():
    res = merge_regions(_page(), REGIONS, W, H)
    logo = next(b for b in res["blocks"] if b["type"] == "figure")
    assert logo["text"] == "ក្រសួងអប់រំ" and logo["lines"] == [1]
    assert [s["text"] for s in res["blocks"] if s["type"] == "seal"] == ["", "ត្រា"]


def test_table_regions_keep_their_text_without_structure():
    regs = [{"label": "table", "score": 0.95, "box": [90, 290, 910, 470]}]
    res = merge_regions(_page(), regs, W, H)
    table = next(b for b in res["blocks"] if b["type"] == "table")
    assert table["lines"] == [3, 4, 5] and table["text"] == "អត្ថបទទី១\nអត្ថបទទី២\nx = a + b"
    assert "html" not in table and len(table["boxes"]) == 3
    assert table["text"] in res["text"]


def test_no_regions_tags_text_only():
    before = _page()
    res = merge_regions(copy.deepcopy(before), [], W, H)
    assert all(b["type"] == "text" and b["role"] == "text" for b in res["blocks"])
    assert len(res["blocks"]) == 5 and res["text"] == before["text"]


def test_low_scores_are_left_out():
    regs = [
        {"label": "formula", "score": 0.55, "box": [0, 0, 10, 10]},
        {"label": "seal", "score": 0.45, "box": [0, 0, 10, 10]},
        {"label": "header", "score": 0.55, "box": [0, 0, 10, 10]},
        {"label": "table", "score": 0.5, "box": [0, 0, 10, 10]},
        {"label": "unknown", "score": 0.99, "box": [0, 0, 10, 10]},
    ]
    assert [r["label"] for r in usable_regions(regs)] == ["header", "table"]


def test_figure_kind():
    assert figure_kind({"label": "image", "box": [40, 40, 200, 160]}, W, H) == "logo"
    assert figure_kind({"label": "image", "box": [100, 500, 900, 1000]}, W, H) == "image"
    assert figure_kind({"label": "image", "box": [40, 900, 200, 1020]}, W, H) == "image"
    assert figure_kind({"label": "chart", "box": [40, 40, 200, 160]}, W, H) == "chart"


def _ring(s=300):
    """A ring of ink between 70% and 90% of the radius, a dark mark at 12 o'clock."""
    img = np.full((s, s, 3), 255, np.uint8)
    cv2.circle(img, (s // 2, s // 2), int(0.8 * s / 2), (255, 0, 0), thickness=int(0.2 * s / 2))
    cv2.circle(img, (s // 2, int(s / 2 - 0.8 * s / 2)), 10, (0, 0, 0), -1)
    return img


def test_unwrap_seal_puts_the_ring_on_a_horizontal_band():
    img = _ring()
    assert is_round(img) and not is_round(img[:, :100])
    strip = unwrap_seal(img, inner=0.5, outer=0.98)
    h, w = strip.shape[:2]
    assert w > 3 * h
    red = (strip[..., 0] > 150) & (strip[..., 1] < 100)
    rows = np.where(red.mean(axis=1) > 0.5)[0]
    assert len(rows) and rows.mean() < h / 2
    dark = strip.sum(axis=2) < 60
    cols = np.where(dark.any(axis=0))[0]
    assert len(cols) and abs(cols.mean() / w - 0.5) < 0.1


def test_read_seal_keeps_the_ring_reading():
    pg = np.full((400, 400, 3), 255, np.uint8)
    pg[50:350, 50:350] = _ring()
    seen = []

    def read(strip):
        seen.append(strip.shape)
        return {"lines": [{"text": "ក្រសួងអប់រំ", "rec_score": 0.9}]}

    blk = read_seal({"type": "seal", "box": rect(50, 50, 350, 350), "text": "ត្រា"}, pg, read)
    assert seen and seen[0][1] > 3 * seen[0][0]
    assert blk["ring_text"] == "ក្រសួងអប់រំ" and blk["ring_score"] == 0.9 and blk["text"] == "ក្រសួងអប់រំ"
    low = read_seal(
        {"type": "seal", "box": rect(50, 50, 350, 350), "text": ""}, pg, lambda s: {"lines": [{"text": "x", "rec_score": 0.3}]}
    )
    assert "ring_text" not in low
    wide = read_seal({"type": "seal", "box": rect(0, 150, 400, 250), "text": ""}, pg, read)
    assert "ring_text" not in wide


class StubLayout:
    def __init__(self, regions):
        self.regions = regions
        self.calls = 0

    def __call__(self, image):
        self.calls += 1
        return copy.deepcopy(self.regions)


LINES = [(40, 40), (40, 120), (40, 200), (40, 520)]
BOXES = [rect(x, y, 740, y + 24) for x, y in LINES]
PAGE_REGIONS = [
    {"label": "header", "score": 0.9, "box": [30, 30, 750, 70]},
    {"label": "text", "score": 0.9, "box": [30, 110, 750, 230]},
    {"label": "formula", "score": 0.9, "box": [30, 510, 750, 550]},
    {"label": "seal", "score": 0.8, "box": [600, 300, 760, 460]},
]


def _ocr(regions=None):
    return OCR(StubDetector(BOXES), StubRecognizer(), layout_detector=None if regions is None else StubLayout(regions))


def test_ocr_with_regions():
    img = page([(x, y, 740) for x, y in LINES])
    ocr = _ocr(PAGE_REGIONS)
    r = ocr(img)
    assert ocr.layout_detector.calls == 1
    assert [(b["type"], b.get("role"), b["lines"]) for b in r["blocks"]] == [
        ("text", "header", [0]),
        ("text", "text", [1]),
        ("text", "text", [2]),
        ("seal", None, []),
        ("formula", None, [3]),
    ]
    f = r["blocks"][4]
    assert f["latex"] is None and f["ocr_text"] == r["lines"][3]["text"]
    seal = r["blocks"][3]
    assert seal["ring_text"] and seal["ring_score"] == 0.9 and seal["text"] == seal["ring_text"]
    assert r["text"] == "\n\n".join([*(r["lines"][i]["text"] for i in (0, 1, 2)), seal["text"]])
    assert r["text"] == page_text(r["blocks"])
    assert set(r["time"]) == {"det", "rec", "total", "regions"}
    assert len(r["lines"]) == 4 and all(r["blocks"][ln["block"]]["lines"].count(i) == 1 for i, ln in enumerate(r["lines"]))


def test_regions_off_keeps_the_0_1_4_result():
    img = page([(x, y, 740) for x, y in LINES])
    r = _ocr()(img)
    assert set(r) == {"text", "blocks", "lines", "width", "height", "time"}
    assert set(r["time"]) == {"det", "rec", "total"}
    for b in r["blocks"]:
        assert set(b) == {"box", "boxes", "text", "rec_score", "det_score", "lines"}
    for ln in r["lines"]:
        assert set(ln) == {"text", "box", "quads", "parts", "rec_score", "det_score", "block"}
    assert r["text"] == "\n\n".join(b["text"] for b in r["blocks"])
    with_regions = _ocr(PAGE_REGIONS)(img)
    assert [ln["text"] for ln in with_regions["lines"]] == [ln["text"] for ln in r["lines"]]


def test_word_export_headers_footers_and_pictures():
    docx = pytest.importorskip("docx")
    pages = []
    for _ in (1, 2):
        res = merge_regions(_page(), REGIONS, W, H)
        pages.append({**res, "image": Image.new("RGB", (W, H), "white")})
    pages[1]["lines"][0]["text"] = "ក្បាលទំព័រទី២"
    d = docx.Document(io.BytesIO(export.to_docx(pages)))
    assert len(d.sections) == 2
    assert [p.text for p in d.sections[0].header.paragraphs] == ["ព្រះរាជាណាចក្រកម្ពុជា"]
    assert [p.text for p in d.sections[1].header.paragraphs] == ["ក្បាលទំព័រទី២"]
    assert d.sections[0].footer.paragraphs[0].text == "ទំព័រ ១"
    assert len(d.inline_shapes) == 2 * 4
    body = [p.text for p in d.paragraphs]
    assert "ព្រះរាជាណាចក្រកម្ពុជា" not in body and "ទំព័រ ១" not in body
    assert "x = a + b" not in "\n".join(body)
    assert any(p.style.name.startswith("Heading") and p.text == "សេចក្តីជូនដំណឹង" for p in d.paragraphs)


def _two_column_footer():
    """A body line, a real footnote, and a footer in two columns whose left one the model calls
    a footnote: an address on the left, phone and e-mail on the right."""
    lines = [
        _line("អត្ថបទ", 100, 300, 900, 330),
        _line("១ កំណត់សម្គាល់", 100, 1200, 600, 1220),
        _line("អាសយដ្ឋាន ផ្លូវ៥៩៨", 60, 1330, 500, 1345),
        _line("mef.gov.kh", 62, 1355, 200, 1370),
        _line("ទូរសព្ទ ០១៥", 700, 1330, 940, 1345),
        _line("info@mef.gov.kh", 701, 1355, 880, 1370),
    ]
    groups = [[0], [1], [2, 3], [4, 5]]
    blocks = []
    for g in groups:
        r = [min(lines[i]["box"][0][0] for i in g), min(lines[i]["box"][0][1] for i in g)]
        r += [max(lines[i]["box"][2][0] for i in g), max(lines[i]["box"][2][1] for i in g)]
        blocks.append({"box": rect(*r), "boxes": [], "lines": g, "rec_score": 0.9, "det_score": 0.9})
    for b in blocks:
        b["text"] = "\n".join(lines[i]["text"] for i in b["lines"])
    page_ = {"blocks": blocks, "lines": lines, "text": "", "width": W, "height": H}
    regions = [
        {"label": "text", "score": 0.9, "box": [90, 290, 910, 340]},
        {"label": "footnote", "score": 0.9, "box": [90, 1190, 610, 1230]},
        {"label": "footnote", "score": 0.9, "box": [50, 1325, 510, 1380]},
        {"label": "footer", "score": 0.9, "box": [690, 1322, 950, 1380]},
    ]
    return merge_regions(page_, regions, W, H)


def test_a_footnote_level_with_the_footer_is_footer():
    res = _two_column_footer()
    assert [(b["role"], b["lines"]) for b in res["blocks"]] == [
        ("text", [0]),
        ("footnote", [1]),
        ("footer", [2, 3]),
        ("footer", [4, 5]),
    ]


def test_footer_by_position():
    def blk(role, y0, y1, kind="text"):
        return {"type": kind, "role": role, "box": rect(100, y0, 900, y1), "lines": []}

    def roles(blocks, width=W, height=H):
        footer_by_position(blocks, width, height)
        return [b["role"] for b in blocks]

    letter = [
        blk("doc_title", 40, 80),
        blk("text", 200, 500),
        blk("text", 1250, 1280),
        blk("text", 1290, 1320),
        blk("page_number", 1340, 1370),
    ]
    assert roles(letter) == ["doc_title", "text", "footer", "footer", "page_number"]
    assert roles([blk("text", 200, 1220), blk("text", 1250, 1280)]) == ["text", "text"]
    assert roles([blk("text", 200, 500), blk("text", 1250, 1280), blk(None, 1300, 1390, "table")]) == ["text", "text", None]
    assert roles([blk("text", 200, 500), blk("text", 1250, 1280)], width=H, height=W) == ["text", "text"]


def test_word_footer_in_columns():
    docx = pytest.importorskip("docx")
    d = docx.Document(io.BytesIO(export.to_docx([_two_column_footer()])))
    footer = d.sections[0].footer
    assert len(footer.tables) == 1
    cells = footer.tables[0].rows[0].cells
    assert [c.text for c in cells] == ["អាសយដ្ឋាន ផ្លូវ៥៩៨\nmef.gov.kh", "ទូរសព្ទ ០១៥\ninfo@mef.gov.kh"]
    assert all(p.alignment == docx.enum.text.WD_ALIGN_PARAGRAPH.LEFT for c in cells for p in c.paragraphs)
    assert cells[0].width > cells[1].width
    assert footer._element.xpath("./w:tbl/following-sibling::w:p")
    body = "\n".join(p.text for p in d.paragraphs)
    assert "mef.gov.kh" not in body and "info@mef.gov.kh" not in body and "១ កំណត់សម្គាល់" in body


def test_word_export_without_regions_has_one_section():
    docx = pytest.importorskip("docx")
    img = page([(x, y, 740) for x, y in LINES])
    pages = _ocr().read(img) * 2
    d = docx.Document(io.BytesIO(export.to_docx(pages)))
    assert len(d.sections) == 1 and len(d.inline_shapes) == 0


def test_searchable_pdf_keeps_every_line():
    pdfium = pytest.importorskip("pypdfium2")
    img = page([(x, y, 740) for x, y in LINES])
    pages = _ocr(PAGE_REGIONS).read(img, keep_images=True)
    layer = pdfium.PdfDocument(export.to_pdf(pages))[0].get_textpage().get_text_range()
    assert [t.strip() for t in layer.split("\n") if t.strip()] == [ln["text"] for ln in pages[0]["lines"]]


def test_cli_regions_flag(tmp_path, monkeypatch, capsys):
    seen = {}

    class FakeOCR(anaksor.ocr.OCR):
        def __init__(self, **kw):
            seen.update(kw)
            super().__init__(
                StubDetector(BOXES), StubRecognizer(), layout_detector=StubLayout(PAGE_REGIONS) if kw["regions"] else None
            )

    monkeypatch.setattr(anaksor.ocr, "OCR", FakeOCR)
    src = tmp_path / "scan.png"
    page([(x, y, 740) for x, y in LINES]).save(src)
    assert cli.main([str(src), "-f", "json", "--regions"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert seen["regions"] is True and data["pages"][0]["blocks"][0]["role"] == "header"
    assert cli.main([str(src), "-f", "json"]) == 0
    assert seen["regions"] is False and "type" not in json.loads(capsys.readouterr().out)["pages"][0]["blocks"][0]
    pytest.importorskip("docx")
    assert cli.main([str(src), "-o", str(tmp_path / "scan.docx"), "--regions"]) == 0


def test_bundled_spec():
    spec = load_spec(LAYOUT_DEFAULT)
    assert spec.kind == "layout" and tuple(spec.architecture["labels"]) == LABELS
    assert spec.sha256 == "fa00c2cf5285eeec58c47d5c91d0950f34d61af8a2a484137790278cca899b98"
    assert spec.config["weights"]["config_sha256"] == "b45bf3bfb9c79240f757d97ee7ed8605fe52d0fed9fa6dc1a71f2dfa5204094b"
    assert spec.onnx_file.endswith(".onnx") and spec.onnx_sha256
    built = {k: tuple(v) if isinstance(v, list) else v for k, v in spec.architecture.items()}
    assert built == DEFAULT_CONFIG


def test_checkpoint_names():
    state = {
        "model.decoder.layers.0.self_attn.o_proj.weight": 1,
        "model.decoder.layers.0.mlp.fc1.weight": 2,
        "model.encoder.aifi.0.layers.0.fc2.bias": 3,
        "model.denoising_class_embed.weight": 4,
        "model.backbone.x.num_batches_tracked": 5,
    }
    assert checkpoint_names(state) == {
        "model.decoder.layers.0.self_attn.out_proj.weight": 1,
        "model.decoder.layers.0.fc1.weight": 2,
        "model.encoder.encoder.0.layers.0.fc2.bias": 3,
    }


TINY = {
    "stem_channels": [3, 8, 16],
    "stage_in_channels": [16, 16, 32, 64],
    "stage_mid_channels": [8, 8, 16, 32],
    "stage_out_channels": [16, 32, 64, 128],
    "stage_num_blocks": [1, 1, 2, 1],
    "stage_num_layers": [2, 2, 2, 2],
    "encoder_in_channels": [32, 64, 128],
    "encoder_hidden_dim": 32,
    "encoder_attention_heads": 2,
    "encoder_ffn_dim": 64,
    "d_model": 32,
    "num_queries": 30,
    "decoder_layers": 2,
    "decoder_attention_heads": 2,
    "decoder_ffn_dim": 64,
    "decoder_n_points": 2,
    "image_size": 128,
    "labels": list(LABELS),
}


@pytest.fixture(scope="module")
def tiny_layout(tmp_path_factory):
    """A small RT-DETR with random weights, saved under the checkpoint's own tensor names."""
    d = tmp_path_factory.mktemp("layout")
    torch.manual_seed(0)
    net = build_layout(TINY)
    state = {k: v.contiguous() for k, v in net.state_dict().items()}
    state = {k.replace("self_attn.out_proj.", "self_attn.o_proj."): v for k, v in state.items()}
    state["model.denoising_class_embed.weight"] = torch.zeros(21, 32)
    save_file(state, str(d / "tiny_layout.safetensors"))
    spec = {
        "name": "layout-tiny",
        "kind": "layout",
        "weights": {"file": "tiny_layout.safetensors"},
        "postprocess": {"threshold": 0.0},
        "architecture": TINY,
    }
    (d / "layout-tiny.yml").write_text(yaml.safe_dump(spec))
    return d / "layout-tiny.yml", d / "tiny_layout.safetensors"


def test_layout_detector_runs(tiny_layout):
    spec, weights = tiny_layout
    det = LayoutDetector(str(spec), weights=weights, device="cpu", backend="torch")
    img = np.asarray(page([(40, 40, 740)]))
    raw = det.predict_raw(img)
    assert raw.shape == (30, 6) and np.all(np.diff(raw[:, 1]) <= 0)
    assert raw[:, 2:].min() > -800 and raw[:, [2, 4]].max() < 1600
    regions = det(img)
    assert regions and all(r["label"] in LABELS for r in regions)
    for r in regions:
        x0, y0, x1, y1 = r["box"]
        assert 0 <= x0 < x1 <= 800 and 0 <= y0 < y1 <= 600
    assert det(img, threshold=1.1) == []


def test_regions_on_the_onnx_backend_need_a_graph(tiny_layout, monkeypatch):
    spec, _ = tiny_layout
    with pytest.raises(ValueError) as e:
        LayoutDetector(str(spec), device="cpu", backend="onnx")
    assert str(e.value) == NEEDS_TORCH
    import anaksor.layout_detector as ld

    monkeypatch.setattr(ld, "load_spec", lambda name: load_spec(str(spec)))
    with pytest.raises(ValueError, match="torch backend"):
        OCR(StubDetector(BOXES), StubRecognizer(), regions=True, backend="onnx")


def test_layout_onnx_export_matches_torch(tiny_layout, tmp_path):
    pytest.importorskip("onnxruntime")
    pytest.importorskip("onnx")
    pytest.importorskip("onnxscript")
    from anaksor.onnx_export import export_onnx

    spec, weights = tiny_layout
    pt = LayoutDetector(str(spec), weights=weights, device="cpu", backend="torch")
    r = export_onnx(pt, tmp_path / "tiny_layout.onnx")
    assert r["max_diff"] < 1e-4
    ox = LayoutDetector(str(spec), weights=r["path"], device="cpu", backend="onnx")
    img = np.asarray(page([(40, 40, 740), (40, 300, 500)]))
    a, b = pt(img), ox(img)
    assert [x["label"] for x in a] == [x["label"] for x in b]
    assert max(np.abs(np.array(x["box"]) - np.array(y["box"])).max() for x, y in zip(a, b)) < 1.0
