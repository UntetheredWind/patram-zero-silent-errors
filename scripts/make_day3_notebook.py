"""Write the two Kaggle notebooks for day 3 (run side by side): held-out set, plus the GSTIN re-read.

    python scripts/make_day3_notebook.py            # -> notebooks/day3_patram_kaggle.ipynb + the two jobs

The re-read also covers 100 day 2 pages, for designing the repair rule: the 52 where Patram's own GSTIN fails the
check character, and the first 48 others. The choice uses the model's answers only, not the labels.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.gst import is_valid_gstin  # noqa: E402

SETUP = '''!nvidia-smi --query-gpu=name,memory.total --format=csv
import glob, json, os, shutil, sys, time, zipfile
T0 = time.time()
ROOT = "/tmp/patram"
os.makedirs(ROOT, exist_ok=True)
for z in glob.glob("/kaggle/input/**/patram_bundle_*.zip", recursive=True):
    zipfile.ZipFile(z).extractall(ROOT if "day3" in z else "/tmp/old")
# The day 2 dataset carries old code: take only its invoices, and the code from the day 3 dataset.
for src in glob.glob("/kaggle/input/**/data/synth_*", recursive=True) + glob.glob("/tmp/old/data/synth_*"):
    shutil.copytree(src, f"{ROOT}/data/{os.path.basename(src)}", dirs_exist_ok=True)
for d in ("patram_trust", "scripts"):
    for src in glob.glob(f"/kaggle/input/**/{d}", recursive=True):
        if "day3" in src:
            shutil.copytree(src, f"{ROOT}/{d}", dirs_exist_ok=True)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
assert os.path.exists("patram_trust/reread.py"), "day 3 code is missing"
for d, n in (("synth_holdout", 100), ("synth_clean", 200)):
    have = len(glob.glob(f"data/{d}/images/*.png"))
    print(d, have)
    assert have == n
OUT = "/kaggle/working"'''
INSTALL = '''!pip install -q transformers==4.57.6 accelerate einops huggingface_hub
from kaggle_secrets import UserSecretsClient
from huggingface_hub import snapshot_download
MODEL_DIR = snapshot_download("bharatgenai/Patram1.5-7B", local_dir="/tmp/Patram1.5-7B",
                              token=UserSecretsClient().get_secret("HF_TOKEN"))
from patram_trust import batch, reread, runner
model, processor = runner.load(MODEL_DIR, quant="none")
print(f"ready after {time.time() - T0:.0f} s")'''
RUN = '''DEADLINE = T0 + 8.5 * 3600
left = 0
for kind, dataset, pages in JOBS:
    print("==", kind, dataset, len(pages), flush=True)
    if kind == "reread":
        left += reread.run(model, processor, f"data/{dataset}", f"{OUT}/{dataset}", pages, DEADLINE)
        continue
    os.makedirs("data/job", exist_ok=True)  # a manifest with only this job's pages, pointing at the same images
    rows = [json.loads(l) for l in open(f"data/{dataset}/manifest.jsonl", encoding="utf-8")]
    with open("data/job/manifest.jsonl", "w", encoding="utf-8") as fh:
        for m in rows:
            if m["id"] in set(pages):
                fh.write(json.dumps({**m, "image": f"../{dataset}/" + m["image"]}) + "\\n")
    left += batch.run(model, processor, "data/job", f"{OUT}/{dataset}", kind, deadline=DEADLINE)
print("complete" if not left else f"{left} left", f"| {(time.time() - T0) / 3600:.2f} h")'''


def notebook(jobs) -> dict:
    code = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    text = ("# Day 3: held-out invoices and a spelled-out re-read of the GSTINs (Kaggle, 2x T4, full precision)\n\n"
            "Made by `scripts/make_day3_notebook.py`. Needs GPU T4 x2, internet, the `HF_TOKEN` secret, and the private "
            "day 2 and day 3 datasets. Prints no scores: the rules are frozen before the held-out answers are scored.")
    return {"cells": [{"cell_type": "markdown", "metadata": {}, "source": text},
                      code("JOBS = " + json.dumps(jobs)), code(SETUP), code(INSTALL), code(RUN)],
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                         "language_info": {"name": "python"},
                         "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True, "isGpuEnabled": True,
                                    "language": "python", "sourceType": "notebook"}},
            "nbformat": 4, "nbformat_minor": 4}


if __name__ == "__main__":
    day2 = read_jsonl(ROOT / "outputs/day2/extract_raw.jsonl")
    bad = [r["id"] for r in day2 if any(not is_valid_gstin(str(r["pred"][k])) for k in ("seller_gstin", "buyer_gstin"))]
    design = sorted(bad + [r["id"] for r in day2 if r["id"] not in bad][:100 - len(bad)])
    hold = [f"inv_{i:04d}" for i in range(100)]
    # about 29 s per page for extract, 52 s for Markdown, 35 s for the four re-reads
    a = [("reread", "synth_clean", design), ("reread", "synth_holdout", hold), ("markdown", "synth_holdout", hold[:12])]
    b = [("extract", "synth_holdout", hold), ("markdown", "synth_holdout", hold[12:])]
    out = ROOT / "outputs/day3/upload"
    out.mkdir(parents=True, exist_ok=True)
    for name, jobs in (("a", a), ("b", b)):
        (out / f"kaggle_job_{name}.ipynb").write_text(json.dumps(notebook(jobs), indent=1), encoding="utf-8")
    (ROOT / "notebooks/day3_patram_kaggle.ipynb").write_text(json.dumps(notebook(a + b), indent=1), encoding="utf-8")
    print(len(bad), "day 2 pages with a failing GSTIN;", len(design), "design pages")
