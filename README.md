# anaksor-ocr

[![PyPI](https://img.shields.io/pypi/v/anaksor-ocr)](https://pypi.org/project/anaksor-ocr/)
[![Python](https://img.shields.io/pypi/pyversions/anaksor-ocr)](https://pypi.org/project/anaksor-ocr/)
[![CI](https://github.com/SokhengDin/anaksor-ocr/actions/workflows/ci.yml/badge.svg)](https://github.com/SokhengDin/anaksor-ocr/actions/workflows/ci.yml)
[![License](https://img.shields.io/pypi/l/anaksor-ocr)](LICENSE)
[![Models](https://img.shields.io/badge/%F0%9F%A4%97%20models-Sokheng%2Fanaksor--ocr-yellow)](https://huggingface.co/Sokheng/anaksor-ocr)
[![Downloads](https://static.pepy.tech/badge/anaksor-ocr)](https://pepy.tech/projects/anaksor-ocr)

**អានអក្សរ** : Khmer OCR for photos, scans and PDFs. It finds the text lines, reads them,
puts them in reading order (columns, receipts, paragraphs) and exports plain text, JSON, a
searchable PDF or a Word file.

**[Try it in your browser →](https://ocr.sokhengdin.dev)**: drop a photo or PDF and see every
line it finds. The documentation is in [Khmer](https://ocr.sokhengdin.dev/docs/) and
[English](https://ocr.sokhengdin.dev/en/docs/).

```bash
pip install anaksor-ocr
anaksor photo.jpg
```

## What it reads

These are real pages read by the released models. Each box is one detected line, and red marks
a line read with low confidence.

<table>
  <tr>
    <td width="34%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/document.jpg" alt="A scanned Khmer government document with 35 detected lines boxed"></td>
    <td width="33%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/receipt.jpg" alt="A phone photo of a Khmer restaurant receipt with printed and handwritten lines boxed"></td>
    <td width="33%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sign.jpg" alt="A green road sign in Khmer and English with each place name boxed"></td>
  </tr>
  <tr>
    <td>A scanned letter: 35 lines, in reading order</td>
    <td>A receipt photo: 38 lines; printed text reads well, handwriting less so</td>
    <td>A road sign: 7 lines, in Khmer and English</td>
  </tr>
</table>

<sub>Image credits: the letter is a public Cambodian government document from an open documents
site; the receipt and road sign photos were found through web search and belong to their
owners. They are shown only to illustrate the OCR output and are not covered by this
project's licence. If one of them is yours and you want it credited or removed, please
[open an issue](https://github.com/SokhengDin/anaksor-ocr/issues).</sub>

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

Passports, ID cards, forms, tables, formulas and documents, as data with
[`anaksor.fields`](#fields). These are made-up specimens (invented people and numbers, the test
state UTO), photographed on a desk.

<table>
  <tr>
    <td width="34%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-passport.jpg" alt="A photographed specimen passport with 15 detected lines boxed, the first zone line in red"></td>
    <td width="33%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-id_card-front.jpg" alt="The front of a photographed specimen Khmer ID card with 8 detected lines boxed"></td>
    <td width="33%"><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-form.jpg" alt="A photographed Khmer form in three sections with 17 detected lines boxed"></td>
  </tr>
  <tr>
    <td>A passport: 15 lines; every zone value proved by its check digits</td>
    <td>An ID card: 8 lines on the front, the zone on the back</td>
    <td>A form: 17 lines, as label and value pairs in three sections</td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-table.jpg" alt="A photographed Khmer invoice at a slant with 14 detected lines boxed"></td>
    <td><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-formula.jpg" alt="A photographed page with two numbered formulas and 8 detected lines boxed"></td>
    <td><img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/sample-document-p1.jpg" alt="The first page of a photographed Khmer document with 12 detected lines boxed"></td>
  </tr>
  <tr>
    <td>An invoice at a slant: 14 lines, as a table row by row</td>
    <td>A formula page: 8 lines; two formulas with their numbers</td>
    <td>A document: 12 lines on page 1, as an outline of chapters and articles</td>
  </tr>
</table>

The passport, as data. `-f fields` prints the document's kind and fields as JSON; here `jq`
keeps the parts a KYC check reads first:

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

The printed surname was misread as SAC; the field keeps the machine-readable zone's SAO and
the disagreement comes back as a warning to review. The same from Python:

```python
import anaksor

pages = anaksor.OCR(regions=True).read("docs/samples/passport-0-page.photo.jpg")
data = anaksor.fields.extract(pages)
data["kind"], data["fields"]["document_number"], data["mrz"]["valid"]
# ('passport', 'K64759382', True)
```

Each page above, its full result and how to make more are in [`docs/samples/`](docs/samples/).

## Accuracy, speed and limitations

All accuracy numbers were measured on an NVIDIA GeForce RTX 5090 (32 GB).

<img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/bench-detection.png" alt="Bar chart: text-line detection F1 of v3, v2 and a Chinese baseline">

<img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/bench-recognition.png" alt="Bar chart: text-line recognition accuracy of v4 and v3, by script">

<img src="https://raw.githubusercontent.com/SokhengDin/anaksor-ocr/master/docs/images/bench-speed.png" alt="Bar chart: seconds per image for ONNX Runtime and PyTorch on an Apple M4 Max">

Speed was measured on an Apple M4 Max, once the models were loaded; your machine will differ.

| Part | Measured on | Result |
|---|---|---|
| Detection v3 | KhmerST validation photos | precision 0.75, recall 0.79 |
| Detection v3 | HierText validation: English on photos | precision 0.76, recall 0.69 |
| Detection v3 | synthetic pages | precision 0.998, recall 0.998 |
| Recognition v4 | 3,878 real validation lines (Khmer, Latin, mixed and other) | 86.7% exactly right, 1.38% character error |
| Recognition v4 | the 2,497 Khmer-only lines among them | 90.1% exactly right, 0.73% character error |

KhmerST labels only some of the text in each photo. When detection is scored, text that has
no label but was found by another detector is ignored ("don't care"), which makes precision
look slightly better than it is.

- Printed Khmer reads best: documents, receipts and signs.
- English and other Latin text on photos is weaker: the detector can miss it on signs, and the
  recogniser saw little real English during training.
- Handwriting and decorative lettering are weak. Check each line's `rec_score`, or use
  `--highlight-low` for Word output.
- Page regions (`regions=True`) have their own limits; see [Page regions](#page-regions).

Training data and its licences are listed in the model card on
[Hugging Face](https://huggingface.co/Sokheng/anaksor-ocr).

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
```

Python 3.11+. For a specific CUDA build of PyTorch, install `torch` from
[pytorch.org](https://pytorch.org/get-started/locally/) first; for ONNX Runtime on CUDA,
`pip install onnxruntime-gpu`. The weights (about 95 MB for ONNX Runtime, 113 MB for
PyTorch) download to `~/.cache/anaksor` on first use.

### Backends

anaksor runs on one of two backends. Both give the same boxes and the same text.

| | ONNX Runtime | PyTorch |
|---|---|---|
| Install | `pip install anaksor-ocr` (small, the default) | `pip install "anaksor-ocr[torch]"` (several GB with CUDA) |
| Devices | CPU; CUDA with `onnxruntime-gpu` | CPU, CUDA, Apple MPS |
| Speed on CPU | slower | about twice as fast |
| Weights | `.onnx` graphs | `.safetensors` and `.pth` checkpoints |
| Recognition heads | CTC, CPPD | CTC, SMTR (`decoder="gtc"`), CPPD |

anaksor uses PyTorch if it is installed, and ONNX Runtime otherwise. To choose, pass
`backend="onnx"` or `backend="torch"` (`--backend` on the command line). An `.onnx` weights
file always runs in ONNX Runtime.

## Command line

```bash
anaksor photo.jpg                       # text to stdout
anaksor scan.pdf -o scan.docx           # Word, layout rebuilt
anaksor scan.pdf -o scan-searchable.pdf # page images + selectable text
anaksor *.jpg -o out/ -f json           # one JSON per image
anaksor scan.pdf --pages 1-3,7 --device cuda
anaksor letter.jpg -o letter.docx --regions   # header, footer, logos, stamps, formulas
anaksor passport.jpg --regions -f fields      # the document's kind and fields, as JSON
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

`ocr(image)` takes a path, bytes, a PIL image or an RGB NumPy array. Useful options:

| Option | Default | Effect |
|---|---|---|
| `pad_y`, `pad_x` | 0.16, 0.10 | margin around each line before reading, as a fraction of its height |
| `min_rec_score` | 0.5 | drop lines read with less confidence |
| `unclip_ratio` | 1.5 | how much each detected box is enlarged; larger values merge more boxes |
| `scales` | `(1.0,)` | extra detection scales, e.g. `(1.0, 1.6)` for small text |

The detector and recogniser can be used on their own: `anaksor.Detector().detect(img)` and
`anaksor.Recognizer().recognize([crop, ...])`.

## Page regions

`OCR(regions=True)` (`--regions` on the command line) also runs a layout model once per page
and labels the page's parts: header, footer, titles, figures and logos, stamps, formulas and
tables. It is off by default: the model is a 126 MB download (134 MB as ONNX) and takes about
2.5 s per page on a 2-core CPU.

```python
ocr = anaksor.OCR(regions=True)
result = ocr("letter.jpg")
for block in result["blocks"]:
    print(block["type"], block.get("role") or block.get("kind"), block["text"][:40])
```

With regions on, every block has a `type`; without them the result is the same as before.

| Field | Blocks | Value |
|---|---|---|
| `type` | all | `text`, `figure`, `seal`, `formula` or `table` |
| `role` | `text` | `header`, `footer`, `doc_title`, `title`, `footnote`, `page_number`, `caption`, `formula_number` or `text` |
| `kind` | `figure` | `logo` (an image of at most 6% of the page, its centre in the top 22%), `image` or `chart` |
| `score` | `figure`, `seal`, `formula`, `table` | the layout model's confidence |
| `ring_text`, `ring_score` | `seal` | a round stamp's ring text, read again from the unwrapped ring, and its mean confidence |
| `latex` | `formula` | always `None` (no formula model) |
| `ocr_text` | `formula` | what the text recogniser read in the formula |
| `text`, `lines` | all | the text and line indices inside the block, as before |

- A line belongs to the smallest region holding its centre, and a block splits where its lines
  change region, so a header the reading order glued to a title comes out on its own.
- A footnote level with the footer is footer, and so is body text set apart at the foot of a
  portrait page (a letterhead's address and phone number) that the model left untagged.
- Regions below their score floor are ignored: 0.6 for formulas, 0.5 for the rest.
- `result["text"]` leaves formulas out; their reading stays in `ocr_text` and in `lines`.
- Word export: one section per page; header, footer and page-number blocks go into that page's
  Word header and footer, and figures, stamps and formulas are cropped from the page image as
  pictures (keep the images: `ocr.read(..., keep_images=True)`). The searchable PDF keeps every
  line in its text layer.

Limits:

1. No signature detection: the layout model has no signature class; that needs a fine-tune.
2. No LaTeX for formulas: `latex` stays `None`.
3. Table blocks hold text only; `anaksor.fields` gives their rows and cells.
4. The layout model is not fine-tuned on Khmer pages.

`anaksor.layout_detector.LayoutDetector` runs the layout model on its own and
`anaksor.regions` does the routing. Both backends run it and give the same regions (same
labels and box counts, boxes within 0.001 px on 20 checked pages).

## Fields

`anaksor.fields.extract` turns OCR results into data: what kind of document it is and what it
says. It takes one page or several (an ID card's front and back, a long form, a whole
document), and also the OCR API's JSON. Tables and formulas need page regions; the rest works
without them, better with.

```python
pages = anaksor.OCR(regions=True).read("card.jpg")
data = anaksor.fields.extract(pages)
data["kind"]        # "passport", "id_card", "form" or "document"
data["fields"]      # {"surname": "SOK", "birth_date": "1990-01-15", "document_number": ...}
```

What it returns for each kind of document is pictured under [What it reads](#what-it-reads).

| Key | Value |
|---|---|
| `schema` | `1`; a key's meaning changes only with a new number |
| `kind` | `passport` (TD3 machine-readable zone, or a passport title with its fields), `id_card` (TD1/TD2 zone, or a card title with its fields), `form` (much of the body is label: value pairs, more of them than table rows), else `document` |
| `fields` | passport and ID card: `document_code`, `issuing_country`, `document_number`, `surname`, `given_names`, `name`, `name_latin`, `nationality`, `birth_date`, `sex`, `height_cm`, `place_of_birth`, `address`, `issue_date`, `expiry_date`, `marks`, as far as the card prints them |
| `details` | per field: `value`, `source` (`mrz` or `printed`), the `printed` and `mrz` values, `check` (its check digit: `True`, `False`, `None` when unreadable), `agree` (printed and zone the same?), `score` (the lowest recogniser confidence of its lines) |
| `warnings` | what a KYC check should look at, each `{"code", ...}`: `no_mrz`, `mrz_check_failed` and `mrz_check_unreadable` (+ `check`), `names_guessed`, `missing` (+ `field`), `fields_disagree` (+ `field`, `printed`, `mrz`), `low_confidence` (+ `field`, `score` under 0.85; not for a zone value its check digits prove), `expired` (+ `expiry_date`) |
| `mrz` | the machine-readable zone: its fields, each check digit's verdict, and `valid` |
| `pairs` | every label: value pair (`label`, `value`, `page`, `lines`, `score`) with the `section` it falls in |
| `sections` | headings in order: `title`, `level` (0 is the document's title), `page`, `text` |
| `tables` | each table's `rows` of cell texts, from the line parts or from the API's table `html` |
| `formulas` | each formula's `box`, `number` ("(1)" beside it), `ocr_text`, `inline`; `latex` is `None` |

- Printed labels are Khmer, English or both ("នាមត្រកូល / Surname") and match loosely, so a
  misread letter still finds its field. Dates become ISO dates, sex `M` or `F`.
- Machine-readable zones (ICAO 9303) are read with their check digits; letters and digits
  misread for each other are put back field by field. Fillers (`<`) the recogniser drops,
  merges or reads as other marks don't shift the fields: each is read from its own end of
  the line.
- Each field takes the zone's value when its check digit holds; names, sex and codes, which
  have none, take it when every check digit holds; otherwise the printed value. Where the
  two differ, `warnings` says so.
- Pairs: `label: value`, `label ៖ value`, dotted leaders, a value far to the right (another
  part or line at the same height), several pairs on one line, and values that wrap. Each
  pair's section is the nearest heading above it, in its own column first.
- Sections: ក្បាល > ជំពូក > ផ្នែក > មាត្រា (and Part, Chapter, Section, Article), then
  lettered headings ("ក.", "A."), then numbered ones by depth ("1.", "2.3"); running heads and
  page numbers are left out.
- A value the detector misses can't be paired. Small or isolated text (an invoice number set
  apart) is found with a second detection scale: `ocr(image, scales=(1.0, 1.6))`.

- Tables: rows of a page photographed at a slant are straightened first.

Limits: no signatures, checkboxes or handwriting; no LaTeX for formulas; a misread value stays
misread. It reads what a document says; it does not tell a genuine document from a forged one,
or its holder from someone else.

### Measured on synthetic documents

`tools/synthetic.py` makes documents with known answers (made-up people and numbers, the test
state UTO, every page marked SPECIMEN), reads each one clean, scanned, photographed on a desk,
at half resolution and with glare, and scores `extract` check by check. Five of each kind, one
detection scale; the share of checks right:

| Kind | clean | scan | photo | low | glare |
|---|---|---|---|---|---|
| passport | 100% | 100% | 100% | 94% | 100% |
| ID card (front and back) | 95% | 100% | 100% | 98% | 95% |
| form | 98% | 100% | 100% | 100% | 98% |
| invoice table | 100% | 100% | 100% | 99% | 100% |
| formula page | 100% | 100% | 100% | 100% | 100% |
| two-page document | 98% | 100% | 95% | 100% | 98% |

What still fails: a Khmer vowel at the very end of a line is sometimes dropped ("ដារា" read
"ដារ"); a TD1 composite check digit next to a run of fillers is unreadable (`None`, and a
`mrz_check_unreadable` warning) while the number and both dates verify; a passport's zone at
half resolution; a chapter heading whose number and name aren't joined. Pages, results and the
full report: [`docs/samples/`](docs/samples/).

```bash
python tools/synthetic.py make  bench --count 5      # needs Chromium (Playwright's headless shell)
python tools/synthetic.py run   bench                # bench/report.md
```

## Weights

Each model comes as two files. Only the one for your backend is downloaded:

| Backend | File |
|---|---|
| `onnx` | ONNX graph (`.onnx`) |
| `torch` | PyTorch weights (`.safetensors`) |

anaksor looks for them in this order and uses the first it finds:

1. a path you pass: `det_weights=` / `rec_weights=` (or `--det-weights` / `--rec-weights`);
2. the folder in `$ANAKSOR_WEIGHTS_DIR`;
3. the cache, `~/.cache/anaksor` (or `$ANAKSOR_HOME`), filled on first use from the
   Hugging Face repo [`Sokheng/anaksor-ocr`](https://huggingface.co/Sokheng/anaksor-ocr).

Downloads are safe and repeatable:

- each file is checked against the SHA-256 in its model spec before it is used, and a file
  without one is never downloaded;
- neither format can run code when it is loaded;
- files come from the Hub commit this release was built for (rec v4 + mobile DBNet++,
  `7b88e65`), so a later upload never changes your results. `ANAKSOR_HF_REVISION` picks another
  commit. The earlier detector stays available as `Detector("det-repvit-db-v3")`, from its own
  commit (`5c9f76c`).

**Offline machines:** run `anaksor --fetch-models` on a machine with internet, then copy the
two files for your backend into `$ANAKSOR_WEIGHTS_DIR` on the offline one (three with
`--regions`).

The layout model for page regions is PaddlePaddle's PP-DocLayout_plus-L (Apache-2.0),
re-hosted unchanged in the same Hugging Face repo with its `config.json`, plus its ONNX export;
`layout_weights=` passes your own copy.

### Other models

You can also run your own models trained with OpenOCR-style configs, the format used to train
these models. Make a spec from the training config. The tools are in the repository, not the
installed package, so run them from a clone:

```bash
git clone https://github.com/SokhengDin/anaksor-ocr && cd anaksor-ocr
python tools/spec_from_config.py path/to/svtrv2_cppd_khmer.yml --out specs/
```

```python
rec = anaksor.Recognizer("specs/rec-svtrv2-cppd-khmer.yml", weights="best.pth")
ocr = anaksor.OCR(recognizer=rec)
```

For the onnx backend, export the weights (needs `[export]`); the spec already names the
`.onnx` file, so only the printed SHA-256 goes into `weights.onnx_sha256`:

```bash
python tools/export_onnx.py --rec best.pth --rec-spec specs/rec-svtrv2-cppd-khmer.yml --out onnx/
```

Supported: detection DBNet and DBNet++ with RepViT, and DBNet++ with ResNet-50-DCN (PyTorch
backend only); recognition SVTRv2 (any size) with RCTC + SMTR heads
(`GTCDecoder`, also with the training-only count head), RCTC alone, or CPPD. The `.pth`
checkpoints load as they are, with `weights_only`, so no code runs;
`tools/convert_weights.py` turns them into `.safetensors`. A CPPD head has no per-column output, so lines wider than
its input are read in overlapping windows joined where their texts overlap, instead of by
CTC character positions.

## Security

Image inputs are decoded only as JPEG, PNG, WEBP, BMP or TIFF, weights are loaded without
running code, and dependency floors exclude versions with known vulnerabilities (checked with
`pip-audit` in CI). See [SECURITY.md](SECURITY.md).

## Development

```bash
uv venv && uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
uv pip install -e ".[all]" pytest ruff pip-audit onnx onnxscript
pytest                                    # no weights or network needed
ANAKSOR_TEST_WEIGHTS=/path/to/weights pytest -m weights
ruff check src tests tools && ruff format --check src tests tools
```

The website (landing page, demo, documentation) is a Next.js app in `web/`; see
[web/README.md](web/README.md).

Layout of the package:

| Module | Role |
|---|---|
| `ocr.py` | `OCR`: detect, crop, recognise, lay out |
| `detector.py`, `recognizer.py` | the two models |
| `layout.py` | reading order: XY-cut columns, lines, paragraphs |
| `layout_detector.py` | the page layout model (regions) |
| `regions.py` | page regions: roles, figures, stamps, formulas, tables |
| `longline.py` | lines wider than the recogniser's input: windows stitched by CTC positions (CPPD: by text overlap) |
| `geometry.py` | box maths and crops |
| `text.py` | Khmer normalisation and the recognition charset |
| `inputs.py` | images (format allowlist) and PDF pages |
| `export/` | searchable PDF and Word |
| `models.py` | model specs, weights download, checksum and safe loading |
| `runtime.py` | where the networks run: PyTorch or ONNX Runtime |
| `onnx_export.py` | ONNX export (fused, dynamic shapes, checked against PyTorch) |
| `nets/` | the networks: DBNet / DBNet++ (RepViT, ResNet-50-DCN), SVTRv2 with RCTC, SMTR or CPPD heads, RT-DETR-L (page layout); `fuse.py` folds batch norms |
| `db_boxes.py` | text boxes from the detector's probability map |
| `decoding.py` | charsets, CTC, SMTR and CPPD decoding |

Releasing a new version: see [RELEASING.md](RELEASING.md).

## Credits and licence

Apache-2.0. The networks are implemented from their papers, with the layer layout and
tensor names of the [OpenOCR](https://github.com/Topdu/OpenOCR) implementations the models
were trained with (see [NOTICE](NOTICE)). The page layout network (`nets/rtdetr.py`) is ported
from PaddleX and Hugging Face transformers (Apache-2.0), and its weights are PaddlePaddle's
[PP-DocLayout_plus-L](https://huggingface.co/PaddlePaddle/PP-DocLayout_plus-L_safetensors)
(Apache-2.0).

- DBNet: Liao et al., *Real-time Scene Text Detection with Differentiable Binarization*, AAAI 2020
- DBNet++: Liao et al., *Real-Time Scene Text Detection with Differentiable Binarization and Adaptive Scale Fusion*, TPAMI 2022
- RepViT: Wang et al., *RepViT: Revisiting Mobile CNN From ViT Perspective*, CVPR 2024
- SVTRv2: Du et al., *SVTRv2: CTC Beats Encoder-Decoder Models in Scene Text Recognition*, ICCV 2025
- SMTR: Du et al., *Out of Length Text Recognition with Sub-String Matching*, AAAI 2025
- CPPD: Du et al., *Context Perception Parallel Decoder for Scene Text Recognition*, TPAMI 2025
- RT-DETR: Zhao et al., *DETRs Beat YOLOs on Real-time Object Detection*, CVPR 2024
- PP-DocLayout: Sun et al., *PP-DocLayout: A Unified Document Layout Detection Model to Accelerate Large-Scale Data Construction*, 2025
