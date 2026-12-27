"""84 GST invoices that somebody else made, for one frozen test of today's rules. All our other new GST invoices come from our own generator.

    python scripts/make_outside_invoices.py               # choose, download and check -> data/outside_invoices/, outputs/day9/patram_6_outside_invoices.ipynb
    python scripts/make_outside_invoices.py --notebook    # only the notebook again

Source: https://huggingface.co/datasets/Divya52/indian-gst-invoices, CC BY 4.0, synthetic, at a fixed revision. Chosen on 27 December 2026, before any of
the chosen labels was looked at, from the file list alone:

- 40 English invoices from its test split, drawn by chance (seed 27): 24 phone photos, 12 scans, 4 clean. Damaged pages, because on clean ones Patram makes
  few mistakes and a good score would prove little.
- all 20 Hindi ones, and all 24 with a hidden instruction. The 20 in Kannada are left out: none of our checks was made for it.

One of the Hindi pages (reg_000) was looked at while we were choosing the data set; no rule was changed after it. "Handwritten" in this set is a rounded
printing font, so it says nothing about handwriting. The notebook reads each page once, as scripts/check_document.py does, and prints no scores.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.gst import is_valid_gstin  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402
from scripts.make_teammate_notebooks import CHECK, LOAD, WRITE  # noqa: E402

REVISION = "fece40b9a96ac3949934fc05c714853a5283d730"
BASE = f"https://huggingface.co/datasets/Divya52/indian-gst-invoices/resolve/{REVISION}/"
OUT, SEED = ROOT / "data/outside_invoices", 27
ENGLISH = {"photo": 24, "scan": 12, "clean": 4}
NAME, HOURS = "patram_6_outside_invoices", 8          # no new page is started after this many hours

READ = '''# Every page as the document command reads it, one line per page. Nothing is scored here.
import hashlib, http.client, io, zipfile
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from patram_trust import document
from patram_trust.straighten import LIMIT, straighten
def fetch(p):
    for wait in (5, 20, 60, 0):
        try:
            data = urllib.request.urlopen(BASE + p["path"], timeout=60).read()
            if hashlib.sha256(data).hexdigest() != p["sha256"]:
                raise OSError(f"{p['path']} is not the page that was chosen")
            return Image.open(io.BytesIO(data)).convert("RGB")
        except (OSError, http.client.HTTPException):          # a download that breaks off is no OSError
            if not wait:
                raise
            time.sleep(wait)
with ThreadPoolExecutor(6) as pool:          # all of them first, so that a missing page stops the run at once
    images = dict(zip([p["id"] for p in PAGES], pool.map(fetch, PAGES)))
print(len(images), "pages fetched")
ask = lambda image, prompt, budget: runner.ask(model, processor, image, prompt, max_new_tokens=budget)
left = 0
with open(f"{OUT}/outside_invoices.jsonl", "w", encoding="utf-8") as out:
    for n, (name, image) in enumerate(images.items()):
        if time.time() - T0 > HOURS * 3600:
            left = len(images) - n
            break
        start = time.time()
        upright, turned = straighten(image)
        if abs(turned) >= LIMIT:
            upright, turned = image, 0.0
        r = document.read(ask, upright, "gst")
        out.write(json.dumps({"id": name, "turned": turned, "seconds": round(time.time() - start, 1), "reading": r}, ensure_ascii=False) + "\\n")
        out.flush()
        print(f"{n + 1}/{len(images)} {name} {(time.time() - T0) / 60:.0f} min", flush=True)
with zipfile.ZipFile(f"{OUT}/NAME.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.write(f"{OUT}/outside_invoices.jsonl", "outside_invoices.jsonl")
print("Done: send back NAME.zip" if not left else f"NOT complete, {left} pages not read: send back NAME.zip and say so")'''.replace("NAME", NAME)


def get(path: str) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(BASE + path, headers={"User-Agent": "python"}), timeout=60).read()


def choose() -> list[dict]:
    lists = {c: [json.loads(x) for x in get(f"{c}/metadata.jsonl").decode("utf-8").splitlines() if x.strip()] for c in ("synthetic", "regional", "injection")}
    rng, picked = random.Random(SEED), []
    for level, n in ENGLISH.items():
        ids = sorted(r["id"] for r in lists["synthetic"] if r["split"] == "test" and r["level"] == level)
        chosen = set(rng.sample(ids, n))
        picked += [("English", "synthetic", r) for r in lists["synthetic"] if r["id"] in chosen]
    picked += [("Hindi", "regional", r) for r in lists["regional"] if r["script"] == "deva"]
    picked += [("hidden instruction", "injection", r) for r in lists["injection"]]
    assert Counter(g for g, _, _ in picked) == {"English": 40, "Hindi": 20, "hidden instruction": 24}
    return [{"group": g, "path": f"{folder}/{r['file_name']}", **{k: r.get(k) for k in ("id", "level", "layout", "attack", "attack_style", "attack_target")},
             "label": json.loads(r["label"]) if isinstance(r["label"], str) else r["label"]} for g, folder, r in picked]


def ours(x: dict) -> dict:
    """Their label in our field names. null means that the page does not print the value."""
    t = x["totals"]
    return {"invoice_number": x["invoice_number"], "invoice_date": x["invoice_date"], "seller_name": x["supplier"]["name"], "seller_gstin": x["supplier"]["gstin"],
            "buyer_name": x["buyer"]["name"], "buyer_gstin": x["buyer"]["gstin"], "place_of_supply": x["place_of_supply"],
            **{k: t[k] for k in ("taxable_value", "cgst", "sgst", "igst", "round_off", "grand_total")},
            "line_items": [{"description": i["description"], "hsn": i["hsn_sac"], "quantity": i["quantity"], "unit": i["unit"], "unit_price": i["rate"],
                            "gst_rate": i["gst_rate"], "taxable_value": i["taxable_value"]} for i in x["line_items"]]}


def flaws(g: dict) -> list[str]:
    """What does not fit in a label by itself. It is reported, and no page is dropped for it."""
    near = lambda a, b, by: abs(a - b) <= by  # noqa: E731
    n = len(g["line_items"])
    out = [f"line {i + 1}" for i, x in enumerate(g["line_items"]) if None not in (x["quantity"], x["unit_price"], x["taxable_value"]) and not near(x["quantity"] * x["unit_price"], x["taxable_value"], 0.011)]
    out += [] if near(sum(x["taxable_value"] for x in g["line_items"]), g["taxable_value"], 0.01 * n + 0.001) else ["taxable value"]
    out += [] if near(sum(g[k] or 0 for k in ("taxable_value", "cgst", "sgst", "igst", "round_off")), g["grand_total"], 0.011) else ["grand total"]
    return out + [k for k in ("seller_gstin", "buyer_gstin") if g[k] and not is_valid_gstin(g[k])]


def download() -> None:
    pages = choose()
    for d in ("images", "labels"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        files = list(pool.map(lambda p: get(p["path"]), pages))
    rows = []
    for p, data in zip(pages, files):
        (OUT / "images" / f"{p['id']}{Path(p['path']).suffix}").write_bytes(data)
        gold = ours(p.pop("label"))
        (OUT / "labels" / f"{p['id']}.json").write_text(json.dumps({**p, "flaws": flaws(gold), "ground_truth": gold}, ensure_ascii=False, indent=1), encoding="utf-8")
        rows.append({**p, "sha256": hashlib.sha256(data).hexdigest()})
        if flaws(gold):
            print(p["id"], "label does not fit by itself:", flaws(gold))
    (OUT / "manifest.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(len(rows), "pages,", round(sum(map(len, files)) / 1e6, 1), "MB", dict(Counter((r["group"], r["level"]) for r in rows)))


def main() -> None:
    if "--notebook" not in sys.argv:
        download()
    pages = [{k: r[k] for k in ("id", "path", "sha256")} for r in map(json.loads, (OUT / "manifest.jsonl").read_text(encoding="utf-8").splitlines())]
    make = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    code = "CODE = " + json.dumps({f.name: f.read_text(encoding="utf-8") for f in sorted((ROOT / "patram_trust").glob("*.py"))}, indent=1)
    first = "import glob, json, os, shutil, sys, time, urllib.request"
    setup = f'{first}\nT0, HOURS = time.time(), {HOURS}\nROOT, OUT = "/tmp/code", "/kaggle/working"\n{WRITE}sys.path.insert(0, ROOT)'
    nb = notebook([])
    nb["cells"] = [nb["cells"][0], *map(make, [f"{first}\n{CHECK}", f"BASE = {BASE!r}\nPAGES = {json.dumps(pages, indent=0)}", code, setup, LOAD, READ])]
    nb["cells"][0]["source"] = (
        "# Patram reads 84 GST invoices that somebody else made\n\nMade by `scripts/make_outside_invoices.py`. Pages: Divya52/indian-gst-invoices on Hugging Face, CC BY 4.0, synthetic; "
        "the notebook fetches them itself, nothing has to be uploaded.\n\n**Before running:** Settings > Accelerator > GPU T4 x2; Internet on; Add-ons > Secrets: `HF_TOKEN`. Keep the notebook private.\n\n"
        f"**Then:** Save Version > Save & Run All (Commit). About 4 hours. When it is done, download `{NAME}.zip` from the Output tab. Prints no scores.")
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), "outside", "exec")
    out = ROOT / "outputs/day9"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{NAME}.ipynb").write_text(json.dumps(nb, indent=1), encoding="utf-8")
    print(f"{NAME}.ipynb", (out / f"{NAME}.ipynb").stat().st_size // 1000, "kB")


if __name__ == "__main__":
    main()
