"""Write the Kaggle notebook for the second-look trial: when Patram has misread a value, which way of asking again does not repeat the mistake?

    python scripts/make_look_notebook.py        # -> outputs/day7/look_trial.ipynb and look_trial_jobs.json

Two by two, with the same question: the whole page or enlarged parts of it, numbers written normally or character by character.
Only pages we have already seen and scored, chosen because Patram misread a number or a code on them. A trial for choosing the design, not a test.
"""
from __future__ import annotations

import base64
import json
import re
import sys
from collections import Counter, defaultdict
from itertools import chain, zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from patram_trust.score import score_invoice  # noqa: E402
from scripts.make_bills_notebook import URL as BILLS  # noqa: E402
from scripts.make_receipt_sets import FILES  # noqa: E402
from scripts.make_teammate_notebooks import CHECK, CODE, LOAD, WRITE  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402

MINUTES = 80            # no new page is started after this; the weekly quota has 101 minutes left
SPELL = " Put a space between all characters of every number and code, like this: 1 2 5 . 9 4"
COPY = " Copy every number and code exactly as printed, even if it looks wrong. If one is not printed, write -. Write nothing else."
RECEIPT = ("For every article on this receipt write one line: its name, quantity, unit price and amount, separated by |. "
           "Then one line each for subtotal, tax, total, cash and change, like: total | number.")
INVOICE = ("Write the invoice number and the invoice date, one line each, like: invoice number | value. "
           "Then for every item line write one line: its description, HSN/SAC code, quantity, rate and taxable value, separated by |.")
WANTED = re.compile(r"(?i)^(qty|quantity|rate|net rate|amount|taxable|taxable amt|net amt|net amount|value|gr amount)$")
READ = {"quantity", "unit_price", "amount", "total", "subtotal"}      # cash taken for card or tax is a mix-up of labels, not a misreading
CODES = {"hsn", "invoice_number", "invoice_date", "quantity", "unit_price", "taxable_value"}


def bill_jobs() -> list[dict]:
    """Real pharmacy bills on which Patram misread a labelled value, found by eye. Asked for by the names of their own columns."""
    ids = ["blind-051", "blind-079", "hold-52", "blind-015", "blind-052", "blind-059", "blind-075", "blind-078", "hold-22", "hold-44", "hold-48", "blind-042",
           "blind-050", "blind-080", "blind-095", "hold-23", "hold-53", "hold-21"]
    tables = {r["id"]: parse_json_answer(r["text"]) for r in read_jsonl(ROOT / "outputs/day5/bills_test/table_raw.jsonl")}
    out = []
    for i in ids:
        columns = [c for c in dict.fromkeys(tables[i]["columns"]) if WANTED.match(re.sub(r"[^A-Za-z ]", "", c).strip())]
        names = ", ".join(f'"{c}"' for c in columns)
        out.append({"id": i, "kind": "bill", "url": f"{BILLS}images/{i}.jpg", "columns": columns,
                    "ask": f"For every line in the item table of this bill write one line: the product name, then what is printed in the columns {names}, in this order, separated by |."})
    return out


def receipt_jobs() -> list[dict]:
    from scripts.score_receipts import load, rows_of
    out = []
    for split in ("test", "validation"):
        records, _, keys = load("cord", split)
        for r in records:
            wrong = [k for k, (t, v) in rows_of(r["pred"], keys[r["id"]])[0].items() if v == "wrong" and t is not None and k.split(".")[-1] in READ]
            if wrong:
                out.append({"id": r["id"], "kind": "receipt", "file": FILES["cord", split], "row": int(r["id"].split("-")[1]), "ask": RECEIPT, "wrong": wrong})
    return sorted(out, key=lambda j: -len(j["wrong"]))


def invoice_jobs(n: int = 6) -> list[dict]:
    """Our own damaged invoices with a misread number or code; the pages travel inside the notebook."""
    found = defaultdict(list)
    for run, data, prefix in (("day5/stress", "stress", ""), ("day5/stress_fresh", "stress_fresh", "fresh_")):
        for r in read_jsonl(ROOT / f"outputs/{run}/extract_raw.jsonl"):
            page = r["id"].removeprefix(prefix)
            if r["id"].startswith("seen_") or not page.startswith(("blur-strong", "blur-medium", "photocopy-strong")):
                continue
            gold = json.loads((ROOT / f"data/{data}/labels/{page}.json").read_text(encoding="utf-8"))["ground_truth"]
            for x in score_invoice(r["pred"], gold):
                if x["verdict"] == "wrong" and x["gold"] is not None and x["field"].split(".")[-1] in CODES:
                    found[r["id"], data, page].append(x["field"])
    out = []
    for (i, data, page), wrong in sorted(found.items(), key=lambda x: -len(x[1]))[:n]:
        image = next((ROOT / f"data/{data}/images").glob(page + ".*"))
        out.append({"id": i, "kind": "invoice", "image": base64.b64encode(image.read_bytes()).decode(), "ask": INVOICE, "wrong": wrong})
    return out


RUN = '''# Four ways of asking again. One line per answer; nothing is scored here.
import base64, io, numpy as np, pyarrow.parquet as pq
from PIL import Image, ImageOps
from concurrent.futures import ThreadPoolExecutor

def fetch(url):
    for wait in (5, 20, 60, 120, None):        # a dropped connection must not end the run
        try:
            return urllib.request.urlopen(url, timeout=300).read()
        except OSError as e:
            if wait is None:
                raise
            print("trying again:", e, flush=True)
            time.sleep(wait)
tables = {f: pq.read_table(io.BytesIO(fetch(f)), columns=["image"]).column("image") for f in {j["file"] for j in JOBS if "file" in j}}
def page_of(j):
    raw = base64.b64decode(j["image"]) if "image" in j else fetch(j["url"]) if "url" in j else tables[j["file"]][j["row"]].as_py()["bytes"]
    return ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")

def printed_part(image):
    """The page without its empty margins: from the first to the last row and column with some detail in it."""
    g = np.asarray(image.convert("L")).astype(int)
    edge = np.abs(np.diff(g, axis=1)) > 40
    h, w = g.shape
    rows, cols = np.where(edge.mean(1) > 0.004)[0], np.where(edge.mean(0) > 0.004)[0]
    if len(rows) < 20 or len(cols) < 20:
        return image
    p = int(0.015 * max(h, w))
    return image.crop((max(cols[0] - p, 0), max(rows[0] - p, 0), min(cols[-1] + p, w), min(rows[-1] + p, h)))

def views(image, enlarged):
    if not enlarged:
        return [("page", image)]
    part = printed_part(image)
    w, h = part.size
    zoom = min(max(2400 / w, 1.0), 3.0)
    return [(name, part.crop((0, int(a * h), w, int(b * h))).resize((int(w * zoom), int((int(b * h) - int(a * h)) * zoom)), Image.LANCZOS))
            for name, a, b in (("top", 0, 0.6), ("bottom", 0.4, 1))]

left = 0
with open(f"{OUT}/look_raw.jsonl", "w", encoding="utf-8") as out:
    for n, j in enumerate(JOBS):
        if time.time() - T0 > MINUTES * 60:
            left = len(JOBS) - n
            break
        image = page_of(j)
        for enlarged in (False, True):
            for view, shown in views(image, enlarged):
                for spelled in (False, True):
                    r = runner.ask(model, processor, shown, j["ask"] + COPY + (SPELL if spelled else ""), max_new_tokens=1400 if spelled else 700)
                    out.write(json.dumps({"id": j["id"], "kind": j["kind"], "view": view, "spelled": spelled, "size": shown.size, **r}, ensure_ascii=False) + "\\n")
                    out.flush()
        print(f"{n + 1}/{len(JOBS)} {j['id']} {(time.time() - T0) / 60:.0f} min", flush=True)
print("Done" if not left else f"stopped in time, {left} pages not asked")'''


def main() -> None:
    kinds = [bill_jobs(), receipt_jobs(), invoice_jobs()]
    jobs = [j for j in chain(*zip_longest(*kinds)) if j]          # mixed, so that a run that is cut short still has all kinds
    make = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    nb = notebook([])
    code = "CODE = " + json.dumps({f: (ROOT / "patram_trust" / f).read_text(encoding="utf-8") for f in CODE}, indent=1)
    setup = ('import glob, json, os, shutil, sys, time, urllib.request\nT0 = time.time()\nROOT, OUT = "/kaggle/working/code", "/kaggle/working"\n'
             + WRITE + "sys.path.insert(0, ROOT)")
    if "--rest" in sys.argv:                   # only the pages the first run did not finish
        done = Counter(r["id"] for r in read_jsonl(ROOT / "outputs/day7/look_first.jsonl"))
        jobs = [j for j in jobs if done[j["id"]] < 6]
    asked = [{k: v for k, v in j.items() if k not in ("wrong", "columns")} for j in jobs]
    data = f"MINUTES, COPY, SPELL = {MINUTES}, {COPY!r}, {SPELL!r}\nJOBS = {json.dumps(asked, ensure_ascii=False)}".replace(": null", ": None")
    nb["cells"] = [nb["cells"][0], *map(make, [setup.split("\n")[0] + "\n" + CHECK, code, setup, data, LOAD, RUN])]
    nb["cells"][0]["source"] = "# Which second look does not repeat the mistake?\n\nA trial on pages we have already scored. Private: some are real bills. Prints no scores."
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), "look", "exec")
    out = ROOT / "outputs/day7"
    out.mkdir(parents=True, exist_ok=True)
    rest = "_rest" if "--rest" in sys.argv else ""
    (out / f"look_trial{rest}.ipynb").write_text(json.dumps(nb, indent=1), encoding="utf-8")
    (out / f"look_trial_jobs{rest}.json").write_text(json.dumps([{k: v for k, v in j.items() if k != "image"} for j in jobs], ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: sum(j["kind"] == k for j in jobs) for k in ("bill", "receipt", "invoice")}, f"{(out / f'look_trial{rest}.ipynb').stat().st_size / 1e6:.2f} MB")
    for j in jobs:
        print(j["id"], j.get("columns") or j.get("wrong"))


if __name__ == "__main__":
    main()
