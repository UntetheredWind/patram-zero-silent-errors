"""Pick the small Hindi and handwriting reading test: 26 pages, chosen by labels and id order, before any model run.

    python scripts/make_reading_set.py            # -> data/reading_test/{images,manifest.jsonl,labels.jsonl}

Needs the two public Hyperbots datasets (CC BY 4.0) in data/ext/hindi and data/ext/hand.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reading_test"


def rows(path):
    for line in open(ROOT / path / "metadata.jsonl", encoding="utf-8"):
        yield {**json.loads(line), "dir": ROOT / path}


def pick() -> list[tuple[str, dict]]:
    hindi, clean = list(rows("data/ext/hindi/data/test")), list(rows("data/ext/hindi/data/clean_source"))
    out = []
    plan = [("bilingual", "latin", "tax_invoice", 2), ("bilingual", "latin", "receipt", 2),
            ("hindi", "latin", "tax_invoice", 2), ("hindi", "latin", "receipt", 2),
            ("hindi", "devanagari", "tax_invoice", 3), ("hindi", "devanagari", "receipt", 1)]
    for style, digits, kind, n in plan:
        got = [r for r in hindi if (r["text_style"], r["digits"], r["doc_type"], r["copy_condition"]) ==
               (style, digits, kind, "clean")]
        name = "Hindi, Devanagari digits" if digits == "devanagari" else "Hindi" if style == "hindi" else "Hindi + English"
        out += [(name, r) for r in got[:n]]
    pairs = {r["pair_id"]: r for r in clean}
    for r in hindi:  # every copied tax invoice, and the same page before copying
        if r["doc_type"] == "tax_invoice" and r["copy_condition"] != "clean":
            out += [("photocopy" if "photo" in r["copy_condition"] else "carbon copy", r), ("copies, clean original", pairs[r["id"]])]
    fonts: set[str] = set()
    want = ["expense_report", "delivery_note", "timesheet", "maintenance_report", "expense_report", "delivery_note"]
    hand = list(rows("data/ext/hand/data/test"))
    for kind in want:  # a different handwriting style each time
        r = next(r for r in hand if r["doc_type"] == kind and r["writer_font"] not in fonts)
        fonts.add(r["writer_font"])
        out.append(("handwriting font", r))
    return out


if __name__ == "__main__":
    (OUT / "images").mkdir(parents=True, exist_ok=True)
    with open(OUT / "manifest.jsonl", "w", encoding="utf-8") as man, open(OUT / "labels.jsonl", "w", encoding="utf-8") as lab:
        for group, r in pick():
            shutil.copy(r["dir"] / r["file_name"], OUT / "images" / r["file_name"])
            m = {"id": r["id"], "template": group, "image": "images/" + r["file_name"], "doc_type": r["doc_type"]}
            man.write(json.dumps(m) + "\n")
            keep = ("fields", "tables", "labels", "ocr_text", "writer_font", "text_style", "digits", "font")
            lab.write(json.dumps({**m, **{k: r.get(k) for k in keep}}, ensure_ascii=False) + "\n")
            print(f"{group:26} {r['id']:16} {r['doc_type']:20} {r.get('writer_font') or r.get('font')}")
