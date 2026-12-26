"""Write the two Kaggle notebooks for the day 4 fresh test, and pick its Hindi pages.

    python scripts/make_fresh_notebooks.py     # -> data/fresh_hindi/, outputs/day4/upload_fresh/fresh_{hindi,english}.ipynb

Hindi: every tax invoice and credit note of the public test split that no earlier run has read (26 pages).
English: 50 new made-up invoices (`make_invoices.py --n 50 --out data/synth_fresh --seed 23`).
The rules are frozen first (outputs/day4/frozen.json). The notebooks print no scores.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from scripts.make_day3_notebook import INSTALL  # noqa: E402
from scripts.make_reading_notebook import HINDI, RUN, SETUP, notebook  # noqa: E402
from scripts.make_reading_set import rows  # noqa: E402

ENGLISH_RUN = '''os.makedirs("data/job", exist_ok=True)
DATA = os.path.dirname([m for m in glob.glob("/kaggle/input/**/manifest.jsonl", recursive=True) if "fresh" in m][0])
ids = [json.loads(l)["id"] for l in open(DATA + "/manifest.jsonl", encoding="utf-8")]
print(len(ids), "invoices")
assert len(ids) == 50
DEADLINE = T0 + 4 * 3600
left = batch.run(model, processor, DATA, OUT, "extract", deadline=DEADLINE)
left += batch.run(model, processor, DATA, OUT, "markdown", deadline=DEADLINE)
left += reread.run(model, processor, DATA, OUT, ids, DEADLINE)
print("complete" if not left else f"{left} left", f"| {(time.time() - T0) / 60:.0f} min")'''


def label(r: dict) -> dict:
    """A credit note has the same fields as an invoice under other names."""
    t = json.loads(r["labels"])
    if r["doc_type"] == "credit_note":
        t |= {"invoice_number": t["credit_note_number"], "invoice_date": t["credit_note_date"],
              "bill_to_name": t["buyer_name"], "bill_to_gstin": t["buyer_gstin"]}
    return {"id": r["id"], "template": r["doc_type"], "digits": r["digits"], "text_style": r["text_style"],
            "copy_condition": r["copy_condition"], "labels": json.dumps(t, ensure_ascii=False)}


if __name__ == "__main__":
    used = {r["id"] for r in read_jsonl(ROOT / "data/reading_test/labels.jsonl")}
    new = [r for r in rows("data/ext/hindi/data/test") if r["doc_type"] in ("tax_invoice", "credit_note") and r["id"] not in used]
    (ROOT / "data/fresh_hindi").mkdir(exist_ok=True)
    (ROOT / "data/fresh_hindi/labels.jsonl").write_text("".join(json.dumps(label(r), ensure_ascii=False) + "\n" for r in new), encoding="utf-8")
    pages = [{"id": r["id"], "template": r["doc_type"], "doc_type": "tax_invoice", "url": f"{HINDI}test/{r['id']}.jpg"} for r in new]
    out = ROOT / "outputs/day4/upload_fresh"
    hindi = notebook(pages)
    hindi["cells"][0]["source"] = "# Day 4 fresh test, Hindi: 26 public pages not read before (rules frozen)\n\nMade by `scripts/make_fresh_notebooks.py`."
    english = notebook([])
    for cell, src in zip(english["cells"], ["# Day 4 fresh test, English: 50 new invoices (rules frozen)\n\nMade by `scripts/make_fresh_notebooks.py`.",
                                             "PAGES = []", SETUP, INSTALL, ENGLISH_RUN]):
        cell["source"] = src
    assert RUN in [c["source"] for c in hindi["cells"]]
    for name, nb in (("hindi", hindi), ("english", english)):
        (out / f"fresh_{name}.ipynb").write_text(json.dumps(nb, indent=1), encoding="utf-8")
    print(len(new), "Hindi pages:", sum(r["doc_type"] == "tax_invoice" for r in new), "tax invoices")
