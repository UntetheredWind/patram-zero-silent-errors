"""Check your own bill: a photo, a scan or a PDF.

    python scripts/check_document.py bill.jpg                   # needs a GPU: one with 20 GB, or two with 15 GB each
    python scripts/check_document.py scans/ --kind gst          # a whole folder; gst, trade, slip or receipt instead of guessing
    python scripts/check_document.py bill.jpg --api             # no GPU: the page is sent to BharatGen's Patram API (key: patram_trust/api.py)
    python scripts/check_document.py reports/bill.json          # judge saved answers again, no GPU

To correct marked values and save to Excel or Tally: python scripts/demo.py reports/bill.json

Writes reports/<name>.html (the page next to what to look at) and reports/<name>.json (Patram's raw answers and every decision).
Without --api nothing leaves this computer, apart from downloading the model the first time (HF_TOKEN set, terms accepted on its page).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from patram_trust import report  # noqa: E402
from patram_trust.document import KINDS, judge, read  # noqa: E402

IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def pages(path: Path):
    """(name, image) of every page of a file, upright as the camera meant it."""
    from PIL import Image, ImageOps, ImageSequence
    if path.suffix.lower() == ".pdf":
        try:
            import pypdfium2
        except ImportError:
            sys.exit("For PDF files: pip install pypdfium2")
        pdf = pypdfium2.PdfDocument(path)
        found = [page.render(scale=200 / 72).to_pil() for page in pdf]
    else:
        found = [ImageOps.exif_transpose(p.copy()) for p in ImageSequence.Iterator(Image.open(path))]
    for n, image in enumerate(found, 1):
        yield path.stem + (f"-page{n}" if len(found) > 1 else ""), image.convert("RGB")


def level(image):
    """(the page turned level, by how many degrees)"""
    from patram_trust.straighten import LIMIT, straighten
    upright, turned = straighten(image)
    return (image, 0.0) if abs(turned) >= LIMIT else (upright, turned)      # the edge of the search: no rows of text to go by, so leave it alone


def finish(name: str, reading: dict, out: Path, image: str | None = None, save: bool = True) -> dict:
    d = judge(reading)
    kind = KINDS[reading["kind"]] + ("" if reading["chosen"] == "by you" else " (recognised by its text; change with --kind)")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.html").write_text(report.html(name, kind, d, image), encoding="utf-8")
    if save:
        (out / f"{name}.json").write_text(json.dumps({"reading": reading, "result": d, "image": image}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n" + report.text(name, kind, d) + f"\n  report: {out / (name + '.html')}", flush=True)
    return d


def main(argv: list[str] | None = None, load=None) -> list[dict]:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--kind", choices=list(KINDS))
    ap.add_argument("--out", type=Path, default=Path("reports"))
    ap.add_argument("--model", default="bharatgenai/Patram1.5-7B")
    ap.add_argument("--api", action="store_true", help="read through BharatGen's Patram API instead of a GPU here")
    ap.add_argument("--no-straighten", action="store_true", help="leave a crooked page as it is")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files = [f for p in a.files for f in (sorted(x for x in p.iterdir() if x.suffix.lower() in IMAGES | {".pdf"}) if p.is_dir() else [p])]
    for f in files:
        if not f.exists() or f.suffix.lower() not in IMAGES | {".pdf", ".json"}:
            sys.exit(f"{f}: " + ("this kind of file cannot be read; use a photo, a scan or a PDF" if f.exists() else "no such file"))
    done, ask = [], None
    for f in files:
        if f.suffix.lower() == ".json":
            saved = json.loads(f.read_text(encoding="utf-8"))
            done.append(finish(f.stem, saved["reading"], a.out, saved.get("image"), save=False))
            continue
        if ask is None:
            ask = hosted() if a.api else (load or patram)(a.model)
        for name, image in pages(f):
            turned = 0.0
            if not a.no_straighten:
                image, turned = level(image)
            print(f"\nreading {name}" + (f", turned level by {turned} degrees" if turned else "") + " ...", flush=True)
            done.append(finish(name, read(ask, image, a.kind), a.out, report.data_url(image)))
    return done


def hosted():
    from patram_trust import api
    secret = api.key()
    if not secret:
        sys.exit("No API key found. Create one on the API keys page of playground.bharatgen.com and put it in a file .env next to the README: PATRAM_API_KEY=...")
    return api.reader(secret)


def patram(model_id: str):
    try:
        import torch
        ok = torch.cuda.is_available()
    except ImportError:
        ok = False
    if not ok:
        sys.exit("Patram needs a GPU, and none was found here. Use --api (needs a key, see patram_trust/api.py), or notebooks/check_document_kaggle.ipynb on Kaggle's free GPUs.")
    from patram_trust import runner
    model, processor = runner.load(model_id, token=os.environ.get("HF_TOKEN"))
    return lambda image, prompt, budget: runner.ask(model, processor, image, prompt, max_new_tokens=budget)


if __name__ == "__main__":
    main()
