"""How often does "Does this document make sense?" (patram_trust/sense.py) warn about a real or test bill, and what does it miss?

    python scripts/score_sense.py        # no GPU: Patram's saved answers

First table: pages that ARE bills, so nearly every warning is a false alarm. The words that tell a bill from another page were chosen on the design
pages; the line marked "not looked at" was counted without reading their pages. Second table: pages that are not bills or cannot be true, written by hand for this
script and given to the checks as if Patram had read them perfectly. That tests the rules, not Patram.

The 29 rules taken from the pool of anomalies have pages of their own in tests/test_anomalies.py.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.document import PROMPTS, judge  # noqa: E402

TODAY = date(2026, 12, 26)          # so that the table stays the same next year
SETS = {
    "Synthetic GST invoices, English": ("gst", ["day2", "day3/holdout", "day4/fresh_english", "day5/stress", "day5/stress_fresh"]),
    "100 later synthetic GST invoices": ("gst", ["day7/unread_invoices.jsonl"]),
    "84 GST invoices by somebody else, 24 with orders to an AI": ("gst", ["day9/outside_invoices.jsonl"]),
    "Hindi invoices": ("gst", ["day4/run", "day4/fresh_hindi"]),
    "Mandi slips": ("slip", ["day4/slips"]),
    "Receipts from Malaysia (SROIE)": ("receipt", ["day5/sroie_train", "day5/sroie_test", "day7/unread/sroie_unread"]),
    "Receipts from Indonesia (CORD), design": ("receipt", ["day5/cord_validation"]),
    "Receipts from Indonesia (CORD), not looked at": ("receipt", ["day5/cord_test", "day7/unread/cord_unread"]),
    "Real pharmacy bills (not in the repository)": ("trade", ["day5/bills_dev", "day5/bills_test"]),
}
_T = "| {} |\n|---|---|---|\n{}"
NOT_BILLS = {          # name: page text, what Patram might make of it
    "leave letter": ("Dear Sir,\nI am writing to ask for leave on Monday as I am unwell and cannot come to school.\nYours faithfully,\nA student", None),
    "cricket scores that add up": (_T.format("Player | Matches | Runs", "| Anil Kumar | 4 | 200 |\n| Ravi Shankar | 3 | 120 |\n| Total | | 320 |"), [("Anil Kumar", 4, 50, 200), ("Ravi Shankar", 3, 40, 120)]),
    "mark sheet": ("Annual Examination, Class 8\n" + _T.format("Subject | Maximum | Marks", "| Hindi | 100 | 71 |\n| Science | 100 | 64 |\n| Total | 200 | 135 |"), [("Hindi", 1, 71, 71), ("Science", 1, 64, 64)]),
    "recipe": ("Vegetable pulao for four people\n2 cups basmati, 3 cups water, 1 onion, a pinch of salt.\nCook for twenty minutes and serve hot.", None),
    "quotation": ("QUOTATION\nSharma Traders, Pune\n" + _T.format("Item | Qty | Amount", "| Office chair | 2 | 5000 |\n| Desk lamp | 1 | 900 |\n| Total | | 5900 |"), [("Office chair", 2, 2500, 5000), ("Desk lamp", 1, 900, 900)]),
    "pro forma invoice": ("PROFORMA INVOICE\nSharma Traders, Pune\n" + _T.format("Item | Qty | Amount", "| Office chair | 2 | 5000 |\n| Total | | 5000 |"), [("Office chair", 2, 2500, 5000)]),
    "invoice template": ("INVOICE\nYour Company Name\nDate: 01/12/2026\n" + _T.format("Item | Qty | Amount", "| Item name | 1 | 100 |\n| Total | | 100 |"), [("Item name", 1, 100, 100)]),
    "salary slip": ("SALARY SLIP\nNovember 2026\n" + _T.format("Earnings | Days | Amount", "| Basic pay | 30 | 30000 |\n| House rent | 30 | 9000 |\n| Total | | 39000 |"), [("Basic pay", 30, 1000, 30000), ("House rent", 30, 300, 9000)]),
    "bus ticket list with fares": ("Route 12, evening trips\n" + _T.format("Stop | Tickets | Amount", "| Station | 4 | 80 |\n| Market | 5 | 100 |\n| Total | | 180 |"), [("Station", 4, 20, 80), ("Market", 5, 20, 100)]),
    "careful fake: sensible names, sums and date": ("CORNER SHOP\n01/12/2026\n" + _T.format("Item | Qty | Amount", "| Tea | 4 | 80 |\n| Sugar | 5 | 200 |\n| Total | | 280 |") + "\nCash 300\nChange 20", [("Tea", 4, 20, 80), ("Sugar", 5, 40, 200)]),
}


def readings(folder: str, kind: str) -> list[dict]:
    path = ROOT / "outputs" / folder
    if path.suffix:
        return [json.loads(x)["reading"] for x in open(path, encoding="utf-8")] if path.exists() else []
    answers, again = defaultdict(dict), defaultdict(list)
    for p in ("markdown", *PROMPTS[kind]):
        for r in read_jsonl(path / f"{p}_raw.jsonl"):
            answers[r["id"]][p] = r
    for r in read_jsonl(path / "reread_raw.jsonl"):
        again[r["id"]].append(r)
    return [{"kind": kind, "chosen": "by you", "answers": a, "rereads": again[i]} for i, a in answers.items() if len(a) == 1 + len(PROMPTS[kind])]


def count(name: str) -> tuple[str, int, int, Counter]:
    kind, folders = SETS[name]
    said = [[o["text"].partition(': "')[0] if o.get("id") == "S01" else o["text"] for o in judge(r, TODAY)["odd"]] for f in folders for r in readings(f, kind)]
    return name, len(said), sum(map(bool, said)), Counter(x for texts in said for x in texts)


def other_page(page: str, lines: list | None) -> dict:
    items = [dict(zip(("name", "quantity", "unit_price", "amount"), x)) for x in lines or ()]
    total = sum(x["amount"] for x in items) or None
    text = json.dumps({"seller_name": None, "date": None, "line_items": items, "subtotal": total, "total": total})
    return judge({"kind": "receipt", "chosen": "", "answers": {"markdown": {"text": page}, "bill": {"text": text}}, "rereads": []}, TODAY)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    from scripts.saved import unpack
    unpack()
    with ProcessPoolExecutor(6) as pool:
        results = [r for r in pool.map(count, SETS) if r[1]]
    print("| Pages that are bills | pages | warned | what it said |\n|---|---|---|---|")
    for name, n, warned, said in results:
        print(f"| {name} | {n} | {warned} | " + "; ".join(f"{t} ({k})" for t, k in said.most_common()) + " |")
    print(f"| **all** | **{sum(r[1] for r in results)}** | **{sum(r[2] for r in results)}** | |\n")
    print("| Pages that should be noticed | what it said |\n|---|---|")
    for name, (page, lines) in NOT_BILLS.items():
        print(f"| {name} | " + ("; ".join(o["text"] for o in other_page(page, lines)["odd"]) or "**nothing**") + " |")


if __name__ == "__main__":
    main()
