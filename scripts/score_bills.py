"""Real pharmacy trade bills: how many lines are read right, what is accepted wrongly, and which bills do not add up?

    python scripts/score_bills.py --split dev -v       # the bills this was designed on
    python scripts/score_bills.py                      # the 101 test bills, scored once

The public labels cover tablet and capsule lines only: brand, strips bought, and the amounts printed on the line. So quantities and
amounts are judged on those lines; everything else is shown but not judged. A line amount is right if it is one of the printed ones.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import number, plain  # noqa: E402
from patram_trust.discover import NOT_MONEY, QTY, RATE, values  # noqa: E402
from patram_trust.ledger import decide_ledger  # noqa: E402

SPLITS = {"dev": ["dev"], "test": ["blind", "holdout"]}
AMOUNT = re.compile(r"(?i)am(ou|ow)?n?t|taxable|total|value|net")
OTHER = re.compile(r"(?i)gst|disc|ds\.|sch|scm|%|mrp|cgst|sgst|rate")          # printed on the line, but not in the labels


def likeness(brand: str, row: list) -> float:
    """How well a brand name, spaces and signs aside, appears in a row: 1.0 is letter for letter."""
    b, t = plain(brand), plain(" ".join(map(str, row)))
    if len(b) < 3:
        return 0.0
    return max(SequenceMatcher(None, b, t[i:i + len(b)]).ratio() for i in range(max(1, len(t) - len(b) + 1)))


def line_of(label: dict, rows: list[list], used: set[int]) -> int | None:
    """The row of this brand; between rows of one brand, the one with the most of its numbers. A row is never found by numbers alone."""
    free = {i: likeness(label["brand"], r) for i, r in enumerate(rows) if i not in used}
    if not free or max(free.values()) < 0.75:
        return None
    close = [i for i in free if free[i] >= max(free.values()) - 0.05]
    known = [*(label["amounts"] or []), label["qty"]]
    return max(close, key=lambda i: sum(any(values(c) is not None and abs(values(c) - a) <= 0.011 for c in rows[i]) for a in known if a is not None))


def judge_bill(job) -> dict:
    label, table, head, page = job
    d, c, silent, used = decide_ledger(table, head, page), Counter(), [], set()
    c["lines"] = len(label["required"])
    for x in label["required"]:
        i = line_of(x, d["rows"], used)
        if i is None:
            c["line not read"] += 1
            continue
        used.add(i)
        for j, h in enumerate(d["columns"]):
            cell, read = d["cells"].get((i, j)), values(d["rows"][i][j])
            if read is None or cell is None:
                continue
            if QTY.search(h) and not re.search(r"(?i)disc|free|fr\b", h):
                kind, right = "quantity", lambda v, x=x: abs(v - x["qty"]) < 0.01
            elif AMOUNT.search(h) and not OTHER.search(h) and not RATE.search(h) and not NOT_MONEY.search(h):
                kind, right = "amount", lambda v, x=x: any(abs(v - a) <= 0.011 for a in x["amounts"])
            else:
                continue
            if kind == "amount" and h.strip().lower() == "value" and j and re.search(r"(?i)gst|%", d["columns"][j - 1]):
                continue                      # "GST (%) | Value" is the tax, which the key leaves out
            if x["qty" if kind == "quantity" else "amounts"] is None:
                c["no label"] += 1            # the key does not say
                continue
            c[kind, "read", bool(right(read))] += 1
            c[kind, cell["decision"], bool(right(number(cell["value"])))] += 1
            if cell["decision"] == "accept" and not right(number(cell["value"])):
                silent.append((label["id"], x["brand"], h, cell["value"], x["qty"] if kind == "quantity" else x["amounts"]))
    c["pages", d["page"]] += 1
    c["sums found"] += len(d["rules"])
    c["bills with a sum"] += bool(d["rules"])
    c["total read"] += d["head"]["amount_to_pay"]["value"] is not None
    c["total confirmed"] += d["head"]["amount_to_pay"]["decision"] == "accept"
    return {"id": label["id"], "c": c, "silent": silent, "paper": d["paper"], "rules": d["rules"], "layout": tuple(re.sub(r"\W", "", h).lower() for h in d["columns"])}


def load(split: str) -> list[tuple]:
    run = ROOT / f"outputs/day5/bills_{split}"
    text = {p: {r["id"]: r["text"] for r in read_jsonl(run / f"{p}_raw.jsonl")} for p in ("table", "head", "markdown")}
    labels = [json.loads(line) for s in SPLITS[split] for line in open(ROOT / f"data/pharmacy/{s}.jsonl", encoding="utf-8")]
    return [(x, text["table"][x["id"]], text["head"].get(x["id"], ""), text["markdown"].get(x["id"])) for x in labels if x["id"] in text["table"]]


def print_table(split: str = "test", verbose: bool = False) -> None:
    if not (ROOT / f"outputs/day5/bills_{split}/table_raw.jsonl").exists():
        print(f"\nReal pharmacy bills ({split}): answers not here. They name real businesses, so only the scores are published, in the README.")
        return
    with ProcessPoolExecutor(6) as pool:
        done = list(pool.map(judge_bill, load(split), chunksize=4))
    c = sum((r["c"] for r in done), Counter())
    print(f"\nReal pharmacy bills ({split}): {len(done)} bills, {len({r['layout'] for r in done})} different column layouts, {c['lines']} labelled lines, "
          f"{c['line not read']} of them not read\n\n| Value | judged | wrong from plain Patram | **accepted silently** | share accepted |\n|---|---|---|---|---|")
    for kind in ("quantity", "amount"):
        n, acc = c[kind, "read", True] + c[kind, "read", False], c[kind, "accept", True] + c[kind, "accept", False]
        print(f"| {kind} | {n} | {c[kind, 'read', False]} | **{c[kind, 'accept', False]}** | {f'{acc / n:.0%}' if n else '-'} |")
    print(f"\nSums found on {c['bills with a sum']} of {len(done)} bills. Amount to pay read on {c['total read']}, confirmed on {c['total confirmed']}. Bills accept / review / abstain: "
          + " / ".join(str(c["pages", k]) for k in ("accept", "review", "abstain")))
    faulty = [r for r in done if r["paper"]]
    print(f"Bills that do not add up in both readings, to be checked by eye: {len(faulty)}")
    for r in done if verbose else []:
        for x in r["silent"]:
            print("silent:", *x, sep=" | ")
        for p in r["paper"]:
            print("paper:", r["id"], p["why"])
        if not r["rules"]:
            print("no sum found:", r["id"], r["layout"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test", choices=SPLITS)
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    print_table(a.split, a.v)
