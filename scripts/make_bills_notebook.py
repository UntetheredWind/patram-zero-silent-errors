"""Write the Kaggle notebooks that let Patram read real pharmacy trade bills (public, CC BY 4.0).

    python scripts/make_bills_notebook.py      # -> outputs/day5/upload/bills_{dev,test}.ipynb, notebooks/day5_bills_kaggle.ipynb

dev    33 bills, to design on
test   the 68 blind and 33 hold-out bills, scored once with the rules frozen
Three readings per bill: the item table as printed (JSON), the whole page as text, and the values above and below the table.
Images come from Hugging Face at a fixed revision. The bills show real businesses, so they are used for testing only and
neither the images nor the answers are published here.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.ledger import PROMPTS  # noqa: E402
from scripts.make_day3_notebook import INSTALL  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402

URL = "https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices/resolve/f839f1440dbc4ac688d93730a81c1d4d27494c78/"
SETUP = '''!nvidia-smi --query-gpu=name,memory.total --format=csv
import glob, json, os, shutil, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
T0 = time.time()
ROOT = "/tmp/patram"
os.makedirs(ROOT + "/data/job/images", exist_ok=True)
for src in glob.glob("/kaggle/input/**/patram_trust", recursive=True):
    if "stress-day5" in src:
        shutil.copytree(src, f"{ROOT}/patram_trust", dirs_exist_ok=True)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
with ThreadPoolExecutor(6) as pool:
    list(pool.map(lambda p: urllib.request.urlretrieve(URL + p, "data/job/" + p), PAGES))
with open("data/job/manifest.jsonl", "w") as fh:
    fh.writelines(json.dumps({"id": os.path.basename(p)[:-4], "image": p, "template": "real"}) + "\\n" for p in PAGES)
print(len(PAGES), "bills")
OUT = "/kaggle/working"'''
RUN = '''batch.PROMPTS.update({k: tuple(v) for k, v in PROMPTS.items()})
DEADLINE = T0 + 6 * 3600
left = sum(batch.run(model, processor, "data/job", OUT, p, deadline=DEADLINE) for p in [*PROMPTS, "markdown"])
print("complete" if not left else f"{left} left", f"| {(time.time() - T0) / 60:.0f} min")'''


def build(splits: list[str]) -> dict:
    pages = [json.loads(line)["image"] for s in splits for line in open(ROOT / f"data/pharmacy/{s}.jsonl", encoding="utf-8")]
    nb = notebook([])
    text = (f"# Day 5: real pharmacy trade bills, {' + '.join(splits)} (Kaggle, 2x T4, full precision)\n\nMade by `scripts/make_bills_notebook.py`. "
            "Needs GPU T4 x2, internet, the `HF_TOKEN` secret and the private dataset patram-stress-day5 (code). Bills: rajdeepsingh67/"
            "indian-pharmacy-invoices, from the Medical Bills Dataset by dhruvasingh, CC BY 4.0. Prints no scores.")
    head = f"URL = {json.dumps(URL)}\nPAGES = {json.dumps(pages)}\nPROMPTS = {json.dumps(PROMPTS, indent=1)}"
    for cell, src in zip(nb["cells"], [text, head, SETUP, INSTALL, RUN]):
        cell["source"] = src
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), "cell", "exec")
    return nb


if __name__ == "__main__":
    for path, splits in ((ROOT / "outputs/day5/upload/bills_dev.ipynb", ["dev"]), (ROOT / "outputs/day5/upload/bills_test.ipynb", ["blind", "holdout"]),
                         (ROOT / "notebooks/day5_bills_kaggle.ipynb", ["dev", "blind", "holdout"])):
        path.write_text(json.dumps(build(splits), indent=1), encoding="utf-8")
        print(path.name)
