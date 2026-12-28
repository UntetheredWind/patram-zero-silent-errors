"""The checks for unfamiliar bills, on the answer keys of 100 CORD validation and 60 SROIE training receipts. No GPU.

    python tests/test_bill.py

A flawless reader must score no errors. Then one digit of one number is misread per receipt: in the first answer only, and
in both readings alike, which is the hard case.
"""
from __future__ import annotations

import copy
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import _text, dates, decide_bill, flat, number, plain, sums  # noqa: E402
from scripts.score_receipts import SROIE, rows_of, same, score, truth  # noqa: E402


def reading(key: dict) -> dict:
    totals, items, _ = truth(key)
    return {"line_items": items, **totals}


def text(answer: dict) -> str:
    out = ["| " + " | ".join(str(v) for v in it.values() if v is not None) + " |" for it in answer["line_items"]]
    return "\n".join(out + [f"{k}: {v}" for k, v in answer.items() if k != "line_items" and v is not None])


def misread(answer: dict, rng: random.Random) -> tuple[dict, str]:
    """One digit of one number changed."""
    bad = copy.deepcopy(answer)
    spots = [(None, k) for k, v in bad.items() if k != "line_items" and number(v)]
    spots += [(i, k) for i, it in enumerate(bad["line_items"]) for k in ("quantity", "unit_price", "amount") if number(it[k])]
    i, k = rng.choice(spots)
    box = bad if i is None else bad["line_items"][i]
    s = str(box[k])
    j = rng.choice([n for n, ch in enumerate(s) if ch.isdigit()])
    box[k] = s[:j] + rng.choice([d for d in "0123456789" if d != s[j]]) + s[j + 1:]
    return bad, k if i is None else f"items.{i}.{k}"


def sroie() -> None:
    """The key's own transcript of each receipt stands in for the second reading."""
    rows = read_jsonl(ROOT / "data/sroie/train.jsonl")
    perfect = {r["id"]: {**{new: r["truth"][old] for old, new in SROIE.items()}, "line_items": []} for r in rows}
    r = score([{"id": i, "pred": a} for i, a in perfect.items()], {r["id"]: "\n".join(r["words"]) for r in rows}, {r["id"]: r["truth"] for r in rows})
    assert not r["c"]["plain wrong"] and not r["silent"], (r["c"], r["silent"][:5])
    print(f"SROIE, flawless reader: no errors, {r['c']['accept', True]} of {r['c']['plain right']} values accepted")
    got = Counter()
    for i, row in enumerate(rows):
        rng, k = random.Random(i), ("seller_name", "seller_address", "date")[i % 3]
        v = perfect[row["id"]][k]
        j = rng.choice([n for n, ch in enumerate(v) if ch.isalnum()])
        bad = v[:j] + rng.choice([c for c in ("0123456789" if v[j].isdigit() else "ABCDEFGHIJKLMNOPQRSTUVWXYZ") if c != v[j]]) + v[j + 1:]
        got[k, decide_bill(perfect[row["id"]] | {k: bad}, "\n".join(row["words"]))["fields"][k]["decision"]] += 1
    assert not any(d == "accept" for _, d in got), got
    print("SROIE, one character misread in the first answer:", dict(got))


def main() -> None:
    for shown, value in {"16,500": 16500, "23.000": 23000, "@6500": 6500, "1.00": 1, "1,234.50": 1234.5, "4.00xITEMs": 4, ":9,000": 9000,
                         "-9,545": -9545, "Rp 1.234.000": 1234000, "3X": 3, "50 000": 50000, "abc": None}.items():
        assert number(shown) == value, (shown, number(shown))
    for shown, value in {"25/12/2018": (2018, 25, 12), "02 JAN 18 10:22": (2018, 2, 1), "2018-03-18": (2018, 3, 18), "Jun 5, 2017": (2017, 5, 6),
                         "12.50 13.20 14.10": None, "03-8076 1234": None}.items():
        assert dates(shown) == ([value] if value else []), (shown, dates(shown))
    sroie()
    keys = {r["id"]: r["truth"] for r in read_jsonl(ROOT / "data/cord/validation.jsonl")}
    perfect = {i: reading(k) for i, k in keys.items()}
    r = score([{"id": i, "pred": a} for i, a in perfect.items()], {i: text(a) for i, a in perfect.items()}, keys)
    c = r["c"]
    assert not c["plain wrong"] and not c["plain blank"] and not r["silent"], (c, r["silent"][:5])
    print(f"flawless reader: no errors, {c['accept', True]} of {c['plain right']} values accepted, pages {dict(r['pages'])}")
    for both in (False, True):
        got = Counter()
        for seed in range(10):
            for i, a in perfect.items():
                rng = random.Random(f"{seed}{i}")
                bad, k = misread(a, rng)
                gold = flat(a)[k]
                if same(k.split(".")[-1], flat(bad)[k], gold):
                    continue
                d = decide_bill(bad, text(bad if both else a))["fields"][k]
                right = same(k.split(".")[-1], d["value"], gold)
                if both and k.endswith("quantity") and d["value"] == d["read"] and not right:
                    got["quantity, no sum can tell: " + d["decision"]] += 1     # counted apart: only a printed price could tell
                    continue
                got["held back" if d["decision"] != "accept" else "repaired" if right else "MISSED"] += 1
                got["wrong repairs"] += d["value"] != d["read"] and not right
        print("one digit misread", "in both readings:" if both else "in the first answer:", dict(got))
        assert got["MISSED"] <= 0.02 * sum(got.values()) and got["wrong repairs"] <= 2, got
    # Read once: sums still catch a misread number, and what no sum contains needs a token probability.
    got = Counter()
    sure = {k: {"min": 0.99} for i in range(60) for k in ("total", "seller_name", f"items.{i}.name", f"items.{i}.quantity")}
    for seed in range(5):
        for i, a in perfect.items():
            bad, k = misread(a, random.Random(f"{seed}{i}"))
            if not same(k.split(".")[-1], flat(bad)[k], flat(a)[k]):
                d, proven = decide_bill(bad, None, sure)["fields"][k], any(s["holds"] and k in s["fields"] for s in sums(flat(a)))
                got[("in a sum" if proven else "in no sum") + ": " + d["decision"]] += 1
                got["corrected"] += d["value"] != d["read"]
    print("one digit misread, read once:", dict(got))
    assert got["in a sum: accept"] <= 0.02 * got["in a sum: review"] and not got["corrected"], got
    blind = decide_bill(perfect[next(iter(perfect))], None)["fields"]
    assert all(f["decision"] != "accept" for k, f in blind.items() if k.endswith("name")), "read once and no probability: nothing speaks for a name"
    assert rows_of(None, next(iter(keys.values())))[0]


def vowel_signs() -> None:
    assert plain("मुंगफली") != plain("मूंगफली") and _text("मूंगफली, 5 kg") == "मूंगफली 5 kg"
    assert plain("SDN.BHD.") == plain("sdn bhd") and plain("A_b, 1") == "ab1" and _text("Tea <br> 2") == "tea 2"
    demo = json.loads((ROOT / "docs/demo/examples.json").read_text(encoding="utf-8"))
    assert next(x for x in demo if x["id"] == "real_06")["misread"] == {"net_weight_kg": 1300, "trader_name": "नर्मदा ट्रेडिंग", "farmer_name": "गोपाल शर्मा"}, "the demo must not call this slip read rightly"


if __name__ == "__main__":
    vowel_signs()
    main()
