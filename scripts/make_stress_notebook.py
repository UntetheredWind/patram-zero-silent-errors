"""Write the Kaggle notebook for the day 5 stress set, and its two jobs (run side by side, about 2 h 15 min each).

    python scripts/make_stress_notebook.py     # -> notebooks/day5_stress_kaggle.ipynb, outputs/day5/upload/stress_{a,b}.ipynb

Job a reads the pages of invoices 0, 2, 4, ... and job b the others. Prints no scores: the rules are frozen beforehand
(outputs/day5/frozen.json) and the answers are scored once, at home.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.make_day3_notebook import INSTALL  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402

SETUP = '''!nvidia-smi --query-gpu=name,memory.total --format=csv
import glob, json, os, shutil, sys, time, zipfile
T0 = time.time()
ROOT = "/tmp/patram"
os.makedirs(ROOT, exist_ok=True)
for z in glob.glob("/kaggle/input/**/patram_bundle_*.zip", recursive=True):
    if "stress" in z:
        zipfile.ZipFile(z).extractall(ROOT)
for d in ("patram_trust", "data/stress"):                                # Kaggle unpacks zips itself
    for src in glob.glob(f"/kaggle/input/**/{d}", recursive=True):
        if "stress-day5" in src:
            shutil.copytree(src, f"{ROOT}/{d}", dirs_exist_ok=True)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
rows = [json.loads(l) for l in open("data/stress/manifest.jsonl", encoding="utf-8")]
assert len(rows) == 142 and all(os.path.exists("data/stress/" + m["image"]) for m in rows)
assert '.glob(f"{i}.*")' in open("patram_trust/reread.py").read(), "old code"
rows = [m for m in rows if m["base"] % 2 in PART]
os.makedirs("data/job", exist_ok=True)
with open("data/job/manifest.jsonl", "w", encoding="utf-8") as fh:
    fh.writelines(json.dumps({**m, "image": "../stress/" + m["image"]}) + "\\n" for m in rows)
print(len(rows), "pages")
OUT = "/kaggle/working"'''
RUN = '''DEADLINE = T0 + 5 * 3600
left = batch.run(model, processor, "data/job", OUT, "extract", deadline=DEADLINE)
left += batch.run(model, processor, "data/job", OUT, "markdown", deadline=DEADLINE)
left += reread.run(model, processor, "data/stress", OUT, [m["id"] for m in rows], DEADLINE)
print("complete" if not left else f"{left} left", f"| {(time.time() - T0) / 60:.0f} min")'''


def build(part: list[int], what: str) -> dict:
    nb = notebook([])
    text = (f"# Day 5 stress set: {what} (Kaggle, 2x T4, full precision, rules frozen)\n\nMade by `scripts/make_stress_notebook.py`. "
            "Needs GPU T4 x2, internet, the `HF_TOKEN` secret and the private dataset patram-stress-day5 (code and pages).")
    for cell, src in zip(nb["cells"], [text, f"PART = {part}", SETUP, INSTALL, RUN]):
        cell["source"] = src
    return nb


if __name__ == "__main__":
    out = ROOT / "outputs/day5/upload"
    out.mkdir(parents=True, exist_ok=True)
    for path, part, what in ((out / "stress_a.ipynb", [0], "job a"), (out / "stress_b.ipynb", [1], "job b"),
                             (ROOT / "notebooks/day5_stress_kaggle.ipynb", [0, 1], "all 142 pages")):
        path.write_text(json.dumps(build(part, what), indent=1), encoding="utf-8")
        print(path.name)
