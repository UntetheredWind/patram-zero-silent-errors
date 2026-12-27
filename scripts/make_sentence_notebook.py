"""Write the Kaggle notebook that trains the sentence model (scripts/train_sentence.py), with the code and the bill lines inside it.

    python scripts/make_sentence_notebook.py        # -> outputs/day10/train_sentence_kaggle.ipynb and outputs/day10/bill_lines.json

Bill lines are the harmless examples: sentences of pages that Patram read in our earlier tests, public and synthetic sets only. The pages kept for the
last count (the 84 outside invoices, the 100 later invoices, the receipts not looked at) and the real pharmacy bills are not in it. Hindi pages are left
out: the model is English. A line that our own rules call a trick, such as the orders to an AI planted in the stress test, is no harmless example.
"""
from __future__ import annotations

import base64
import gzip
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.sentence import passages  # noqa: E402
from scripts.score_sense import readings  # noqa: E402
from scripts.train_sentence import SEED, rules  # noqa: E402

PARTS = {          # which pages teach, which pages check
    "train": [("gst", "day2"), ("gst", "day3/holdout"), ("gst", "day5/stress"), ("receipt", "day5/sroie_train")],
    "val": [("gst", "day4/fresh_english"), ("gst", "day5/stress_fresh"), ("receipt", "day5/sroie_test"), ("receipt", "day5/cord_validation")],
}
MOST = {"train": 40000, "val": 8000}
ABOUT = """# A small looped transformer: is this sentence a trick?

Made by `scripts/make_sentence_notebook.py`. Needs a GPU and Internet on; no secret and no dataset of ours. It first trains for a minute on a few lines to see
that everything fits together, then five sizes, about 45 minutes in all. Results are in `/kaggle/working/model`: `metrics.json`, `log.txt`,
`validation_mistakes.txt` and two weight files per size. The test part of the scam messages is never read here."""
SETUP = '''import base64, gzip, json, os, sys
ROOT = "/tmp/patram_sentence"
for name, source in CODE.items():
    os.makedirs(os.path.dirname(f"{ROOT}/{name}"), exist_ok=True)
    with open(f"{ROOT}/{name}", "w", encoding="utf-8") as fh:
        fh.write(source)
with open(f"{ROOT}/bill_lines.json", "wb") as fh:
    fh.write(gzip.decompress(base64.b64decode(LINES)))
os.chdir(ROOT)
print({k: len(v) for k, v in json.load(open("bill_lines.json", encoding="utf-8")).items()}, "bill lines")
!nvidia-smi --query-gpu=name,memory.total --format=csv'''
SMOKE = "!python scripts/train_sentence.py --lines bill_lines.json --out /kaggle/working/smoke --smoke"
RUN = "!python scripts/train_sentence.py --lines bill_lines.json --out /kaggle/working/model\n!rm -rf /kaggle/working/model/downloads /kaggle/working/smoke/downloads\n!ls -la /kaggle/working/model"


def lines() -> dict:
    out, r = {}, random.Random(SEED)
    for part, sets in PARTS.items():
        found = {}
        for kind, folder in sets:
            for reading in readings(folder, kind):
                for p in passages(reading["answers"]["markdown"]["text"]):
                    if sum(c.isalpha() for c in p) >= 8 and p.isascii() and not rules(p):
                        found[p] = None
        assert found, f"no pages for {part}: run scripts/saved.py first"
        out[part] = r.sample(sorted(found), min(len(found), MOST[part]))
    return out


def build(bills: dict) -> dict:
    files = sorted((ROOT / "patram_trust").glob("*.py")) + [ROOT / "scripts/train_sentence.py"]
    code = {f.relative_to(ROOT).as_posix(): f.read_text(encoding="utf-8") for f in files} | {"scripts/__init__.py": ""}
    packed = base64.b64encode(gzip.compress(json.dumps(bills, ensure_ascii=False).encode("utf-8"), mtime=0)).decode()
    cell = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    return {"cells": [{"cell_type": "markdown", "metadata": {}, "source": ABOUT}, cell("# The code of this project, as in the repository\nCODE = " + json.dumps(code)),
                      cell("# Sentences of bills, the harmless examples (gzip, base64)\nLINES = " + json.dumps(packed)), cell(SETUP), cell(SMOKE), cell(RUN)],
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"},
                         "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True, "isGpuEnabled": True, "language": "python", "sourceType": "notebook"}},
            "nbformat": 4, "nbformat_minor": 4}


if __name__ == "__main__":
    out = ROOT / "outputs/day10"
    out.mkdir(parents=True, exist_ok=True)
    bills = lines()
    (out / "bill_lines.json").write_text(json.dumps(bills, ensure_ascii=False), encoding="utf-8")
    (out / "train_sentence_kaggle.ipynb").write_text(json.dumps(build(bills)), encoding="utf-8")
    print({k: len(v) for k, v in bills.items()}, "bill lines;", f"{(out / 'train_sentence_kaggle.ipynb').stat().st_size / 1e6:.2f} MB -> outputs/day10/train_sentence_kaggle.ipynb")
