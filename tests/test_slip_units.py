"""Mandi slips in other units, with bag counts, and with numbers of the wrong size: made-up readings, thousands of them. No GPU, no model answers.

    python tests/test_slip_units.py
"""
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.planted import one_digit  # noqa: E402
from patram_trust.translate import to_hindi  # noqa: E402
from patram_trust.slip import BAGS, NUMBERS, decide_slip, from_json, from_text, limits, unit  # noqa: E402

QUINTAL, KG = ["क्विंटल", "quintal", "किवंटल", "qtl"], ["किलो", "kg", "किग्रा"]


def slip(rng):
    """What is true, in kg and rupees per quintal."""
    count, each = rng.randint(4, 90), rng.choice([40, 50, 60, 100])
    gross, tare, rate = count * each, count * rng.choice([0.5, 1]), rng.randrange(1800, 9000, 25)
    amount = round((gross - tare) * rate / 100)
    cut = [("तुलाई", rng.randint(40, 200)), ("मजदूरी", rng.randint(40, 200))]
    return {"gross_weight_kg": gross, "bag_weight_kg": tare, "net_weight_kg": gross - tare, "rate_per_quintal": rate, "amount": amount,
            "deductions_total": sum(x for _, x in cut), "amount_paid": amount - sum(x for _, x in cut), "bag_count": count, "kg_per_bag": each}, cut


def printed(t, cut, weights, rate, rng, converted=False, change=None, word=None):
    """(answers, page text) as Patram would give them. `weights`: factor of the unit on the slip; `rate`: 1 per quintal, 100 per kg, 5 per 20 kg.
    `converted`: the JSON answer already has kg. `change`: {field: factor or value} misread in the JSON answers. `word`: another unit in the page text than on the paper."""
    p = {k: t[k] / (weights if "weight" in k else rate if k == "rate_per_quintal" else 1) for k in NUMBERS}
    name = word or (rng.choice(QUINTAL) if weights == 100 else rng.choice(KG))
    per = {1: "प्रति क्विंटल", 100: "प्रति किलो", 5: "प्रति 20 किलो"}[rate]
    page = (f"मंडी पर्ची नं. 71 दिनांक 12/11/2026\n{t['bag_count']} बोरी x {t['kg_per_bag']} किलो\nकुल वजन: {p['gross_weight_kg']:.10g} {name}\nबोरी वजन: {p['bag_weight_kg']:.10g} {name}\n"
            f"शुद्ध वजन: {p['net_weight_kg']:.10g} {name}\nभाव: {p['rate_per_quintal']:.10g} रु. {per}\nरकम: {p['amount']}\n" + ", ".join(f"{n} {x}" for n, x in cut) + f"\nभुगतान: {p['amount_paid']}")
    a = {k: (t[k] if converted else p[k]) for k in NUMBERS if k != "deductions_total"} | {"deductions": [{"name": n, "amount": x} for n, x in cut], "slip_number": "71", "date": "12/11/2026"}
    a |= change or {}
    return {"slip": json.dumps(a), "slip_copy": json.dumps(a)}, page


def wrong(d, t):
    """Accepted values that are wrong."""
    return [k for k, f in d["fields"].items() if k in t and f["decision"] == "accept" and abs(f["value"] - t[k]) > 0.01]


def main() -> None:
    assert [unit(w) for w in ("क्विंटल", "किवंटल", "qtl", "किलो", "kg", "टन", "रु", "x", "गेहूँ")] == [100, 100, 100, 1, 1, 1000, None, None, None]
    t = from_text("कुल वजन 18 क्विंटल 60 किलो\nबोरी वजन 60 किलो\nबोरी: 37\nभाव 48 रु. प्रति किलो")
    assert (t["gross_weight_kg"], t["bag_weight_kg"], t["bag_count"], t["units"]) == (18.6, 60, 37, {"gross_weight_kg": 100, "rate_per_quintal": 100}), t

    t = from_text("दिनांक 12/11/2026\n| कुल वजन | 18.60 | क्विंटल |\nRate 2450/quintal\nAmount 44664/-")
    assert (t["gross_weight_kg"], t["rate_per_quintal"], t["amount"], t["units"]) == (18.6, 2450, 44664, {"gross_weight_kg": 100}), t

    # Every unit, right readings: everything is accepted, in kg and rupees per quintal.
    rng, n = random.Random(7), 0
    for _ in range(400):
        t, cut = slip(rng)
        for weights, rate, converted in ((1, 1, False), (100, 1, False), (100, 1, True), (1000, 1, False), (1, 100, False), (1, 5, False)):
            d = decide_slip(*printed(t, cut, weights, rate, rng, converted, word="टन" if weights == 1000 else None))
            assert not wrong(d, t) and all(d["fields"][k]["decision"] == "accept" for k in (*NUMBERS, *BAGS)), (t, weights, rate, converted, d)
            n += 1

    # One digit misread in both JSON answers, or the unit itself misread in the page text: nothing wrong may be accepted.
    seen = Counter()
    for _ in range(1500):
        t, cut = slip(rng)
        weights, rate = rng.choice(((1, 1), (100, 1), (1, 100), (1, 5)))
        k = rng.choice([x for x in NUMBERS if x != "deductions_total"])
        right = t[k] / (weights if "weight" in k else rate if k == "rate_per_quintal" else 1)
        d = decide_slip(*printed(t, cut, weights, rate, rng, change={k: float(one_digit(f"{right:.10g}", rng))}))
        bad = wrong(d, t)
        seen["digit", "silent" if bad else "held or corrected"] += 1
        assert not bad, (t, weights, rate, k, right, bad, d)
        other = decide_slip(*printed(t, cut, 100, 1, rng, word="किलो"))          # quintals on the paper, read as kg
        bad = [k for k in wrong(other, t) if "weight" in k]
        seen["unit", "silent" if bad else "held or corrected"] += 1
        assert not bad, other
        assert all(to_hindi(f["why"]) for x in (d, other) for f in x["fields"].values() if f["why"]), "every reason has a Hindi one"
        assert "quintals" in other["fields"]["net_weight_kg"]["why"] and other["fields"]["net_weight_kg"]["decision"] == "review", other
    print("misread on purpose:", {" ".join(k): v for k, v in seen.items()})

    # The limits say nothing about the 17 real and synthetic slips, and stop numbers of the wrong size.
    from test_slip import KEY
    for line in open(ROOT / "data/slips/set/labels.jsonl", encoding="utf-8"):
        r = json.loads(line)
        paper = {k: r["on_paper"][s] for k, s in KEY.items()} | {"deductions_total": sum(r["on_paper"]["charges"].values())}
        odd = limits(paper)
        assert not odd or r["id"].startswith("real_03") or paper["net_weight_kg"] > paper["gross_weight_kg"], (r["id"], odd)
    base = from_json({"gross_weight_kg": 1000, "bag_weight_kg": 20, "net_weight_kg": 980, "rate_per_quintal": 2500, "amount": 24500, "deductions": [{"amount": 100}], "amount_paid": 24400})
    assert not limits(base | {"bag_count": 20, "kg_per_bag": 50})
    for change, field in (({"bag_weight_kg": 500}, "bag_weight_kg"), ({"rate_per_quintal": 25}, "rate_per_quintal"), ({"deductions_total": 9000}, "deductions_total"), ({"amount_paid": 30000}, "amount_paid"),
                          ({"bag_count": 2}, "bag_count"), ({"bag_count": 900}, "bag_count"), ({"net_weight_kg": 1200}, "net_weight_kg"), ({"kg_per_bag": 500}, "kg_per_bag")):
        odd = limits(base | {"bag_count": 20, "kg_per_bag": 50} | change)
        assert field in odd and all(map(to_hindi, odd.values())), (change, field)
    print(f"{n} readings in 6 combinations of units: all accepted, all right\nok")


if __name__ == "__main__":
    main()
