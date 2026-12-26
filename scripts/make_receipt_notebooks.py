"""Write the Kaggle notebooks that let Patram read the receipts of two public benchmarks, CORD v2 and SROIE.

    python scripts/make_receipt_notebooks.py   # -> outputs/day5/upload/receipts_{design,test_a,test_b}.ipynb, notebooks/day5_receipts_kaggle.ipynb

design   60 receipts of CORD validation and 60 of SROIE train, to design the checks for unfamiliar bills on
test     all 100 CORD test and 361 SROIE test receipts, in two jobs side by side; scored once, with the checks frozen
The images are loaded from Hugging Face at a fixed revision; the code comes from the private dataset patram-stress-day5.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.bill import BILL_PROMPT  # noqa: E402
from scripts.make_receipt_sets import DESIGN, FILES  # noqa: E402
from scripts.make_day3_notebook import INSTALL  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402

SETUP = '''!nvidia-smi --query-gpu=name,memory.total --format=csv
import glob, io, json, os, shutil, sys, time, urllib.request
import pyarrow.parquet as pq
from PIL import Image
T0 = time.time()
ROOT = "/tmp/patram"
os.makedirs(ROOT + "/data", exist_ok=True)
for src in glob.glob("/kaggle/input/**/patram_trust", recursive=True):
    if "stress-day5" in src:
        shutil.copytree(src, f"{ROOT}/patram_trust", dirs_exist_ok=True)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
OUT = "/kaggle/working"
for name, split, url, start, stop, look in JOBS:
    folder = f"data/{name}_{split}"
    os.makedirs(folder + "/images", exist_ok=True)
    urllib.request.urlretrieve(url, "/tmp/part.parquet")
    images = pq.read_table("/tmp/part.parquet", columns=["image"]).column("image")
    with open(folder + "/manifest.jsonl", "w") as fh:
        for i in range(start, min(stop, len(images))):
            pid = f"{split}-{i:03d}"
            page = Image.open(io.BytesIO(images[i].as_py()["bytes"])).convert("RGB")
            page.save(f"{folder}/images/{pid}.png")
            fh.write(json.dumps({"id": pid, "image": f"images/{pid}.png", "template": name}) + "\\n")
            if i < look:                     # small copies, to look at while designing the checks
                os.makedirs(f"{OUT}/look", exist_ok=True)
                page.thumbnail((700, 1100))
                page.save(f"{OUT}/look/{name}-{pid}.jpg", quality=80)
    print(name, split, sum(1 for _ in open(folder + "/manifest.jsonl")), "receipts")
    del images'''
RUN = '''batch.PROMPTS["bill"] = (BILL_PROMPT, 1800)
batch.PROMPTS["markdown"] = (batch.PROMPTS["markdown"][0], 1800)
DEADLINE = T0 + 7 * 3600
left = sum(batch.run(model, processor, f"data/{n}_{s}", f"{OUT}/{n}_{s}", p, deadline=DEADLINE)
           for n, s, *_ in JOBS for p in ("bill", "markdown"))
print("complete" if not left else f"{left} left", f"| {(time.time() - T0) / 60:.0f} min")'''


def build(jobs: list, what: str) -> dict:
    nb = notebook([])
    text = (f"# Day 5: public receipts, {what} (Kaggle, 2x T4, full precision)\n\nMade by `scripts/make_receipt_notebooks.py`. Needs GPU T4 x2, "
            "internet, the `HF_TOKEN` secret and the private dataset patram-stress-day5 (code). CORD v2 and SROIE are listed as CC BY 4.0. "
            "Prints no scores.")
    for cell, src in zip(nb["cells"], [text, f"JOBS = {json.dumps(jobs)}\nBILL_PROMPT = {json.dumps(BILL_PROMPT)}", SETUP, INSTALL, RUN]):
        cell["source"] = src
    return nb


def job(name: str, split: str, start: int = 0, stop: int = 10_000, look: int = 0) -> list:
    return [name, split, FILES[name, split], start, stop, look]


if __name__ == "__main__":
    design = [job("cord", "validation", 0, DESIGN, 24), job("sroie", "train", 0, DESIGN, 24)]
    a, b = [job("cord", "test"), job("sroie", "test", 0, 130)], [job("sroie", "test", 130)]
    out = ROOT / "outputs/day5/upload"
    for path, jobs, what in ((out / "receipts_design.ipynb", design, "120 to design the checks on"), (out / "receipts_test_a.ipynb", a, "test, job a"),
                             (out / "receipts_test_b.ipynb", b, "test, job b"),
                             (ROOT / "notebooks/day5_receipts_kaggle.ipynb", [*design, job("cord", "test"), job("sroie", "test")], "all 581 receipts")):
        path.write_text(json.dumps(build(jobs, what), indent=1), encoding="utf-8")
        for c in json.loads(path.read_text(encoding="utf-8"))["cells"][1:]:
            compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), path.name, "exec")
        print(path.name)
