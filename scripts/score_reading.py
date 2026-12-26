"""Score the Hindi / copies / handwriting reading test.

    python scripts/score_reading.py --run outputs/day4/run         # -> report on screen, outputs/day4/run/reading.json

Two views:
  page text   is each printed value somewhere in Patram's Markdown reading? A value printed n times must appear n times.
              Small table values (serial number, quantity, unit, GST %) are left out: they match by accident.
  fields      tax invoices only: is each field of the JSON answer right, wrong or blank?
Devanagari digits count as their ordinary digits, and digit grouping, spaces and currency signs are ignored.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.score import DATE_FORMATS  # noqa: E402

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
TABLE = {"line_items": {"description": "words", "hsn": "ids", "rate": "amounts", "taxable_value": "amounts"}}
AMOUNTS = {"taxable_total", "cgst", "sgst", "igst", "round_off", "grand_total", "amount", "subtotal", "total", "tax",
           "hourly_rate", "billable_amount", "total_hours", "total_claimed", "parts_cost", "labour_hours", "labor_hours"}


def fold(v) -> str:
    """One spelling for the same characters: composed nukta letters, digits, case, no spaces, commas or currency."""
    s = unicodedata.normalize("NFKC", str(v)).translate(DIGITS).lower()
    s = unicodedata.normalize("NFD", s).replace("\u200d", "").replace("\u200c", "")
    s = re.sub(r"[–—−]", "-", s)
    return re.sub(r"[\s,₹$*|\\#+]|<[^>]*>", "", s)


def money(v):
    s = re.sub(r"[^\d.\-]", "", str(v).translate(DIGITS).replace("−", "-"))
    try:
        return round(float(s.strip(".")), 2)
    except ValueError:
        return None


def date(v):
    s = str(v).translate(DIGITS).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return s


def kind(key: str, value: str) -> str:
    if key in AMOUNTS:
        return "amounts"
    if "date" in key or key in {"week_start", "date"}:
        return "dates"
    return "ids" if re.search(r"\d", value) and not re.search(r"[\u0900-\u097f]|\s\w+\s", value) else "words"


def printed_values(lab: dict):
    """(key, kind, printed value) of everything worth finding on the page."""
    hand = lab["id"].startswith("hw")
    for f in lab["fields"]:
        if f["value"] and (not hand or f.get("handwritten")):
            yield f["key"], kind(f["key"], str(f["value"])), str(f["value"])
    for t in lab.get("tables") or []:
        want = TABLE.get(t["name"], {})
        for i, row in enumerate(t["display_rows"]):
            for col, cell in zip(t["columns"], row):
                if col in want:
                    yield f"{t['name']}.{i}.{col}", want[col], str(cell)


def page_fold(text: str, drop_dot: bool = False) -> str:
    """Like fold, but keeps the gaps, so that neighbouring numbers in a table stay apart."""
    s = unicodedata.normalize("NFKC", text).translate(DIGITS).lower()
    s = unicodedata.normalize("NFD", s).replace("\u200d", "").replace("\u200c", "")
    s = s.replace("\u093c", "") if drop_dot else s
    s = re.sub(r"<[^>]*>|[₹$*|\\#+]", " ", re.sub(r"[–—−]", "-", s))
    s = re.sub(r"(?<=\d),(?=\d)", "", s).replace(",", " ")
    return re.sub(r"\s+", " ", s)


def found_in(text: str, needles: list[tuple[str, str, str]], drop_dot: bool = False):
    """Longest first, blanking each match, so one printed copy cannot serve two fields or sit inside a longer number."""
    text, out = page_fold(text, drop_dot), {}
    for key, k, v in sorted(needles, key=lambda n: -len(fold(n[2]))):
        f = fold(v)
        if k == "amounts":  # 24,126.84 may be written 24126.84; a trailing .00 may be dropped
            f = re.sub(r"[^\d.]", "", f)
            pat = re.escape(f[:-3]) + r"(?:\.00)?" if f.endswith(".00") else re.escape(f)
        else:  # words may be split anywhere by spaces or line breaks, and long codes by a space
            pat = (" ?" if k in ("words", "dates") or len(f) >= 10 else "").join(re.escape(c) for c in f)
        left = r"(?<![\d.])" if k == "amounts" else r"(?<!\d)" if f[:1].isdigit() else ""
        right = r"(?!\d|\.\d)" if f[-1:].isdigit() else ""
        m = re.search(left + pat + right, text)
        out[key] = bool(m)
        if m:
            text = text[:m.start()] + "\u0001" * (m.end() - m.start()) + text[m.end():]
    return out


def score_fields(pred: dict | None, lab: dict):
    """(field, verdict, truth, answer) for a tax invoice."""
    t, p = json.loads(lab["labels"]), pred or {}
    pairs = [("invoice_number", "id", t["invoice_number"]), ("invoice_date", "date", t["invoice_date"]),
             ("seller_name", "word", t["seller_name"]), ("seller_gstin", "id", t["seller_gstin"]),
             ("buyer_name", "word", t["bill_to_name"]), ("buyer_gstin", "id", t["bill_to_gstin"]),
             ("taxable_value", "money", t["taxable_total"]), ("cgst", "money", t.get("cgst")),
             ("sgst", "money", t.get("sgst")), ("igst", "money", t.get("igst")),
             ("round_off", "money", t.get("round_off")), ("grand_total", "money", t["grand_total"])]
    rows = [(k, kd, truth, p.get(k)) for k, kd, truth in pairs]
    items = p.get("line_items") if isinstance(p.get("line_items"), list) else []
    for i, it in enumerate(t["line_items"]):
        got = items[i] if i < len(items) and isinstance(items[i], dict) else {}
        for k, kd, src in (("description", "word", "description"), ("hsn", "id", "hsn"), ("quantity", "money", "quantity"),
                           ("unit_price", "money", "rate"), ("gst_rate", "money", "gst_rate"),
                           ("taxable_value", "money", "taxable_value")):
            rows.append((f"items.{i}.{k}", kd, it[src], got.get(k)))
    for k, kd, truth, got in rows:
        blank = got in (None, "", "null")
        if kd == "money":
            truth_v, got_v = money(truth or 0), None if blank else money(got)
            verdict = "right" if got_v == truth_v or (blank and not truth) else "blank" if blank else "wrong"
        elif blank:
            verdict = "blank"
        else:
            norm = date if kd == "date" else fold
            verdict = "right" if norm(got) == norm(truth) else "wrong"
        yield k, verdict, truth, got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="outputs/day4/run")
    ap.add_argument("--labels", default="data/reading_test/labels.jsonl")
    a = ap.parse_args()
    run, labels = ROOT / a.run, {r["id"]: r for r in read_jsonl(ROOT / a.labels)}
    text = {r["id"]: r for r in read_jsonl(run / "markdown_raw.jsonl")}
    ext = {r["id"]: r for r in read_jsonl(run / "extract_raw.jsonl")}
    groups = list(dict.fromkeys(r["template"] for r in labels.values()))
    detail = []
    seen, page = defaultdict(Counter), defaultdict(list)
    for i, r in text.items():
        needles = list(printed_values(labels[i]))
        hit = found_in(r["text"], needles)
        easy = found_in(r["text"].replace("\u093c", ""), [(k, c, unicodedata.normalize("NFD", v).replace("\u093c", ""))
                                                       for k, c, v in needles if c == "words"], drop_dot=True)
        for v in easy.values():
            seen[labels[i]["template"]]["words, dot ignored", v] += 1
        for key, k, v in needles:
            seen[labels[i]["template"]][k, hit[key]] += 1
            detail.append({"view": "text", "id": i, "key": key, "kind": k, "ok": hit[key], "truth": v})
        page[labels[i]["template"]].append(r)
    print(f"Page text: values found, of those printed ({len(text)} of {len(labels)} pages)\n")
    print("| Pages | n | amounts | numbers and codes | dates | words | words, ignoring the dot in फ़ and ज़ | cut off |\n|---|---|---|---|---|---|---|---|")
    for g in groups:
        c = seen[g]
        cell = lambda k: f"{c[k, True]}/{c[k, True] + c[k, False]}" if c[k, True] + c[k, False] else "-"  # noqa: E731
        print(f"| {g} | {len(page[g])} | " + " | ".join(cell(k) for k in ("amounts", "ids", "dates", "words", "words, dot ignored")) +
              f" | {sum(r['truncated'] for r in page[g])} |")
    tally = defaultdict(Counter)
    for i, r in ext.items():
        for key, verdict, truth, got in score_fields(r["pred"], labels[i]):
            part = "words" if key.endswith(("name", "description")) else "gstin" if "gstin" in key else "numbers"
            tally[labels[i]["template"]][part, verdict] += 1
            detail.append({"view": "fields", "id": i, "key": key, "kind": part, "ok": verdict == "right",
                           "verdict": verdict, "truth": truth, "got": got})
    print(f"\nTax invoice fields, plain Patram, no checks ({len(ext)} pages; right / wrong / blank)\n")
    print("| Pages | n | numbers, dates, codes | GSTIN | Hindi words | unreadable JSON |\n|---|---|---|---|---|---|")
    for g in groups:
        rows = [r for r in ext.values() if labels[r["id"]]["template"] == g]
        if rows:
            cell = lambda k: " / ".join(str(tally[g][k, v]) for v in ("right", "wrong", "blank"))  # noqa: E731
            print(f"| {g} | {len(rows)} | {cell('numbers')} | {cell('gstin')} | {cell('words')} | {sum(not r['parsed'] for r in rows)} |")
    (run / "reading.json").write_text(json.dumps(detail, ensure_ascii=False, indent=0), encoding="utf-8")


if __name__ == "__main__":
    main()
