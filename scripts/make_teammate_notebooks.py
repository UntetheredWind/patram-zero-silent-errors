"""Write the two remaining test runs as notebooks that need no dataset of ours, so a teammate can run them on their own account.

    python scripts/make_teammate_notebooks.py   # -> outputs/day5/teammate/patram_{1_receipts,2_bills}.ipynb

Same readings as receipts_test_b and bills_test: same pages, prompts, code and model version. The four code files they need are
written out by the notebook itself. It checks the GPUs and the Hugging Face token first, and packs the answers into one zip.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import make_bills_notebook as bills  # noqa: E402
from scripts import make_receipt_notebooks as receipts  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402

CODE = ["__init__.py", "extract.py", "batch.py", "runner.py"]
REVISION = "02bef1fe7f87ee19288aacca852a7314567e3d96"   # of 26 November 2026: what all our runs read with
CHECK = f'''# Setup check: stops here within a minute if something is missing
import sys, torch, urllib.error, urllib.request
from kaggle_secrets import UserSecretsClient
assert sys.version_info >= (3, 11) and int(torch.__version__.split(".")[1]) >= 4, (
    f"This Kaggle notebook uses an old environment (Python {{sys.version.split()[0]}}, PyTorch {{torch.__version__}}). "
    "In the right-hand panel: Session options > Environment > Always use latest environment. Then save the version again.")
assert torch.cuda.device_count() == 2, "Choose the accelerator GPU T4 x2 (Settings > Accelerator)"
HF_TOKEN = UserSecretsClient().get_secret("HF_TOKEN").strip()
MODEL, REVISION = "bharatgenai/Patram1.5-7B", "{REVISION}"
# Without huggingface_hub: the install below replaces it, and a library that is already loaded cannot be replaced.
try:
    urllib.request.urlopen(urllib.request.Request(f"https://huggingface.co/{{MODEL}}/resolve/{{REVISION}}/config.json",
                                                  headers={{"Authorization": "Bearer " + HF_TOKEN}}), timeout=60).read()
except urllib.error.HTTPError as e:
    raise SystemExit(f"Hugging Face says {{e.code}}: accept the terms on the page of {{MODEL}}, and check the token") from None
print("setup is fine")'''
COPY = '''for src in glob.glob("/kaggle/input/**/patram_trust", recursive=True):
    if "stress-day5" in src:
        shutil.copytree(src, f"{ROOT}/patram_trust", dirs_exist_ok=True)
'''
WRITE = '''os.makedirs(ROOT + "/patram_trust", exist_ok=True)
for name, source in CODE.items():
    with open(f"{ROOT}/patram_trust/{name}", "w", encoding="utf-8") as fh:
        fh.write(source)
'''
LOAD = '''!pip install -q transformers==4.57.6 accelerate einops huggingface_hub
from huggingface_hub import snapshot_download
MODEL_DIR = snapshot_download(MODEL, revision=REVISION, local_dir="/tmp/Patram1.5-7B", token=HF_TOKEN)
from patram_trust import batch, runner
model, processor = runner.load(MODEL_DIR, quant="none")
print(f"ready after {time.time() - T0:.0f} s")'''
PACK = '''
import zipfile
with zipfile.ZipFile(f"{OUT}/NAME.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for path in sorted(glob.glob(f"{OUT}/**/*_raw.jsonl", recursive=True)):
        z.write(path, os.path.relpath(path, OUT))
        print(os.path.relpath(path, OUT), sum(1 for _ in open(path, encoding="utf-8")), "pages")
print("Done: send back NAME.zip" if not left else "NOT complete: send back NAME.zip and say so")'''


def build(name: str, title: str, about: str, source: dict) -> dict:
    """The run in `source`, with the code inside, the checks in front and the zip at the end."""
    data, setup, run = (source["cells"][i]["source"] for i in (1, 2, 4))
    assert setup.count(COPY) == 1
    code = "CODE = " + json.dumps({f: (ROOT / "patram_trust" / f).read_text(encoding="utf-8") for f in CODE}, indent=1)
    text = (f"# {title}\n\n{about}\n\n**Before running:** Settings > Accelerator > GPU T4 x2; Internet on; Add-ons > Secrets: `HF_TOKEN`, your own Hugging Face "
            "token, after accepting the terms on the page of bharatgenai/Patram1.5-7B. Keep the notebook private. Prints no scores.\n\n"
            f"**Then:** Save Version > Save & Run All (Commit). When it is done, download `{name}.zip` from the Output tab.")
    nb = notebook([])
    make = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    nb["cells"] = [nb["cells"][0], *map(make, [CHECK, data, code, setup.replace(COPY, WRITE), LOAD, run + PACK.replace("NAME", name)])]
    nb["cells"][0]["source"] = text
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), name, "exec")
    return nb


if __name__ == "__main__":
    out = ROOT / "outputs/day5/teammate"
    out.mkdir(parents=True, exist_ok=True)
    for name, title, about, source in (
            ("patram_1_receipts", "Patram reads 231 public receipts", "SROIE test receipts 130 to 360, CC BY 4.0. About 3 hours.",
             receipts.build([receipts.job("sroie", "test", 130)], "test, job b")),
            ("patram_2_bills", "Patram reads 101 real pharmacy bills", "From rajdeepsingh67/indian-pharmacy-invoices (Medical Bills Dataset by dhruvasingh), "
             "CC BY 4.0. Real businesses: for testing only, please do not publish the output. About 4 hours.", bills.build(["blind", "holdout"]))):
        (out / f"{name}.ipynb").write_text(json.dumps(build(name, title, about, source), indent=1), encoding="utf-8")
        print(name)
