"""Check your own bill: a photo, a scan or a PDF.

    python scripts/check_document.py bill.jpg                   # needs a GPU: one with 20 GB, or two with 15 GB each
    python scripts/check_document.py scans/ --kind gst          # a whole folder; gst, trade, slip or receipt instead of guessing
    python scripts/check_document.py bill.jpg --api             # no GPU: the page is sent to BharatGen's Patram API (key: patram_trust/api.py)
    python scripts/check_document.py reports/bill.json          # judge saved answers again, no GPU

To correct marked values and save to Excel or Tally: python scripts/demo.py reports/bill.json

A file that cannot be opened or read is named at the end, and the others are still done. Is this computer ready? python scripts/smoke_test.py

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

LARGEST = 25_000_000      # pixels of a page; A4 at 300 dpi has under 9 million
LEAST, NARROW = 56, 50    # a page thinner than this many pixels, or this many times longer than wide, gets a white margin: the model cannot take it as it is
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
        yield path.stem + (f"-page{n}" if len(found) > 1 else ""), usable(image.convert("RGB"))


def usable(image):
    """An ordinary page comes back untouched. A tiny or extremely narrow one gets a margin, a huge one is made smaller."""
    from PIL import Image
    w, h = image.size
    if w * h > LARGEST:
        image.thumbnail([int(x * (LARGEST / (w * h)) ** 0.5) for x in (w, h)])
        w, h = image.size
    size = max(w, LEAST, -(-h // NARROW)), max(h, LEAST, -(-w // NARROW))
    if size == (w, h):
        return image
    page = Image.new("RGB", size, "white")
    page.paste(image, ((size[0] - w) // 2, (size[1] - h) // 2))
    return page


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
    done, failed, taken, ask = [], [], set(), None

    def own_name(name: str, f: Path) -> str:       # bill.jpg and bill.pdf must not overwrite each other's report
        name = name if name.lower() not in taken else f"{name}-{f.suffix[1:].lower()}"
        while name.lower() in taken:
            name += "-2"
        taken.add(name.lower())
        return name

    def fail(f: Path | str, e: Exception) -> None:
        said = " ".join(str(e).split())[:300]
        if "out of memory" in said.lower():
            said = "the GPU ran out of memory. Close other programs that use it, or use --api"
        failed.append(str(f))
        print(f"\n{f}: could not be read ({type(e).__name__}: {said})", flush=True)

    for f in files:
        if f.suffix.lower() == ".json":
            try:
                saved = json.loads(f.read_text(encoding="utf-8"))
                done.append(finish(own_name(f.stem, f), saved["reading"], a.out, saved.get("image"), save=False))
            except (ValueError, KeyError, TypeError) as e:
                fail(f, e)
            continue
        try:
            sheets = list(pages(f))
        except Exception as e:  # noqa: BLE001  (a broken file, a locked PDF: name it and go on)
            fail(f, e)
            continue
        if ask is None:
            ask = hosted() if a.api else (load or patram)(a.model)
        for name, image in sheets:
            name, turned = own_name(name, f), 0.0
            try:
                if not a.no_straighten:
                    image, turned = level(image)
                print(f"\nreading {name}" + (f", turned level by {turned} degrees" if turned else "") + " ...", flush=True)
                done.append(finish(name, read(ask, image, a.kind), a.out, report.data_url(image)))
            except Exception as e:  # noqa: BLE001  (one page that fails must not cost the others)
                fail(name, e)
    if failed:
        sys.exit(f"\n{len(done)} pages done, {len(failed)} could not be read: {', '.join(failed)}")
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
