"""Score Patram and the checks for unfamiliar bills on two public benchmarks, CORD v2 and SROIE.

    python scripts/score_receipts.py --split design -v     # the receipts the checks were designed on
    python scripts/score_receipts.py                       # the test receipts (also printed by scripts/evaluate.py)

Only what the answer key labels is judged. A value Patram gives for a field the key leaves out is counted apart, because the
key is not complete. Items are matched in order by name and amount; an item that matches nothing counts as wrong values,
unless it is one of the extras (toppings, sizes) the key files under another item. SROIE labels no items.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import HEAD as TOP  # noqa: E402
from patram_trust.bill import ITEM, TOTALS, _text, dates, decide_bill, flat, number, plain  # noqa: E402
from patram_trust.signals import token_probs  # noqa: E402
from scripts.evaluate import count_page  # noqa: E402
from scripts.score_stress import HEAD, line  # noqa: E402

RUN = "outputs/day5/"
SPLITS = {"design": [("cord", "validation"), ("sroie", "train")], "test": [("cord", "test"), ("sroie", "test")]}
TITLES = {"cord": "CORD v2, Indonesia", "sroie": "SROIE, Malaysia"}
SROIE = {"company": "seller_name", "address": "seller_address", "date": "date", "total": "total"}
KEYS = {"subtotal": ("sub_total", "subtotal_price"), "discount": ("sub_total", "discount_price"), "tax": ("sub_total", "tax_price"),
        "service_charge": ("sub_total", "service_price"), "total": ("total", "total_price"), "cash_paid": ("total", "cashprice"),
        "card_paid": ("total", "creditcardprice"), "change": ("total", "changeprice")}


def one(v):
    """A label printed on two lines comes as a list."""
    return " ".join(map(str, v)) if isinstance(v, list) else v


def as_list(v) -> list:
    return [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, dict)]


def truth(t: dict) -> tuple[dict, list[dict] | None, list[dict]]:
    """(single values, items or None if the key labels none, extras filed under an item) of an answer key."""
    if "company" in t:
        return {SROIE[k]: v or None for k, v in t.items()}, None, []
    part = lambda k: (as_list(t.get(k)) or [{}])[0]  # noqa: E731
    row = lambda m: {"name": one(m.get("nm")), "quantity": one(m.get("cnt")), "unit_price": one(m.get("unitprice")), "amount": one(m.get("price"))}  # noqa: E731
    menu = as_list(t.get("menu"))
    return ({k: one(part(a).get(b)) for k, (a, b) in KEYS.items()}, [row(m) for m in menu], [row(s) for m in menu for s in as_list(m.get("sub"))])


def same(field: str, got, gold) -> bool:
    if field == "name":
        return _text(got) == _text(gold)
    if field == "date":
        return bool(dates(gold)) and dates(got)[:1] == dates(gold)[:1] or plain(got) == plain(gold)
    if field in TOP:
        return plain(got) == plain(gold)
    a, b = number(got), number(gold)
    return a is not None and b is not None and abs(abs(a) - abs(b)) < 0.001


def alike(got: dict, gold: dict) -> float:
    name = SequenceMatcher(None, _text(got.get("name") or ""), _text(gold["name"] or "")).ratio()
    return name + (0.6 if same("amount", got.get("amount"), gold["amount"]) else 0.0)


def match(got: list[dict], gold: list[dict]) -> dict[int, int]:
    """{index in the answer: index in the key}, keeping the order, with the greatest total likeness."""
    best = [[(0.0, ())] * (len(gold) + 1) for _ in range(len(got) + 1)]
    for i in range(1, len(got) + 1):
        for j in range(1, len(gold) + 1):
            s = alike(got[i - 1], gold[j - 1])
            take = (best[i - 1][j - 1][0] + s, best[i - 1][j - 1][1] + ((i - 1, j - 1),)) if s >= 0.6 else (-1.0, ())
            best[i][j] = max(best[i - 1][j], best[i][j - 1], take, key=lambda x: x[0])
    return dict(best[-1][-1][1])


def rows_of(answer: dict | None, key: dict) -> tuple[dict, int]:
    """({field: (truth, right | wrong | blank)}, number of values the key says nothing about)"""
    totals, items, subs = truth(key)
    f = flat(answer)
    n = len({k.split(".")[1] for k in f if k.startswith("items.")})
    got = [{k: f[f"items.{i}.{k}"] for k in ITEM} for i in range(n)]
    pairs, rows, unknown = match(got, items or []), {}, 0

    def judge(name, kind, g, t):
        nonlocal unknown
        if t is None:
            unknown += g is not None
        else:
            rows[name] = (t, "blank" if g is None else "right" if same(kind, g, t) else "wrong")
    for k in TOP + TOTALS:
        judge(k, k, f[k], totals.get(k))
    if items is None:
        return rows, unknown + sum(v is not None for g in got for v in g.values())
    for i, g in enumerate(got):
        if i in pairs:
            for k in ITEM:
                judge(f"items.{i}.{k}", k, g[k], items[pairs[i]][k])
        elif any(alike(g, s) >= 0.6 for s in subs):
            unknown += sum(v is not None for v in g.values())
        else:
            rows |= {f"items.{i}.{k}": (None, "wrong") for k in ITEM if g[k] is not None}
    for j in set(range(len(items))) - set(pairs.values()):
        rows |= {f"missed.{j}.{k}": (items[j][k], "blank") for k in ITEM if items[j][k] is not None}
    return rows, unknown


def score(records: list[dict], pages: dict[str, str], keys: dict[str, dict]) -> dict:
    c, verdicts, silent, unknown = Counter(), Counter(), [], 0
    for rec in records:
        rows, extra = rows_of(rec["pred"], keys[rec["id"]])
        d = decide_bill(rec["pred"], pages.get(rec["id"]), token_probs(rec) if rec.get("tokens") else None)
        verdicts[d["page"]] += 1
        unknown += extra
        silent += count_page(c, rec["id"], rows, lambda k, v: rows[k][0] is not None and same(k.split(".")[-1], v, rows[k][0]), d)
    return {"c": c, "pages": verdicts, "silent": silent, "unknown": unknown}


def load(name: str, split: str) -> tuple[list[dict], dict, dict]:
    from patram_trust.extract import parse_json_answer
    run = ROOT / f"{RUN}{name}_{split}"
    records = [{"id": r["id"], "pred": parse_json_answer(r["text"]), **{k: r[k] for k in ("tokens", "logprobs", "truncated")}}
               for r in read_jsonl(run / "bill_raw.jsonl")]
    return records, {r["id"]: r["text"] for r in read_jsonl(run / "markdown_raw.jsonl")}, \
        {r["id"]: r["truth"] for r in read_jsonl(ROOT / f"data/{name}/{split}.jsonl")}


def by_field(records: list[dict], pages: dict, keys: dict) -> dict[str, Counter]:
    """{field: right | wrong | blank from plain Patram, and accepted silently wrong} over all pages."""
    out: dict[str, Counter] = {}
    for rec in records:
        rows, _ = rows_of(rec["pred"], keys[rec["id"]])
        d = decide_bill(rec["pred"], pages.get(rec["id"]), token_probs(rec) if rec.get("tokens") else None)
        for k, (gold, verdict) in rows.items():
            kind, got = k.split(".")[-1], d["fields"].get(k)
            c = out.setdefault(kind, Counter())
            c[verdict] += 1
            if got and got["decision"] == "accept" and d["page"] != "abstain":
                c["accepted"] += 1
                wrong = gold is None or not same(kind, got["value"], gold)
                c["silent"] += wrong
                c["cut"] += wrong and cut_elsewhere(kind, got["value"], gold, keys[rec["id"]])
    return out


def cut_elsewhere(kind: str, got, gold, key: dict) -> bool:
    """The right words, but more or fewer of them than in the key: '1Prs Sop Sui Jiao' for 'Sop Sui Jiao', or a name printed
    on two lines returned as two items. Still counted as wrong; shown apart because nothing was misread."""
    if kind != "name" and kind not in ("seller_name", "seller_address"):
        return False
    golds = [gold] if gold is not None else [g["name"] for g in (truth(key)[1] or []) + truth(key)[2]]
    return any(plain(got) in plain(g) or plain(g) in plain(got) for g in golds if g and plain(got))


def print_table(split: str = "test", verbose: bool = False) -> None:
    done = [(n, s) for n, s in SPLITS[split] if (ROOT / f"{RUN}{n}_{s}/bill_raw.jsonl").exists()]
    if not done:
        print(f"\nUnfamiliar bills, public receipts ({split}): not read yet")
        return
    print("\nUnfamiliar bills: two public benchmarks, checked by the shared core alone\n\n| Benchmark | " + HEAD)
    data = {x: load(*x) for x in done}
    scored = {x: score(*d) for x, d in data.items()}
    for (n, s), r in scored.items():
        print(line(f"{TITLES[n]} ({s})", r["c"], r["pages"]))
    print("\n| Benchmark, field | values | right from plain Patram | accepted | accepted silently wrong | of those, right words cut elsewhere |\n|---|---|---|---|---|---|")
    for (n, _), d in data.items():
        for k, c in by_field(*d).items():
            print(f"| {n.upper()}, {k} | {c['right'] + c['wrong'] + c['blank']} | {c['right']} | {c['accepted']} | {c['silent']} | {c['cut']} |")
    for (n, _), r in scored.items():
        print(f"\n{n.upper()}: {r['c']['plain blank']} values left blank by Patram; {r['unknown']} values the answer key says nothing about (not judged).")
        for x in r["silent"] if verbose else []:
            print("silent:", *x, sep=" | ")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test", choices=SPLITS)
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    print_table(a.split, a.v)
