"""What does remembering suppliers save, and does it ever confirm something wrong?

    python scripts/score_memory.py

Stress pages: 20 synthetic suppliers whose bills come again and again, damaged in different ways. A person finishes the first bill of each; that is all the memory
knows, besides 100 suppliers it does not need. New invoices: 100 suppliers that never come twice, each judged with a memory of the other 99.
Every rule here was written after these pages were known, so this is a check of the idea and not a first score.
Real pharmacy bills: counts only, their answers are not published and the GSTINs are not in the public labels.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.decide import decide  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from patram_trust.memory import learn, plain_code, recall, seen_before  # noqa: E402
from scripts.score_enlarged import unread_invoices  # noqa: E402

FIELDS = [f"{who}_{what}" for who in ("seller", "buyer") for what in ("gstin", "name")]


def as_rows(fields: dict) -> list[dict]:
    return [{"key": k, "field": k, "value": f["value"], "read": f["read"], "why": f["why"], "by": "checks" if f["decision"] == "accept" else None} for k, f in fields.items()]


def printed(gold: dict) -> list[dict]:
    return [{"key": k, "value": v} for k, v in gold.items() if k != "line_items"]


def stress() -> list[tuple[str, list[dict], dict]]:
    out = []
    for run, data in (("day5/stress", "stress"), ("day5/stress_fresh", "stress_fresh")):
        folder = ROOT / "outputs" / run
        text, again = {r["id"]: r["text"] for r in read_jsonl(folder / "markdown_raw.jsonl")}, {}
        for r in read_jsonl(folder / "reread_raw.jsonl"):
            again.setdefault(r["id"], []).append(r)
        for r in read_jsonl(folder / "extract_raw.jsonl"):
            if r["id"].startswith("seen_"):          # stress pages read once more after straightening
                continue
            label = json.loads((ROOT / "data" / data / f"labels/{r['id'].removeprefix('fresh_')}.json").read_text(encoding="utf-8"))
            d = decide({**r, "pred": parse_json_answer(r["text"])}, text.get(r["id"]), again.get(r["id"], []))
            out.append((r["id"], as_rows(d["fields"]) if d["page"] != "abstain" else [], label["ground_truth"]))
    return sorted(out, key=lambda x: x[0])


def count(c: Counter, before: list[dict], after: list[dict], gold: dict) -> None:
    same = lambda k, v: plain_code(v) == plain_code(gold.get(k))  # noqa: E731
    was = {r["key"]: r for r in before}
    for r in after:
        k = r["key"]
        if k not in FIELDS:
            continue
        open_before, kind = was[k]["by"] is None, k.split("_")[1]
        c[kind, "held before"] += open_before
        if r["by"] == "memory":
            c[kind, "confirmed", same(k, r["value"])] += 1
        elif r["by"] is None and "known" in r:
            c[kind, "offered" if open_before else "asked again", same(k, r["known"])] += 1
            c[kind, "accepted wrongly before, now asked"] += not open_before and not same(k, was[k]["value"])


def show(title: str, c: Counter, pages: int) -> None:
    print(f"\n{title}, {pages} pages\n\n| | held before | confirmed by memory | of these wrong | known one offered | of these not what is printed | accepted before, now asked | of these had been wrong |\n|---|---|---|---|---|---|---|---|")
    for kind, name in (("gstin", "GSTIN"), ("name", "name")):
        both = lambda what: c[kind, what, True] + c[kind, what, False]  # noqa: E731
        print(f"| {name} | {c[kind, 'held before']} | {both('confirmed')} | {c[kind, 'confirmed', False]} | {both('offered')} | {c[kind, 'offered', False]} | {both('asked again')} | {c[kind, 'accepted wrongly before, now asked']} |")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    from scripts.saved import unpack
    unpack()
    new = [(pid, as_rows(decide(rec, text, again, look)["fields"]), lab["ground_truth"]) for pid, rec, text, again, look, lab, _ in unread_invoices()]
    others = {}
    for pid, _, gold in new:
        others = learn(others, printed(gold), pid, True)

    c, n, memory, seen, twice = Counter(), 0, others, set(), Counter()
    for pid, rows, gold in stress():
        who = plain_code(gold["seller_name"])
        if who in seen and rows:
            n += 1
            count(c, rows, recall(rows, memory), gold)
        elif who not in seen:
            seen.add(who)
            memory = learn(memory, printed(gold), pid, True)
    show(f"The same {len(seen)} suppliers again and again", c, n)

    c = Counter()
    for pid, rows, gold in new:
        rest = {"parties": [p for p in others["parties"] if p["gstin"] not in (gold["seller_gstin"], gold["buyer_gstin"])]}
        count(c, rows, recall(rows, rest), gold)
    show("Suppliers that never came before", c, len(new))

    # The same invoice as another photo: is it noticed? Asked with what our checks and Patram gave, before a person has looked.
    bills, first = others["bills"], {}
    for pid, rows, gold in stress():
        key = plain_code(gold["seller_gstin"]), plain_code(gold["invoice_number"])
        if key in first and rows:
            twice["pages"] += 1
            twice["noticed as read"] += bool(seen_before(rows, pid, bills))
            twice["noticed once the values are right"] += bool(seen_before(printed(gold), pid, bills))
        elif key not in first:
            first[key] = pid
            bills = learn({"bills": bills}, printed(gold), pid, True)["bills"]
    wrong = sum(bool(seen_before(printed(gold), "x" + pid, [b for b in others["bills"] if b["ticket"] != pid])) for pid, _, gold in new)
    print(f"\nThe same invoice a second time: {twice['noticed once the values are right']} of {twice['pages']} noticed once the marked values are settled "
          f"({twice['noticed as read']} from the raw reading). Different invoices called a repeat: {wrong} of {len(new)}")

    if (ROOT / "outputs/day5/bills_dev/table_raw.jsonl").exists():
        from patram_trust.ledger import decide_ledger
        from scripts.score_bills import load
        c, memory = Counter(), {}
        for x, table, head, page in (b for part in ("dev", "test") for b in load(part)):
            rows = as_rows(decide_ledger(table, head, page)["head"])
            after = {r["key"]: r for r in recall(rows, memory)}
            r = after["seller_gstin"]
            c["bills"] += 1
            c["held"] += next(x for x in rows if x["key"] == "seller_gstin")["by"] is None
            c["confirmed"] += r["by"] == "memory"
            c["offered"] += r["by"] is None and "known" in r
            c["asked again"] += r["by"] is None and next(x for x in rows if x["key"] == "seller_gstin")["by"] is not None
            memory = learn(memory, [r for r in rows if not (r["key"].endswith("gstin") and r["by"] is None)], str(x["id"]), True)
        print(f"\nReal pharmacy bills, {c['bills']}: seller GSTIN held on {c['held']}; confirmed by memory {c['confirmed']}, known one offered {c['offered']}, accepted but asked again {c['asked again']}. "
              "The memory learned only GSTINs our checks had accepted; what a person would have typed on the other bills is not in it.")


if __name__ == "__main__":
    main()
