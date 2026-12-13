# anaksor-ocr

[![PyPI](https://img.shields.io/pypi/v/anaksor-ocr)](https://pypi.org/project/anaksor-ocr/)
[![Python](https://img.shields.io/pypi/pyversions/anaksor-ocr)](https://pypi.org/project/anaksor-ocr/)
[![CI](https://github.com/SokhengDin/anaksor-ocr/actions/workflows/ci.yml/badge.svg)](https://github.com/SokhengDin/anaksor-ocr/actions/workflows/ci.yml)
[![License](https://img.shields.io/pypi/l/anaksor-ocr)](LICENSE)
[![Models](https://img.shields.io/badge/%F0%9F%A4%97%20models-Sokheng%2Fanaksor--ocr-yellow)](https://huggingface.co/Sokheng/anaksor-ocr)
[![Downloads](https://static.pepy.tech/badge/anaksor-ocr)](https://pepy.tech/projects/anaksor-ocr)

**អានអក្សរ** : Khmer OCR for photos, scans and PDFs, to text, JSON, searchable PDF or Word.

**[Try it in your browser →](https://ocr.sokhengdin.dev)** Docs in
[Khmer](https://ocr.sokhengdin.dev/docs/) and [English](https://ocr.sokhengdin.dev/en/docs/)

```bash
pip install anaksor-ocr
anaksor photo.jpg
```

## What it reads

Each box is a detected line; red is low confidence.

<table>
  <tr>
    <td width="34%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/document.jpg" alt="A scanned Khmer government document with 35 detected lines boxed"></td>
    <td width="33%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/receipt.jpg" alt="A phone photo of a Khmer restaurant receipt with printed and handwritten lines boxed"></td>
    <td width="33%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sign.jpg" alt="A green road sign in Khmer and English with each place name boxed"></td>
  </tr>
  <tr>
    <td>Scanned letter</td>
    <td>Receipt photo</td>
    <td>Road sign</td>
  </tr>
</table>

<sub>The letter is a public Cambodian government document; the receipt and sign photos belong
to their owners, are shown only as examples and are not under this project's licence.
[Open an issue](https://github.com/SokhengDin/anaksor-ocr/issues) to have one credited or
removed.</sub>

The sign, as text:

```console
$ anaksor sign.jpg
បន្ទាយស្រី

BANTEAY SREI

ភ្នំពេញ

PHNOM PENH

67 អន្លង់វែង

ANLONG VENG

ចំការឫស្សី ផាយ សុខុម
```

Made-up specimen documents, read with [`anaksor.fields`](#fields):

<table>
  <tr>
    <td width="34%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-passport.jpg" alt="A photographed specimen passport with 15 detected lines boxed, the first zone line in red"></td>
    <td width="33%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-id_card-front.jpg" alt="The front of a photographed specimen Khmer ID card with 8 detected lines boxed"></td>
    <td width="33%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-form.jpg" alt="A photographed Khmer form in three sections with 17 detected lines boxed"></td>
  </tr>
  <tr>
    <td>Passport</td>
    <td>ID card</td>
    <td>Form</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-table.jpg" alt="A photographed Khmer invoice at a slant with 14 detected lines boxed"></td>
    <td><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-formula.jpg" alt="A photographed page with two numbered formulas and 8 detected lines boxed"></td>
    <td><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-document-p1.jpg" alt="The first page of a photographed Khmer document with 12 detected lines boxed"></td>
  </tr>
  <tr>
    <td>Invoice table</td>
    <td>Formulas</td>
    <td>Document</td>
  </tr>
</table>

The passport, as JSON:

```console
$ anaksor --regions docs/samples/passport-0-page.photo.jpg -f fields | jq '{kind, fields, warnings, mrz_valid: .mrz.valid}'
{
  "kind": "passport",
  "fields": {
    "document_code": "P",
    "issuing_country": "UTO",
    "surname": "SAO",
    "given_names": "PISETH",
    "document_number": "K64759382",
    "nationality": "UTO",
    "birth_date": "1972-07-15",
    "sex": "F",
    "expiry_date": "2028-06-14",
    "place_of_birth": "KAMPOT",
    "issue_date": "2018-06-15"
  },
  "warnings": [
    {
      "code": "fields_disagree",
      "field": "surname",
      "printed": "SAC",
      "mrz": "SAO"
    }
  ],
  "mrz_valid": true
}
```

From Python:

```python
import anaksor

pages = anaksor.OCR(regions=True).read("docs/samples/passport-0-page.photo.jpg")
data = anaksor.fields.extract(pages)
data["kind"], data["fields"]["document_number"], data["mrz"]["valid"]
# ('passport', 'K64759382', True)
```

More samples: [`docs/samples/`](docs/samples/).

## Accuracy, speed and limitations

Accuracy measured on an RTX 5090; speed on an Apple M4 Max, models loaded.

<img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/bench-detection.png" alt="Bar chart: text-line detection F1 of v3, v2 and a Chinese baseline">

<img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/bench-recognition.png" alt="Bar chart: text-line recognition accuracy of v4 and v3, by script">

<img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/bench-speed.png" alt="Bar chart: seconds per image for ONNX Runtime and PyTorch on an Apple M4 Max">

| Part | Measured on | Result |
|---|---|---|
| Detection v3 | KhmerST validation photos | precision 0.75, recall 0.79 |
| Detection v3 | HierText validation: English on photos | precision 0.76, recall 0.69 |
| Detection v3 | synthetic pages | precision 0.998, recall 0.998 |
| Recognition v4 | 3,878 real validation lines (Khmer, Latin, mixed and other) | 86.7% exactly right, 1.38% character error |
| Recognition v4 | the 2,497 Khmer-only lines among them | 90.1% exactly right, 0.73% character error |

- Printed Khmer reads best.
- Latin text on photos, handwriting and decorative lettering are weaker: check `rec_score`, or
  use `--highlight-low` for Word.

Training data and licences: [model card](https://huggingface.co/Sokheng/anaksor-ocr).

## How it works

| | |
|---|---|
| Detection | Mobile DBNet++ (RepViT backbone, Adaptive Scale Fusion), trained on KhmerST photos and synthetic pages, at every angle |
| Recognition | SVTRv2 with a CTC head, trained on public Khmer datasets and synthetic lines |
| Layout | straightens tilted pages, finds columns, groups words into lines and paragraphs; long lines are read in overlapping windows and joined |
| Page regions (optional) | RT-DETR-L with the PP-DocLayout_plus-L weights: header, footer, titles, figures and logos, stamps, formulas, tables |
| Runs on | ONNX Runtime (CPU, CUDA) by default; PyTorch (CPU, CUDA, Apple MPS) with `[torch]` |

## Install

```bash
pip install anaksor-ocr             # images, ONNX Runtime backend (no PyTorch)
pip install "anaksor-ocr[torch]"    # + PyTorch backend: CUDA / Apple MPS, SMTR head, .pth weights
pip install "anaksor-ocr[all]"      # PyTorch + PDF input + Word export
pip install "anaksor-ocr[rebuilt-pdf]"   # + rebuilt PDF (PyMuPDF, AGPL-3.0)
```

Python 3.11+. Weights (about 100 MB) download to `~/.cache/anaksor` on first use. For CUDA,
install `torch` from [pytorch.org](https://pytorch.org/get-started/locally/) first, or
`pip install onnxruntime-gpu`.

### Backends

Both give the same boxes and text.

| | ONNX Runtime | PyTorch |
|---|---|---|
| Install | `pip install anaksor-ocr` (small, the default) | `pip install "anaksor-ocr[torch]"` (several GB with CUDA) |
| Devices | CPU; CUDA with `onnxruntime-gpu` | CPU, CUDA, Apple MPS |
| Speed on CPU | slower | about twice as fast |
| Weights | `.onnx` graphs | `.safetensors` and `.pth` checkpoints |
| Recognition heads | CTC, CPPD | CTC, SMTR (`decoder="gtc"`), CPPD |

PyTorch is used if installed, else ONNX Runtime. Choose with `backend="onnx"` or
`backend="torch"` (`--backend`).

## Command line

```bash
anaksor photo.jpg                       # text to stdout
anaksor scan.pdf -o scan.docx           # Word, layout rebuilt
anaksor scan.pdf -o scan-searchable.pdf # page images + selectable text
anaksor *.jpg -o out/ -f json           # one JSON per image
anaksor scan.pdf --pages 1-3,7 --device cuda
anaksor letter.jpg -o letter.docx --regions   # header, footer, logos, stamps, formulas
anaksor passport.jpg --regions -f fields      # the document's kind and fields, as JSON
anaksor scan.jpg --regions -o scan.pdf -f rebuilt-pdf   # the page rebuilt as a PDF, like the Word file
anaksor --fetch-models                  # download the weights ahead of time (--regions: the layout model too)
```

## Python

```python
import anaksor

ocr = anaksor.OCR()                       # backend and device picked automatically, see Backends
result = ocr("page.jpg")
print(result["text"])                     # reading order; paragraphs split by blank lines

for line in result["lines"]:              # text, box, quads, parts, rec_score, det_score, block
    print(line["rec_score"], line["text"])

pages = ocr.read("scan.pdf", keep_images=True)        # one result per page
open("scan.pdf", "wb").write(anaksor.export.to_pdf(pages))
open("scan.docx", "wb").write(anaksor.export.to_docx(pages))
```

`ocr(image)` takes a path, bytes, a PIL image or an RGB NumPy array.

| Option | Default | Effect |
|---|---|---|
| `pad_y`, `pad_x` | 0.16, 0.10 | margin around each line, as a fraction of its height |
| `min_rec_score` | 0.5 | drop lines below this confidence |
| `unclip_ratio` | 1.5 | box enlargement; larger merges more boxes |
| `scales` | `(1.0,)` | detection scales, e.g. `(1.0, 1.6)` for small text |

On their own: `anaksor.Detector().detect(img)`, `anaksor.Recognizer().recognize([crop, ...])`.

## Page regions

`OCR(regions=True)` (`--regions`) labels headers, footers, titles, figures, stamps, formulas
and tables. Off by default: a 126 MB model, about 2.5 s a page on CPU.

```python
ocr = anaksor.OCR(regions=True)
result = ocr("letter.jpg")
for block in result["blocks"]:
    print(block["type"], block.get("role") or block.get("kind"), block["text"][:40])
```

| Field | Blocks | Value |
|---|---|---|
| `type` | all | `text`, `figure`, `seal`, `formula` or `table` |
| `role` | `text` | `header`, `footer`, `doc_title`, `title`, `footnote`, `page_number`, `caption`, `formula_number` or `text` |
| `kind` | `figure` | `logo`, `image` or `chart` |
| `score` | `figure`, `seal`, `formula`, `table` | the layout model's confidence |
| `ring_text`, `ring_score` | `seal` | a round stamp's ring text and its confidence |
| `ocr_text` | `formula` | the formula as read by the text recogniser |
| `text`, `lines` | all | the block's text and line indices |

In Word export, headers and footers go into the page's Word header and footer, and figures,
stamps and formulas become pictures (`ocr.read(..., keep_images=True)`).

Limits: no signatures, no LaTeX (`latex` is `None`), and the layout model is not fine-tuned on
Khmer pages. Table rows and cells come from [`anaksor.fields`](#fields).

## Fields

`anaksor.fields.extract` turns OCR results into data: the kind of document and its fields. It
takes one page or several (an ID card's front and back, a whole document).

```bash
anaksor --regions passport.jpg -f fields
```

```python
pages = anaksor.OCR(regions=True).read("passport.jpg")
data = anaksor.fields.extract(pages)
data["kind"]        # "passport", "id_card", "form" or "document"
data["fields"]      # {"surname": "SAO", "birth_date": "1972-07-15", ...}
data["warnings"]    # [] when nothing needs a second look
```

| Key | Value |
|---|---|
| `schema` | `1` |
| `kind` | `passport`, `id_card`, `form` or `document` |
| `fields` | `document_number`, `surname`, `given_names`, `nationality`, `birth_date`, `sex`, `expiry_date`, `address`, ... |
| `details` | per field: `value`, `source` (`mrz` or `printed`), `check`, `agree`, `score` |
| `warnings` | `no_mrz`, `mrz_check_failed`, `mrz_check_unreadable`, `names_guessed`, `missing`, `fields_disagree`, `low_confidence`, `expired` |
| `mrz` | the machine-readable zone, its check digits and `valid` |
| `pairs` | every `label: value` pair |
| `sections` | headings in order, with their text |
| `tables` | each table's rows |
| `formulas` | each formula's box and number |

- Labels can be Khmer, English or both. Dates come back as ISO dates.
- Zone values are used when their check digits hold, otherwise the printed value.
- Small text: add a second detection scale, `ocr(image, scales=(1.0, 1.6))`.

Limits: no signatures, checkboxes or handwriting; no LaTeX. It reads a document; it does not
tell a real one from a fake.

### Measured on synthetic documents

Made-up documents, five of each kind; the share of checks right:

| Kind | clean | scan | photo | half size | glare |
|---|---|---|---|---|---|
| passport | 100% | 100% | 100% | 94% | 100% |
| ID card (front and back) | 95% | 100% | 100% | 98% | 95% |
| form | 98% | 100% | 100% | 100% | 98% |
| invoice table | 100% | 100% | 100% | 99% | 100% |
| formula page | 100% | 100% | 100% | 100% | 100% |
| two-page document | 98% | 100% | 95% | 100% | 98% |

Full report: [`docs/samples/report.md`](docs/samples/report.md).

```bash
python tools/synthetic.py make  bench --count 5      # needs Chromium (Playwright's headless shell)
python tools/synthetic.py run   bench                # bench/report.md
```

## Weights

Only your backend's files are downloaded (`.onnx` or `.safetensors`). anaksor uses the first
it finds:

1. `det_weights=` / `rec_weights=` (`--det-weights` / `--rec-weights`)
2. `$ANAKSOR_WEIGHTS_DIR`
3. `~/.cache/anaksor` (or `$ANAKSOR_HOME`), downloaded from
   [`Sokheng/anaksor-ocr`](https://huggingface.co/Sokheng/anaksor-ocr)

Every file is checked against its SHA-256, loads without running code, and comes from a pinned
Hub commit (`7b88e65`; `ANAKSOR_HF_REVISION` picks another). The older detector:
`Detector("det-repvit-db-v3")`.

**Offline:** run `anaksor --fetch-models` on a connected machine, then copy the files into
`$ANAKSOR_WEIGHTS_DIR`.

The layout model is PaddlePaddle's PP-DocLayout_plus-L (Apache-2.0), re-hosted unchanged;
`layout_weights=` takes your own copy.

### Other models

Run your own OpenOCR-trained models: make a spec from the training config (the tools are in
the repository):

```bash
git clone https://github.com/SokhengDin/anaksor-ocr && cd anaksor-ocr
python tools/spec_from_config.py path/to/svtrv2_cppd_khmer.yml --out specs/
```

```python
rec = anaksor.Recognizer("specs/rec-svtrv2-cppd-khmer.yml", weights="best.pth")
ocr = anaksor.OCR(recognizer=rec)
```

For ONNX, export (needs `[export]`) and put the printed SHA-256 in `weights.onnx_sha256`:

```bash
python tools/export_onnx.py --rec best.pth --rec-spec specs/rec-svtrv2-cppd-khmer.yml --out onnx/
```

Supported: DBNet and DBNet++ with RepViT (ResNet-50-DCN: PyTorch only); SVTRv2 with RCTC,
RCTC + SMTR, or CPPD. `.pth` checkpoints load with `weights_only`;
`tools/convert_weights.py` turns them into `.safetensors`.

## Security

Images decode only as JPEG, PNG, WEBP, BMP or TIFF; weights load without running code;
dependencies are checked with `pip-audit` in CI. See [SECURITY.md](SECURITY.md).

## Development

```bash
uv venv && uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
uv pip install -e ".[all]" pytest ruff pip-audit onnx onnxscript
pytest                                    # no weights or network needed
ANAKSOR_TEST_WEIGHTS=/path/to/weights pytest -m weights
ruff check src tests tools && ruff format --check src tests tools
```

Website: `web/` ([web/README.md](web/README.md)).

| Module | Role |
|---|---|
| `ocr.py` | `OCR`: detect, crop, recognise, lay out |
| `detector.py`, `recognizer.py` | the two models |
| `layout.py` | reading order: XY-cut columns, lines, paragraphs |
| `layout_detector.py` | the page layout model (regions) |
| `regions.py` | page regions: roles, figures, stamps, formulas, tables |
| `longline.py` | long lines, read in windows and joined |
| `geometry.py` | box maths and crops |
| `text.py` | Khmer normalisation and the recognition charset |
| `inputs.py` | images (format allowlist) and PDF pages |
| `export/` | searchable PDF and Word |
| `models.py` | model specs, weights download, checksum and safe loading |
| `runtime.py` | where the networks run: PyTorch or ONNX Runtime |
| `onnx_export.py` | ONNX export |
| `nets/` | the networks: DBNet / DBNet++, SVTRv2, RT-DETR-L |
| `fields/` | document kind and fields: passports, ID cards, forms, tables |
| `db_boxes.py` | text boxes from the detector's probability map |
| `decoding.py` | charsets, CTC, SMTR and CPPD decoding |

Releasing: [RELEASING.md](RELEASING.md).

## Credits and licence

Apache-2.0. The networks follow their papers and the [OpenOCR](https://github.com/Topdu/OpenOCR)
layer layout (see [NOTICE](NOTICE)). The layout network is ported from PaddleX and Hugging Face
transformers, with PaddlePaddle's
[PP-DocLayout_plus-L](https://huggingface.co/PaddlePaddle/PP-DocLayout_plus-L_safetensors)
weights (all Apache-2.0).

- DBNet: Liao et al., *Real-time Scene Text Detection with Differentiable Binarization*, AAAI 2020
- DBNet++: Liao et al., *Real-Time Scene Text Detection with Differentiable Binarization and Adaptive Scale Fusion*, TPAMI 2022
- RepViT: Wang et al., *RepViT: Revisiting Mobile CNN From ViT Perspective*, CVPR 2024
- SVTRv2: Du et al., *SVTRv2: CTC Beats Encoder-Decoder Models in Scene Text Recognition*, ICCV 2025
- SMTR: Du et al., *Out of Length Text Recognition with Sub-String Matching*, AAAI 2025
- CPPD: Du et al., *Context Perception Parallel Decoder for Scene Text Recognition*, TPAMI 2025
- RT-DETR: Zhao et al., *DETRs Beat YOLOs on Real-time Object Detection*, CVPR 2024
- PP-DocLayout: Sun et al., *PP-DocLayout: A Unified Document Layout Detection Model to Accelerate Large-Scale Data Construction*, 2025
