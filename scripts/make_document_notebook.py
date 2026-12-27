"""Write the notebook that checks anyone's own document on Kaggle's free GPUs, for those without a GPU of their own.

    python scripts/make_document_notebook.py                         # -> notebooks/check_document_kaggle.ipynb
    python scripts/make_document_notebook.py --trial a.jpg b.png     # -> outputs/day6/document_trial.ipynb, these pages inside

The code and one sample invoice are inside the notebook, so it needs no dataset of ours. The document stays in the user's own private notebook.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.make_reading_notebook import notebook  # noqa: E402
from scripts.make_teammate_notebooks import CHECK  # noqa: E402

SAMPLE = ROOT / "docs/demo/images/inv_0037.jpg"          # synthetic
ABOUT = """# Check your own bill with Patram 1.5

A photo, scan or PDF of a GST invoice, a trade bill, a mandi slip or any receipt. You get every value with a status, **accept**, **check** or
**no value**, and the reason, next to the page.

1. **Settings > Accelerator > GPU T4 x2**, and Internet on.
2. **Add-ons > Secrets:** `HF_TOKEN`, your Hugging Face token, after accepting the terms on the page of bharatgenai/Patram1.5-7B.
3. **Add Input > Upload** your documents as a private dataset. Keep this notebook private too. Without a document it reads a sample invoice of ours.
4. **Run All.** Loading takes about 3 minutes, then 1 to 2 minutes per page.

The kind of bill is recognised by its text. If the guess is wrong, set `KIND` below to `"gst"`, `"trade"`, `"slip"` or `"receipt"`."""
SETUP = '''import base64, glob, os, sys, time
T0, ROOT = time.time(), "/tmp/patram_check"
for name, source in CODE.items():
    os.makedirs(os.path.dirname(f"{ROOT}/{name}"), exist_ok=True)
    with open(f"{ROOT}/{name}", "w", encoding="utf-8") as fh:
        fh.write(source)
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.makedirs("samples", exist_ok=True)
for name, data in SAMPLES.items():
    with open(f"samples/{name}", "wb") as fh:
        fh.write(base64.b64decode(data))
KINDS_OF_FILE = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".pdf")
DOCS = [p for p in sorted(glob.glob("/kaggle/input/**/*", recursive=True)) if p.lower().endswith(KINDS_OF_FILE)]
print(len(DOCS), "documents of yours" if DOCS else "documents of yours, so Patram reads our sample. For your own: Add Input > Upload, then Run All again")
DOCS = DOCS or sorted(glob.glob("samples/*"))'''
LOAD = '''!pip install -q transformers==4.57.6 accelerate einops huggingface_hub pypdfium2
from huggingface_hub import snapshot_download
from patram_trust import runner
from scripts import check_document
model, processor = runner.load(snapshot_download(MODEL, revision=REVISION, local_dir="/tmp/Patram1.5-7B", token=HF_TOKEN), quant="none")
print(f"ready after {time.time() - T0:.0f} s")'''
RUN = '''from html import escape
from IPython.display import HTML, display
OUT = "/kaggle/working/reports"
ask = lambda image, prompt, budget: runner.ask(model, processor, image, prompt, max_new_tokens=budget)
for doc in DOCS:
    t = time.time()
    try:
        check_document.main([doc, "--out", OUT, *(["--kind", KIND] if KIND else [])], load=lambda _: ask)
    except SystemExit as stopped:          # a file that cannot be read: it is named, the others go on
        print(stopped)
    print(f"  {time.time() - t:.0f} s")
if len(DOCS) <= 5:
    for page in sorted(glob.glob(OUT + "/*.html")):
        with open(page, encoding="utf-8") as fh:
            display(HTML(f'<iframe srcdoc="{escape(fh.read())}" style="width:100%;height:800px;border:0"></iframe>'))
print(f"all done after {(time.time() - T0) / 60:.0f} min")'''


def build(samples: list[Path]) -> dict:
    files = sorted((ROOT / "patram_trust").glob("*.py")) + [ROOT / "scripts/check_document.py"]
    code = {f.relative_to(ROOT).as_posix(): f.read_text(encoding="utf-8") for f in files} | {"scripts/__init__.py": ""}
    inside = {f"{f.stem}{f.suffix}".replace(" ", "_"): base64.b64encode(f.read_bytes()).decode() for f in samples}
    nb = notebook([])
    make = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    nb["cells"][0]["source"] = ABOUT
    nb["cells"] = [nb["cells"][0], *map(make, ["KIND = None", CHECK, "SAMPLES = " + json.dumps(inside), "# The code of this project, as in the repository\nCODE = "
                                               + json.dumps(code, indent=0), SETUP, LOAD, RUN])]
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), "cell", "exec")
    return nb


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--trial", nargs="+", type=Path, default=[])
    a = ap.parse_args()
    path = ROOT / ("outputs/day6/document_trial.ipynb" if a.trial else "notebooks/check_document_kaggle.ipynb")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build(a.trial or [SAMPLE]), indent=1), encoding="utf-8")
    print(path.relative_to(ROOT), f"{path.stat().st_size / 1e6:.2f} MB")
