"""Slip rules on perfect and on spoiled readings of the 17 slips. Needs data/slips/set; no GPU, no model answers."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.slip import NUMBERS, decide_slip, from_text  # noqa: E402

KEY = {"gross_weight_kg": "gross_kg", "bag_weight_kg": "bags_kg", "net_weight_kg": "net_kg", "rate_per_quintal": "rate_per_quintal",
       "amount": "amount", "amount_paid": "paid"}
NAME = {"weighing": "तुलाई", "labour": "मजदूरी", "commission": "आढ़त", "charity": "धर्मादा"}
HI = str.maketrans("0123456789", "०१२३४५६७८९")


def readings(p, digits, change=None, both=False):
    v = {k: p[s] for k, s in KEY.items()}
    page = "\n".join(f"{w}: {v[k]} किलो" for k, w in (("gross_weight_kg", "कुल वजन"), ("bag_weight_kg", "बोरी वजन"),
                                                       ("net_weight_kg", "शुद्ध वजन")) if v[k] is not None)
    page += (f"\nभाव: {v['rate_per_quintal']} रु. प्रति क्विंटल" if v["rate_per_quintal"] else "") + f"\nरकम: {v['amount']}\n"
    page += ", ".join(f"{NAME[c]} {x}" for c, x in p["charges"].items()) + f"\nभुगतान: {v['amount_paid']}\nपर्ची नं. {p['slip_no']} {p['date']}"
    a = v | {"deductions": [{"name": c, "amount": x} for c, x in p["charges"].items()], "slip_number": p["slip_no"], "date": p["date"]}
    b = a | (change or {})
    text = json.dumps(b), json.dumps(b if both else a)
    return {"slip": text[0], "slip_copy": text[1]}, page.translate(HI) if digits == "devanagari" else page


n = 0
for line in open(ROOT / "data/slips/set/labels.jsonl", encoding="utf-8"):
    r = json.loads(line)
    p = r["on_paper"]
    good = {k: p[s] for k, s in KEY.items()} | {"deductions_total": sum(p["charges"].values())}
    ans, page = readings(p, r["digits"])
    t = from_text(page)
    assert all(t[k] == good[k] for k in NUMBERS), (r["id"], t, good)
    d = decide_slip(ans, page)
    fair = all(p.get(s) == r["sums_give"].get(s, p.get(s)) for s in KEY.values()) and "rate_missing" not in r["note"]
    broken = [k for k, f in d["fields"].items() if "paper does not add up" in f["why"]]
    consistent = all(d["sums"].values())
    assert consistent == (not broken), (r["id"], d)
    if len(d["sums"]) == 3 and consistent:
        assert all(d["fields"][k]["decision"] == "accept" for k in NUMBERS), (r["id"], d)
        n += 1
        if r["digits"] == "latin":   # one misread number in one reading is corrected; in both JSON readings too
            for k in KEY:
                for both in (False, True):
                    bad = decide_slip(*readings(p, "latin", {k: good[k] + 70}, both))["fields"][k]
                    assert bad["decision"] == "accept" and bad["value"] == good[k] and bad["read"] != good[k], (r["id"], k, bad)
print("ok:", n, "slips add up and are accepted; the others are blamed on the paper")
