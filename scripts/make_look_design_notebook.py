"""Write the Kaggle notebook that takes the enlarged second look at pages we have already scored, to choose how the rules use it.

    python scripts/make_look_design_notebook.py       # -> outputs/day7/look_design.ipynb and look_design_jobs.json

The 60 design receipts of CORD, and stress invoices: those on which today's rules accept a misread code, name or description, those said to be printed
wrong, and every third of the others. Crooked pages are left out. Needs the private datasets patram-stress-day5 and patram-fresh-day5. Prints no scores.
"""
from __future__ import annotations

import json
import sys
from itertools import chain, zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.decide import decide  # noqa: E402
from patram_trust.paper import paper_errors  # noqa: E402
from scripts.make_receipt_sets import FILES  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402
from scripts.make_teammate_notebooks import CHECK, CODE, LOAD, WRITE  # noqa: E402

MINUTES = 47            # no new page after this: the weekly quota had 59 minutes left
UNPROVEN = ("invoice_number", "invoice_date", "hsn", "description", "seller_name", "buyer_name")


def invoice_jobs() -> list[dict]:
    from scripts.score_fresh import FRESH, KEYS, jobs
    from scripts.score_stress import DATA, RUN, field_rows, load
    pages = [("", j) for j in load(ROOT / RUN, ROOT / DATA)] + [("fresh_", j) for j in jobs(ROOT / FRESH, "fresh_", ROOT / KEYS)]
    first, rest = [], []
    for prefix, (rec, text, again, lab) in pages:
        if lab["condition"] == "skew":
            continue
        d = decide(rec, text, again)
        rows, right = field_rows(rec, d, lab["ground_truth"])
        slip = d["page"] != "abstain" and any(f["decision"] == "accept" and k.split(".")[-1] in UNPROVEN and k in rows and not right(k, f["value"]) for k, f in d["fields"].items())
        paper = any(e["what"] == "sum" and e["sure"] for e in paper_errors(rec, text, again))
        job = {"id": prefix + rec["id"], "kind": "invoice", "file": ("stress_fresh" if prefix else "stress") + "/images/" + rec["id"], "totals": paper, "slip": slip}
        (first if slip or paper else rest).append(job)
    print(f"{len(first)} invoices with an accepted misread code or name, or said to be printed wrong; {len(rest[::3])} of {len(rest)} others")
    mixed = [j for pair in zip_longest(first, rest[::3]) for j in pair if j]
    return mixed


RUN_CELL = '''# The enlarged look, one line per answer; nothing is scored here.
import io, zipfile, pyarrow.parquet as pq
from PIL import Image, ImageOps
from patram_trust import look

def fetch(url):
    for wait in (5, 20, 60, 120, None):        # a dropped connection must not end the run
        try:
            return urllib.request.urlopen(url, timeout=300).read()
        except OSError as e:
            if wait is None:
                raise
            print("trying again:", e, flush=True)
            time.sleep(wait)
tables = {f: pq.read_table(io.BytesIO(fetch(f)), columns=["image"]).column("image") for f in {j["url"] for j in JOBS if "url" in j}}
def page_of(j):
    raw = io.BytesIO(tables[j["url"]][j["row"]].as_py()["bytes"]) if "url" in j else PLACE[j["file"]]
    return ImageOps.exif_transpose(Image.open(raw)).convert("RGB")
ask = lambda image, prompt, budget: runner.ask(model, processor, image, prompt, max_new_tokens=budget)
left = 0
with open(f"{OUT}/design_raw.jsonl", "w", encoding="utf-8") as out:
    for n, j in enumerate(JOBS):
        if time.time() - T0 > MINUTES * 60:
            left = len(JOBS) - n
            break
        image = page_of(j)
        found = look.take(ask, image, look.RECEIPT if j["kind"] == "receipt" else look.INVOICE)
        if j.get("totals"):
            found += look.take(ask, image, look.TOTALS)
        for r in found:
            out.write(json.dumps({"id": j["id"], "kind": j["kind"], **r}, ensure_ascii=False) + "\\n")
        out.flush()
        print(f"{n + 1}/{len(JOBS)} {j['id']} {(time.time() - T0) / 60:.0f} min", flush=True)
print("Done" if not left else f"stopped in time, {left} pages not asked")'''
FIND = '''
import zipfile
for z in glob.glob("/kaggle/input/**/*.zip", recursive=True):      # Kaggle may or may not have unpacked them
    zipfile.ZipFile(z).extractall("/tmp/pages/" + os.path.basename(z))
PLACE = {}
for base in ("/kaggle/input", "/tmp/pages"):
    for p in glob.glob(base + "/**/images/*.*", recursive=True):
        PLACE["/".join(p.split("/")[-3:]).rsplit(".", 1)[0]] = p
missing = [j["file"] for j in JOBS if "file" in j and j["file"] not in PLACE]
assert not missing, missing[:5]
print(len(JOBS), "pages, all found")'''


def main() -> None:
    receipts = [{"id": r["id"], "kind": "receipt", "url": FILES["cord", "validation"], "row": int(r["id"].split("-")[1])} for r in read_jsonl(ROOT / "outputs/day5/cord_validation/bill_raw.jsonl")]
    jobs = [j for j in chain(*zip_longest(receipts, invoice_jobs())) if j]       # mixed, so that a run that is cut short has both
    make = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    files = [*CODE, "look.py", "bill.py", "hindi.py", "repair.py", "gst.py", "reread.py", "signals.py", "score.py"]
    code = "CODE = " + json.dumps({f: (ROOT / "patram_trust" / f).read_text(encoding="utf-8") for f in files}, indent=1)
    setup = ('import glob, json, os, shutil, sys, time, urllib.request\nT0 = time.time()\nROOT, OUT = "/tmp/code", "/kaggle/working"\n' + WRITE + "sys.path.insert(0, ROOT)")
    data = f"MINUTES = {MINUTES}\nJOBS = json.loads({json.dumps(json.dumps([{k: v for k, v in j.items() if k != 'slip'} for j in jobs]))})" + FIND
    nb = notebook([])
    nb["cells"] = [nb["cells"][0], *map(make, [setup.split("\n")[0] + "\n" + CHECK, code, setup, data, LOAD, RUN_CELL])]
    nb["cells"][0]["source"] = "# The enlarged second look, on pages we have already scored\n\nTo choose how the rules use it. Private. Prints no scores."
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), "design", "exec")
    out = ROOT / "outputs/day7"
    (out / "look_design.ipynb").write_text(json.dumps(nb, indent=1), encoding="utf-8")
    (out / "look_design_jobs.json").write_text(json.dumps(jobs, indent=1), encoding="utf-8")
    print(len(jobs), "pages,", sum(j["kind"] == "receipt" for j in jobs), "receipts,", sum(bool(j.get("totals")) for j in jobs), "with totals;", (out / "look_design.ipynb").stat().st_size // 1000, "kB")


if __name__ == "__main__":
    main()
