"""Pack the fresh stress pages and write their Kaggle notebook (about 2 h 20 min).

    python scripts/make_fresh_stress_notebook.py   # -> outputs/day5/upload/fresh_pages_{0,1}.zip, fresh_stress.ipynb

60 fresh pages (seed 37), each straightened first where it is crooked, plus the 20 pages of the first stress set that were turned
by 5 and 10 degrees, straightened, to compare with how they were read before. Prints no scores: the rules are frozen before the
answers are looked at (outputs/day5/frozen_fresh.json), and the fresh pages are scored once.
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.make_day3_notebook import INSTALL  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402

LIMIT = 9_000_000          # Kaggle's upload page takes about 10 MB at a time
SETUP = '''!nvidia-smi --query-gpu=name,memory.total --format=csv
import glob, json, os, shutil, sys, time, zipfile
T0 = time.time()
ROOT = "/tmp/patram"
os.makedirs(ROOT + "/data/job/images", exist_ok=True)
for z in glob.glob("/kaggle/input/**/*.zip", recursive=True):
    if "fresh_pages" in z:
        zipfile.ZipFile(z).extractall(ROOT)
for d in ("patram_trust", "data/stress", "data/stress_fresh"):           # Kaggle unpacks zips itself
    for src in glob.glob(f"/kaggle/input/**/{d}", recursive=True):
        if "stress-day5" in src or "fresh-day5" in src:
            shutil.copytree(src, f"{ROOT}/{d}", dirs_exist_ok=True)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
open("patram_trust/straighten.py", "w").write(STRAIGHTEN)
from PIL import Image
from patram_trust.straighten import straighten
rows, angles = [], {}
for folder, keep in (("data/stress_fresh", ("",)), ("data/stress", ("skew-medium", "skew-strong"))):
    for l in open(folder + "/manifest.jsonl", encoding="utf-8"):
        m = json.loads(l)
        if not m["id"].startswith(keep):
            continue
        name = ("fresh:" if "fresh" in folder else "seen:") + m["id"]
        page, angles[name] = straighten(Image.open(f"{folder}/{m['image']}").convert("RGB"))
        file = name.replace(":", "_") + ".png"
        page.save("data/job/images/" + file)
        rows.append({"id": file[:-4], "image": "images/" + file, "template": m["template"]})
assert len(rows) == 80, len(rows)
with open("data/job/manifest.jsonl", "w", encoding="utf-8") as fh:
    fh.writelines(json.dumps(m) + "\\n" for m in rows)
OUT = "/kaggle/working"
json.dump(angles, open(OUT + "/angles.json", "w"), indent=1)
print(len(rows), "pages, turned:", {k: v for k, v in angles.items() if v})'''
RUN = '''DEADLINE = T0 + 6 * 3600
left = batch.run(model, processor, "data/job", OUT, "extract", deadline=DEADLINE)
left += batch.run(model, processor, "data/job", OUT, "markdown", deadline=DEADLINE)
left += reread.run(model, processor, "data/job", OUT, [m["id"] for m in rows], DEADLINE)
print("complete" if not left else f"{left} left", f"| {(time.time() - T0) / 60:.0f} min")'''


def main() -> None:
    out, data = ROOT / "outputs/day5/upload", ROOT / "data/stress_fresh"
    pages = [json.loads(line) for line in open(data / "manifest.jsonl", encoding="utf-8")]
    parts, size = [[data / "manifest.jsonl"]], 0
    for m in pages:
        f = data / m["image"]
        if size + f.stat().st_size > LIMIT:
            parts, size = [*parts, []], 0
        parts[-1].append(f)
        size += f.stat().st_size
    for n, files in enumerate(parts):
        with zipfile.ZipFile(out / f"fresh_pages_{n}.zip", "w", zipfile.ZIP_STORED) as z:
            for f in files:
                z.write(f, f.relative_to(ROOT).as_posix())
        print(f"fresh_pages_{n}.zip", len(files), "files", round((out / f"fresh_pages_{n}.zip").stat().st_size / 1e6, 1), "MB")
    nb = notebook([])
    text = ("# Day 5: fresh stress pages, straightened first (Kaggle, 2x T4, full precision, rules frozen before scoring)\n\nMade by "
            "`scripts/make_fresh_stress_notebook.py`. Needs GPU T4 x2, internet, the `HF_TOKEN` secret and the private datasets "
            "patram-stress-day5 (code) and patram-fresh-day5 (pages).")
    source = (ROOT / "patram_trust/straighten.py").read_text(encoding="utf-8")
    for cell, src in zip(nb["cells"], [text, f"STRAIGHTEN = {json.dumps(source)}", SETUP, INSTALL, RUN]):
        cell["source"] = src
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), "cell", "exec")
    for path in (out / "fresh_stress.ipynb", ROOT / "notebooks/day5_fresh_stress_kaggle.ipynb"):
        path.write_text(json.dumps(nb, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
