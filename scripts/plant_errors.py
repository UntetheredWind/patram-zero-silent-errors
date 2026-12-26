"""Plant random reading errors in perfect answers and measure the checks. CPU only, well under a minute.

    python scripts/plant_errors.py --data data/synth_clean --out outputs/day3/planted.json

Day 2 has 15 pages with failing totals, too few to trust a locator. Here every page gets one or two misread numbers
(digit changed, dropped, doubled or two swapped) in random fields. The second reading is taken as perfect, or as
repeating the same mistake, which is the hard case: Patram repeated 37 of 61 GSTIN misreads. No token probabilities are
simulated, so this tests the arithmetic alone. For GSTINs it counts how often a random misread still passes as valid.
"""
from __future__ import annotations

import argparse
import copy
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from patram_trust.checks import check_page  # noqa: E402
from patram_trust.gst import is_valid_gstin  # noqa: E402
from patram_trust.repair import plausible  # noqa: E402
from patram_trust.score import normalise  # noqa: E402
from patram_trust.signals import NUMERIC, fields_of  # noqa: E402
from test_signals import perfect  # noqa: E402


def misread(s: str, rng: random.Random, alphabet: str) -> str:
    i = rng.randrange(len(s))
    while s[i] not in alphabet:
        i = rng.randrange(len(s))
    kind = rng.choice(["change", "change", "drop", "double", "swap"])
    if kind == "change":
        return s[:i] + rng.choice([c for c in alphabet if c != s[i]]) + s[i + 1:]
    if kind == "drop":
        return s[:i] + s[i + 1:]
    if kind == "double":
        return s[:i] + s[i] + s[i:]
    return s[:i] + s[i + 1:i + 2] + s[i] + s[i + 2:]


def put(pred: dict, field: str, value):
    if field.startswith("items."):
        _, i, k = field.split(".")
        pred["line_items"][int(i)][k] = value
    else:
        pred[field] = value


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/synth_clean")
    ap.add_argument("--out", default="outputs/day3/planted.json")
    ap.add_argument("--rounds", type=int, default=5)
    a = ap.parse_args()
    labels = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / a.data / "labels").glob("*.json"))]
    result = {}
    for n_err in (1, 2):
        for second in ("perfect", "same mistake"):
            c, rng = Counter(), random.Random(3)
            for label in labels * a.rounds:
                pred, md = perfect(label)
                pred = copy.deepcopy(pred)
                fields = [k for k, v in fields_of(pred).items() if k.split(".")[-1] in NUMERIC and v]
                planted = {}
                for k in rng.sample(fields, n_err):
                    old = fields_of(pred)[k]
                    text = f"{old:.2f}" if k.split(".")[-1] not in ("quantity", "gst_rate") else f"{old:g}"
                    try:
                        new = float(misread(text, rng, "0123456789"))
                    except ValueError:
                        continue
                    if abs(new - old) >= 0.005:
                        planted[k] = old
                        put(pred, k, new)
                if not planted:
                    continue
                if second == "same mistake":
                    truth = copy.deepcopy(label["ground_truth"])
                    for k in planted:
                        put(truth, k, fields_of(pred)[k])
                    md = perfect(label | {"ground_truth": truth})[1]
                c["pages"] += 1
                got = check_page({"pred": pred}, md)
                for k, old in planted.items():
                    g = got[k]
                    right = normalise(k.split(".")[-1], g["value"])
                    c["wrong values"] += 1
                    c[{"ok": "missed", "suspect": "flagged"}.get(g["status"], "repaired right" if abs(right - old) < 0.005 else "REPAIRED WRONG")] += 1
                rest = [k for k in got if k not in planted and k.split(".")[-1] in NUMERIC]
                c["right values"] += len(rest)
                c["right values flagged"] += sum(got[k]["status"] != "ok" for k in rest)
                c["right values changed"] += sum(got[k]["status"] == "repaired" for k in rest)
            result[f"numbers, {n_err} wrong per page, second reading {second}"] = dict(c)
    c, rng = Counter(), random.Random(4)
    for label in labels * a.rounds * 10:
        g = label["ground_truth"]["seller_gstin"]
        bad = misread(g, rng, "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        if bad != g:
            c["misread GSTINs"] += 1
            c["still pass the check character"] += is_valid_gstin(bad)
            c["also pass the PAN holder type"] += plausible(bad)
    result["GSTIN, one random misread"] = dict(c)
    for k, v in result.items():
        print(k, v)
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
