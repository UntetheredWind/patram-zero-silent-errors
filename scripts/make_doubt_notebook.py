"""Write the Kaggle notebook that asks Patram about its own doubt, on pages of the stress set (about 1 h 45 min).

    python scripts/make_doubt_notebook.py      # -> outputs/day5/upload/doubt.ipynb, notebooks/day5_doubt_kaggle.ipynb

84 pages: clean, blurred and photocopied ones (is it unsure where it is wrong?), bills that are wrong on the paper (does it
notice?) and pages with an empty field (does it leave it empty?). Prints no scores.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.doubt import PROMPTS  # noqa: E402
from scripts.make_day3_notebook import INSTALL  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402
from scripts.make_stress_notebook import SETUP  # noqa: E402

KEEP = ["clean", "blur", "photocopy", "misprint", "awkward-blank"]
RUN = '''batch.PROMPTS.update({k: tuple(v) for k, v in PROMPTS.items()})
DEADLINE = T0 + 5 * 3600
left = sum(batch.run(model, processor, "data/job", OUT, p, deadline=DEADLINE) for p in PROMPTS)
print("complete" if not left else f"{left} left", f"| {(time.time() - T0) / 60:.0f} min")'''

if __name__ == "__main__":
    nb = notebook([])
    text = ("# Day 5: does Patram know when it is unsure? (Kaggle, 2x T4, full precision)\n\nMade by `scripts/make_doubt_notebook.py`. "
            "Needs GPU T4 x2, internet, the `HF_TOKEN` secret and the private dataset patram-stress-day5 (code and pages).")
    setup = SETUP.replace('rows = [m for m in rows if m["base"] % 2 in PART]', 'rows = [m for m in rows if m["id"].startswith(tuple(KEEP))]')
    assert "KEEP" in setup
    for cell, src in zip(nb["cells"], [text, f"KEEP = {json.dumps(KEEP)}\nPROMPTS = {json.dumps(PROMPTS, indent=1)}", setup, INSTALL, RUN]):
        cell["source"] = src
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), "cell", "exec")
    for path in (ROOT / "outputs/day5/upload/doubt.ipynb", ROOT / "notebooks/day5_doubt_kaggle.ipynb"):
        path.write_text(json.dumps(nb, indent=1), encoding="utf-8")
        print(path.name)
