"""Write the Kaggle notebook for the Hindi and handwriting reading test (two jobs, run side by side).

    python scripts/make_reading_notebook.py       # -> notebooks/day4_reading_kaggle.ipynb + the two jobs

Images come straight from the public datasets at a fixed revision; the runner code is the one uploaded on day 3.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.make_day3_notebook import INSTALL  # noqa: E402

HF = "https://huggingface.co/datasets/hyperbots-inc/"
HINDI = HF + "synthetic-hindi-business-documents/resolve/2b6ebeeda4f3ebbb45041b11923c404d3719bbb5/data/"
HAND = HF + "synthetic-handwritten-forms/resolve/955e90824bee1df4d189b0a6baa5e43ff6757b2d/data/test/"
SETUP = '''!nvidia-smi --query-gpu=name,memory.total --format=csv
import glob, json, os, shutil, sys, time, urllib.request, zipfile
T0 = time.time()
ROOT = "/tmp/patram"
os.makedirs(ROOT + "/data/job/images", exist_ok=True)
for z in glob.glob("/kaggle/input/**/patram_bundle_*.zip", recursive=True):
    if "day3" in z:
        zipfile.ZipFile(z).extractall(ROOT)
for src in glob.glob("/kaggle/input/**/patram_trust", recursive=True):
    if "day3" in src:
        shutil.copytree(src, f"{ROOT}/patram_trust", dirs_exist_ok=True)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
for m in PAGES:
    urllib.request.urlretrieve(m.pop("url"), f"data/job/images/{m['id']}.jpg")
    m["image"] = f"images/{m['id']}.jpg"
def manifest(name, pages):
    with open(f"data/{name}/manifest.jsonl", "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(m) + "\\n" for m in pages)
os.makedirs("data/gst", exist_ok=True)
manifest("job", PAGES)
manifest("gst", [{**m, "image": "../job/" + m["image"]} for m in PAGES if m["doc_type"] == "tax_invoice"])
print(len(PAGES), "pages")
OUT = "/kaggle/working"'''
RUN = '''batch.PROMPTS["markdown"] = (batch.PROMPTS["markdown"][0], 4000)   # Hindi needs more tokens per word
batch.PROMPTS["extract"] = (batch.PROMPTS["extract"][0], 2500)
DEADLINE = T0 + 2 * 3600
left = batch.run(model, processor, "data/job", OUT, "markdown", deadline=DEADLINE)
left += batch.run(model, processor, "data/gst", OUT, "extract", deadline=DEADLINE)
print("complete" if not left else f"{left} left", f"| {(time.time() - T0) / 60:.0f} min")'''


def notebook(pages) -> dict:
    code = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    text = ("# Day 4: can plain Patram read Hindi, copies and handwriting? (Kaggle, 2x T4, full precision)\n\n"
            "Made by `scripts/make_reading_notebook.py`. Needs GPU T4 x2, internet, the `HF_TOKEN` secret and the "
            "private day 3 dataset (code). Images: two public Hyperbots datasets, CC BY 4.0.")
    return {"cells": [{"cell_type": "markdown", "metadata": {}, "source": text},
                      code("PAGES = " + json.dumps(pages, indent=0)), code(SETUP), code(INSTALL), code(RUN)],
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                         "language_info": {"name": "python"},
                         "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True, "isGpuEnabled": True,
                                    "language": "python", "sourceType": "notebook"}},
            "nbformat": 4, "nbformat_minor": 4}


if __name__ == "__main__":
    pages = []
    for line in open(ROOT / "data/reading_test/manifest.jsonl", encoding="utf-8"):
        m = json.loads(line)
        base = HAND if m["id"].startswith("hw") else HINDI + ("clean_source/" if m["id"].endswith("-clean") else "test/")
        pages.append({"id": m["id"], "template": m["template"], "doc_type": m["doc_type"], "url": f"{base}{m['id']}.jpg"})
    out = ROOT / "outputs/day4/upload"
    out.mkdir(parents=True, exist_ok=True)
    gst = [p for p in pages if p["doc_type"] == "tax_invoice"]   # two prompts each, so share them out evenly
    rest = [p for p in pages if p["doc_type"] != "tax_invoice"]
    for name, part in (("a", gst[::2] + rest[::2]), ("b", gst[1::2] + rest[1::2])):
        (out / f"kaggle_job_{name}.ipynb").write_text(json.dumps(notebook(part), indent=1), encoding="utf-8")
        print(name, len(part), "pages")
    (ROOT / "notebooks/day4_reading_kaggle.ipynb").write_text(json.dumps(notebook(pages), indent=1), encoding="utf-8")
