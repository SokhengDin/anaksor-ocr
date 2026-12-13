# Changelog

## 0.5.0 (2026-12-13)

- Rebuilt PDF: `-f rebuilt-pdf` / `export.to_rebuilt_pdf(pages)`, the page rebuilt like the Word
  file (header, footer, tables, pictures) with Khmer set in Noto Sans Khmer (shipped). Text
  copies and searches as read. Needs `anaksor-ocr[rebuilt-pdf]` (PyMuPDF, AGPL-3.0).
- Word: tables are real Word tables.
- Tables: a cell's text that runs onto a second line no longer becomes a row of its own.

## 0.4.0 (2026-12-13)

- Fields, from a run on synthetic documents (ID card, passport, form, invoice, letter: 33/52
  checks on 0.3.0, 51/52 now, 52/52 with `scales=(1.0, 1.6)`):
  - a numbered heading needs a dot ("1.", "2.3"): a date ("១២ មេសា ១៩៩៨") or a phone number
    is no heading; lettered headings ("ក.", "A.") rank between Article and numbers;
  - a pair's section is the nearest heading above it, in its own column first;
  - a heading is never a bare label or a value;
  - a `:` between digits (a time "៧:៣០") is no separator, and a line part that ends in a
    separator takes the line's next parts as its value;
  - pairs in a header or footer don't make a page a form, nor do a few pairs over a bigger
    table (an invoice).
- Page regions: text the layout model leaves as body at the foot of a portrait page, set apart
  from the body, is footer (a letterhead's address and phone number).
- Fields for KYC: `schema` (1), `details` (each field's value, source, printed and zone values,
  check digit verdict, agreement and recogniser score) and `warnings` (no zone, a check digit
  failed or unreadable, names guessed, a field missing, printed and zone values that differ, low
  confidence, expired); each pair has a `score`.
- Machine-readable zones: fillers the recogniser drops, merges or misreads no longer shift the
  fields; a check digit is `True`, `False` or `None` (unreadable); a zone value wins field by
  field when its check digit holds.
- Bilingual labels on one line ("ប្រភេទ / Type: P   លេខកូដប្រទេស / Code: UTO") split into
  their pairs.
- Tables: rows of a page photographed at a slant are straightened; column spans that nearly
  touch are one column.
- `tools/synthetic.py`: made-up passports, ID cards, forms, invoices, formula pages and
  documents with known answers, read clean, scanned, photographed, at half resolution and with
  glare, and scored field by field; sample results in `docs/samples/`, and each kind's
  photographed page with its lines boxed in the README.

## 0.3.0 (2026-12-13)

- Fields: `anaksor.fields.extract(pages)` and `anaksor -f fields` return a document's kind
  (`passport`, `id_card`, `form` or `document`) and its contents as data:
  - passport and ID card fields from the printed labels (Khmer and English) and from the
    machine-readable zone (ICAO 9303 TD1, TD2, TD3) with its check digits verified;
  - every label: value pair of a form, with the section it belongs to;
  - headings and sections with their levels, without running heads and page numbers;
  - table rows and cells, from the line parts or the OCR API's table HTML;
  - formulas with their equation number and whether they sit inside a sentence.
  It reads the package's results and the OCR API's JSON, one page or several.
- Word export: a footnote level with the footer is part of the footer, and a footer in columns
  is laid out side by side.

## 0.2.0 (2026-12-13)

- Page regions, opt in: `OCR(regions=True)` / `anaksor --regions`. A layout model (RT-DETR-L
  with PaddlePaddle's PP-DocLayout_plus-L weights, Apache-2.0) runs once per page, threshold 0.5,
  and every block gets a `type`:
  - `text` blocks get a `role`: `header`, `footer`, `doc_title`, `title`, `footnote`,
    `page_number`, `caption`, `formula_number` or `text`. A line belongs to the smallest region
    holding its centre, and a block splits where its lines change region.
  - `figure` blocks (`kind`: `logo`, `image` or `chart`; a logo is an image of at most 6% of the
    page whose centre is in its top 22%), `seal` and `formula` blocks, with the layout `score`.
  - Round stamps (aspect at most 1.3) are unwrapped with a polar warp (cut at 6 o'clock, outer
    edge up) and read again: `ring_text`, `ring_score`.
  - Formulas: `latex` is `None`, `ocr_text` keeps the recogniser's reading, and the page `text`
    leaves formulas out.
  - `table` blocks with their lines' text.
  - Score floors: formula 0.6, everything else 0.5.
- Word export with regions: one section per page; header, footer and page-number blocks go into
  that page's Word header and footer; figures, stamps and formulas are cropped from the page
  image as pictures. The searchable PDF keeps every line in its text layer.
- Off by default: the layout model is a 126 MB download (134 MB as ONNX) and takes about 2.5 s
  per page on a 2-core CPU. With `regions=False` the results are the same as 0.1.4.
- Both backends run the layout model. Its ONNX export matches PyTorch on 20 pages (same labels
  and box counts, boxes within 0.001 px). `tools/export_onnx.py --layout` exports it.
- The layout network is ported to plain PyTorch (`anaksor.nets.rtdetr`), with no OpenOCR or
  Paddle dependency, and loads the published `.safetensors` weights unchanged. The weights,
  their `config.json` and the ONNX graph are re-hosted at `Sokheng/anaksor-ocr`.

Limits of page regions in this release:

1. No signature detection: the layout model has no signature class; that needs a fine-tune.
2. No LaTeX for formulas: `latex` stays `None`.
3. Tables come back as text only, with no structure.
4. Regions run on both backends: the ONNX export passed its check, so they don't need the
   torch backend.
5. The layout model is not fine-tuned on Khmer pages.

## 0.1.4 (2026-11-04)

- Mobile DBNet++ (`det-repvit-dbpp-v1`) is the default detector: `anaksor.OCR()` uses it with
  no setup. Upright text is on par with det v3; rotated text is better (hmean on HierText val:
  45° 0.30 → 0.42, 90° 0.47 → 0.59, 135° 0.31 → 0.47).
- Weights come from Hub commit `7b88e65` (tag `rec-v4-det-dbpp-v1`).
- Det v3 stays available as `Detector("det-repvit-db-v3")`. A spec can pin its own Hub commit
  with `weights.revision`, which wins over `ANAKSOR_HF_REVISION`.

## 0.1.1 (2026-11-03)

No code changes: the package is the same as 0.1.0.

- README: badges, a quick start, examples of real pages read by the released models (line
  boxes drawn on each photo, the text of a road sign), and image credits.
- Release steps in the README match the release workflow: bump, tag, then approve the `pypi`
  environment.

## 0.1.0 (2026-11-03)

First release, extracted from the Alpha-OCR project that serves https://ocr.sokhengdin.dev.

- `anaksor.OCR`: detection (DBNet, RepViT) and recognition (SVTRv2, CTC) of Khmer text,
  reading order with columns, receipts and paragraphs, long lines read in stitched windows.
- PDF input (`anaksor-ocr[pdf]`), searchable PDF and Word export (`anaksor-ocr[docx]`).
- `anaksor` command line.
- Weights as `.safetensors`, downloaded on first use and checksum-verified.
- Line crop margin 0.22 / 0.20 of the line height for the v3 recogniser.
- Default models: recognition v4 (SVTRv2-B, crop margin 0.16 / 0.10) and detection v3,
  published at https://huggingface.co/Sokheng/anaksor-ocr (tag `rec-v4-det-v3`). The v2 / v3
  specs stay bundled (`"det-repvit-db-v2"`, `"rec-svtrv2-v3"`); their weights aren't published.
- Weights are only downloaded when the spec pins their SHA-256 (`ANAKSOR_ALLOW_UNVERIFIED=1`
  for your own unhashed uploads). They come from the release's Hub commit (`5c9f76c`, the
  repo's `_latest` files there), not `main`; `ANAKSOR_HF_REVISION` picks another.
- Own implementation of the networks (`anaksor.nets`: RepViT + DBNet, SVTRv2 with RCTC and
  SMTR heads), the DB box extraction and the CTC / SMTR decoding; no vendored OpenOCR code.
- `[export]` needs `onnx>=1.22` (earlier releases have the external-data path traversal and
  shape-inference advisories fixed in 1.21 / 1.22).
  Checkpoints trained in Alpha-OCR (`.pth` or converted `.safetensors`) load unchanged, and
  the outputs match the training-time implementation (golden tests in `tests/data`).
- CPPD recognisers (`CPPDDecoder`); long lines without CTC positions are joined on the
  overlap of their windows' texts.
- `tools/spec_from_config.py`: a spec from any Alpha-OCR training config (rec v2/v3/v4,
  CPPD, det v2/v3), so its `best.pth` loads directly.
- Two backends: ONNX Runtime (default install, no PyTorch) and PyTorch (`[torch]`), chosen
  with `backend=` / `--backend`; same boxes and text. `tools/export_onnx.py` exports the
  detector and the CTC / CPPD recognisers with dynamic shapes, checked against PyTorch.
  Specs name the graph in `weights.onnx` (+ `onnx_sha256`).
- Batch norms and RepViT's re-parameterisable branches are folded into single convolutions
  when a model loads (`fuse=True`): same output, detection about 2.5x faster on CPU.

