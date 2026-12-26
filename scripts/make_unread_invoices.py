"""100 different invoices that neither Patram nor the rules have seen, one damage each, for one frozen test of the rules with the enlarged look.

    python scripts/make_unread_invoices.py      # -> data/unread_invoices/{images,labels,manifest.jsonl}, outputs/day7/unread_pages_*.zip and unread_invoices.ipynb

The stress sets of day 5 hold many pages but only 10 + 10 invoices, so their pages repeat each other. Here every page is another invoice (seed 41).
What happens to how many was fixed before any page was read. Each page is read as scripts/check_document.py would read it: turned level, then all questions.
The notebook prints no scores. Nobody looks at the answers before the rules are frozen; they are scored once, by scripts/score_enlarged.py.
"""
from __future__ import annotations

import copy
import json
import random
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.synth.damage import damage  # noqa: E402
from patram_trust.synth.invoice_data import sample_invoice  # noqa: E402
from patram_trust.synth.render import build_html, render_png  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402
from scripts.make_stress_set import misprint  # noqa: E402
from scripts.make_teammate_notebooks import CHECK, LOAD, WRITE  # noqa: E402

OUT, SEED, SCALE = ROOT / "data/unread_invoices", 41, 1.5
PLAN = {("clean", ""): 20, ("blur", "medium"): 12, ("blur", "strong"): 12, ("photocopy", "light"): 12, ("photocopy", "strong"): 12, ("skew", "strong"): 12,
        ("misprint", "total"): 10, ("misprint", "line"): 10}
NAME = "patram_5_invoices"
LIMIT, HOURS = 9_000_000, 8          # bytes per upload; no new page is started after this many hours

DEMO = ("data/synth_fresh/images/inv_0037.png", "data/stress/images/hidden-plain-06.png")          # as in scripts/make_demo.py: the names exist in other sets too

READ = f'DEMO = {tuple(Path(d).name for d in DEMO)}\n' + '''# Every page as the document command reads it, one line per page. Nothing is scored here.
import io, zipfile
from PIL import Image
from patram_trust import document
from patram_trust.straighten import LIMIT, straighten
for z in glob.glob("/kaggle/input/**/unread_pages_*.zip", recursive=True):
    zipfile.ZipFile(z).extractall("/tmp/pages")
found = {os.path.basename(p): p for base in ("/kaggle/input", "/tmp/pages") for p in glob.glob(base + "/**/unread-*.jpg", recursive=True)}
assert len(found) == 100, f"{len(found)} of 100 pages found: is the dataset attached?"
ask = lambda image, prompt, budget: runner.ask(model, processor, image, prompt, max_new_tokens=budget)
left = 0
with open(f"{OUT}/unread_invoices.jsonl", "w", encoding="utf-8") as out:
    for n, name in enumerate(sorted(found)):
        if time.time() - T0 > HOURS * 3600:
            left = len(found) - n
            break
        image, start = Image.open(found[name]).convert("RGB"), time.time()
        upright, turned = straighten(image)
        if abs(turned) >= LIMIT:
            upright, turned = image, 0.0
        r = document.read(ask, upright, "gst")
        out.write(json.dumps({"id": name[:-4], "turned": turned, "seconds": round(time.time() - start, 1), "reading": r}, ensure_ascii=False) + "\\n")
        out.flush()
        print(f"{n + 1}/{len(found)} {name} {(time.time() - T0) / 60:.0f} min", flush=True)
# The enlarged look at two pages of the demo, whose other answers we have.
from patram_trust import look
with open(f"{OUT}/demo_look.jsonl", "w", encoding="utf-8") as out:
    for name in DEMO:
        try:
            image = Image.open(next(iter(glob.glob(f"/kaggle/input/**/{name}", recursive=True)))).convert("RGB")
            for r in look.take(ask, image, look.INVOICE):
                out.write(json.dumps({"id": name[:-4], **r}, ensure_ascii=False) + "\\n")
        except Exception as e:                   # only for the demo: it must not cost the run
            print("demo page", name, repr(e)[:200])
with zipfile.ZipFile(f"{OUT}/NAME.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for path in sorted(glob.glob(f"{OUT}/*.jsonl")):
        z.write(path, os.path.basename(path))
        print(os.path.basename(path), sum(1 for _ in open(path, encoding="utf-8")), "lines")
print("Done: send back NAME.zip" if not left else f"NOT complete, {left} pages not read: send back NAME.zip and say so")'''.replace("NAME", NAME)


def pages() -> None:
    import cv2
    from playwright.sync_api import sync_playwright
    for d in ("images", "labels"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    what = [k for k, n in PLAN.items() for _ in range(n)]
    random.Random(SEED).shuffle(what)
    rows = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 860, "height": 1200}, device_scale_factor=SCALE)
        for n, (kind, strength) in enumerate(what):
            rng = random.Random(SEED * 100_003 + n)
            inv = sample_invoice(rng, n)
            pid, more = f"unread-{n:03d}", {}
            if kind == "misprint":
                right, inv = inv.ground_truth(), copy.deepcopy(inv)
                more = {"wrong_on_paper": misprint(inv, strength, random.Random(SEED * 7919 + n)), "true_gold": right}
            html, style = build_html(inv, rng)
            png = OUT / f"images/{pid}.png"
            render_png(page, html, str(png), SCALE)
            img = cv2.imread(str(png))
            png.unlink()
            if kind in ("blur", "photocopy", "skew"):
                img = damage(img, kind, strength, SEED * 1000 + n)
            cv2.imwrite(str(OUT / f"images/{pid}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
            label = {"id": pid, "condition": kind, "strength": strength, "template": style.template, "ground_truth": inv.ground_truth(), **more}
            (OUT / f"labels/{pid}.json").write_text(json.dumps(label, indent=1, ensure_ascii=False), encoding="utf-8")
            rows.append({k: label[k] for k in ("id", "condition", "strength", "template")} | {"image": f"images/{pid}.jpg"})
        browser.close()
    (OUT / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def main() -> None:
    if "--notebook" not in sys.argv:          # with it: only the notebook again, after a change of the code
        pages()
    out, part, size = ROOT / "outputs/day7", 0, 0
    parts = [[]]
    for f in sorted((OUT / "images").glob("*.jpg")):
        if size + f.stat().st_size > LIMIT:
            parts, size = [*parts, []], 0
        parts[-1].append(f)
        size += f.stat().st_size
    for part, files in enumerate(parts):
        with zipfile.ZipFile(out / f"unread_pages_{part}.zip", "w", zipfile.ZIP_STORED) as z:
            for f in files:
                z.write(f, f.name)
        print(f"unread_pages_{part}.zip", len(files), "pages", round((out / f"unread_pages_{part}.zip").stat().st_size / 1e6, 1), "MB")
    make = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    code = "CODE = " + json.dumps({f.name: f.read_text(encoding="utf-8") for f in sorted((ROOT / "patram_trust").glob("*.py"))}, indent=1)
    setup = (f'import glob, json, os, shutil, sys, time, urllib.request\nT0, HOURS = time.time(), {HOURS}\nROOT, OUT = "/tmp/code", "/kaggle/working"\n' + WRITE + "sys.path.insert(0, ROOT)")
    nb = notebook([])
    nb["cells"] = [nb["cells"][0], *map(make, [setup.split("\n")[0] + "\n" + CHECK, code, setup, LOAD, READ])]
    nb["cells"][0]["source"] = ("# Patram reads 100 invoices it has never seen\n\nMade by `scripts/make_unread_invoices.py`. Synthetic invoices. Needs GPU T4 x2, internet, the `HF_TOKEN` "
                                "secret and the private dataset with unread_pages_*.zip. About 5 to 6 hours. Prints no scores.")
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), "unread", "exec")
    (out / "unread_invoices.ipynb").write_text(json.dumps(nb, indent=1), encoding="utf-8")
    mate = ROOT / "outputs/day5/teammate"         # the same for a teammate, who uploads the pages to their own account in one file
    shutil.copyfile(out / "unread_invoices.ipynb", mate / f"{NAME}.ipynb")
    with zipfile.ZipFile(mate / "unread_pages_all.zip", "w", zipfile.ZIP_STORED) as z:
        for f in [*sorted((OUT / "images").glob("*.jpg")), *(ROOT / d for d in DEMO)]:
            z.write(f, f.name)
    print("unread_invoices.ipynb", (out / "unread_invoices.ipynb").stat().st_size // 1000, "kB")


if __name__ == "__main__":
    main()
