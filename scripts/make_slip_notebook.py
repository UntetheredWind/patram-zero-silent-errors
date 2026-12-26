"""Write the Kaggle notebook that lets Patram read the slips three ways (page text, JSON, JSON with digits kept).

    python scripts/make_slip_notebook.py       # -> notebooks/day4_slips_kaggle.ipynb
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.slip import SLIP_COPY_PROMPT, SLIP_PROMPT  # noqa: E402
from scripts.make_day3_notebook import INSTALL  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402

SETUP = '''!nvidia-smi --query-gpu=name,memory.total --format=csv
import glob, json, os, shutil, sys, time, zipfile
T0 = time.time()
ROOT = "/tmp/patram"
os.makedirs(ROOT + "/data/slips", exist_ok=True)
for z in glob.glob("/kaggle/input/**/*.zip", recursive=True):
    if "day3" in z:
        zipfile.ZipFile(z).extractall(ROOT)
    if "patram_slips" in z:
        zipfile.ZipFile(z).extractall(ROOT + "/data/slips")
for src in glob.glob("/kaggle/input/**/patram_trust", recursive=True):
    if "day3" in src:
        shutil.copytree(src, f"{ROOT}/patram_trust", dirs_exist_ok=True)
for m in glob.glob("/kaggle/input/**/manifest.jsonl", recursive=True):   # Kaggle unpacks zips itself
    if "slips" in m:
        shutil.copytree(os.path.dirname(m), ROOT + "/data/slips", dirs_exist_ok=True)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
n = len(glob.glob("data/slips/images/*.jpg"))
print(n, "slips")
assert n == 18 and os.path.exists("patram_trust/batch.py")
OUT = "/kaggle/working"'''
RUN = '''batch.PROMPTS.update({k: (v, 900) for k, v in SLIP_PROMPTS.items()})
left = sum(batch.run(model, processor, "data/slips", OUT, p, deadline=T0 + 2 * 3600) for p in ("slip", "slip_copy", "markdown"))
print("complete" if not left else f"{left} left", f"| {(time.time() - T0) / 60:.0f} min")'''

if __name__ == "__main__":
    nb = notebook([])
    text = ("# Day 4: can plain Patram read handwritten mandi slips? (Kaggle, 2x T4, full precision)\n\n"
            "Made by `scripts/make_slip_notebook.py`. Needs GPU T4 x2, internet, the `HF_TOKEN` secret, the private day 3 "
            "dataset (code) and the private slips dataset (8 slips written by hand, 9 made with Gemini).")
    parts = [text, "SLIP_PROMPTS = " + json.dumps({"slip": SLIP_PROMPT, "slip_copy": SLIP_COPY_PROMPT}, ensure_ascii=True),
             SETUP, INSTALL, RUN]
    for cell, src in zip(nb["cells"], parts):
        cell["source"] = src
    path = ROOT / "notebooks/day4_slips_kaggle.ipynb"
    path.write_text(json.dumps(nb, indent=1), encoding="utf-8")
    print(path.name, path.stat().st_size, "bytes")
