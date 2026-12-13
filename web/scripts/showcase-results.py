"""Read the showcase photos with the real models and save each result next to its photo.

    .venv/bin/python web/scripts/showcase-results.py          # from the repository root: every photo
    .venv/bin/python web/scripts/showcase-results.py serc     # only these

public/showcase/<id>.jpg -> public/showcase/<id>.json, in the OCR API's shape (src/lib/types.ts
OcrPage: `results` for the blocks, `time` in seconds plus `timing`), so the site can show them
like the demo's sample. Run it again whenever a photo changes. The weights come from the cache
(`anaksor --fetch-models --regions` downloads them). The pages in REGIONS are read with page
regions on, so their blocks carry `type`, `role`, `kind` and the rest, as the API sends them.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from anaksor import OCR

SHOWCASE = Path(__file__).resolve().parent.parent / "public" / "showcase"
IDS = ("document", "receipt", "sign", "serc")
REGIONS = {"serc"}
EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
SCORES = ("rec_score", "det_score", "score", "ring_score")


def api_page(page: dict) -> dict:
    """A page from OCR.read() in the API's shape, scores rounded to keep the file small."""

    def scores(item: dict) -> dict:
        return {**item, **{k: round(item[k], 3) for k in SCORES if item.get(k) is not None}}

    return {
        "text": page["text"],
        "results": [scores(b) for b in page["blocks"]],
        "lines": [scores(line) for line in page["lines"]],
        "width": page["width"],
        "height": page["height"],
        "time": page["time"]["total"],
        "timing": page["time"],
    }


def main(ids: list[str]) -> int:
    unknown = set(ids) - set(IDS)
    if unknown:
        print(f"unknown ids: {', '.join(sorted(unknown))} (known: {', '.join(IDS)})", file=sys.stderr)
        return 2
    readers: dict[bool, OCR] = {}
    for id_ in ids or IDS:
        photo = next((SHOWCASE / f"{id_}{ext}" for ext in EXTENSIONS if (SHOWCASE / f"{id_}{ext}").is_file()), None)
        if photo is None:
            print(f"skip {id_}: no photo in {SHOWCASE}", file=sys.stderr)
            continue
        regions = id_ in REGIONS
        if regions not in readers:
            readers[regions] = OCR(regions=regions)
        page = api_page(readers[regions].read(photo)[0])
        out = SHOWCASE / f"{id_}.json"
        out.write_text(json.dumps(page, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"{photo.name} -> {out.name}: {len(page['lines'])} lines, {page['time']:.2f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
