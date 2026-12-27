"""Score the handwritten slips: what plain Patram reads, and what the slip rules let through.

    python scripts/score_slips.py --run outputs/day4/slips     # -> table on screen, scored.json

The truth is what the paper says, also where the paper is wrong. Real handwriting and Gemini-made slips are never added up
together, and the upright copy of the sideways photo is shown on its own.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust import hindi  # noqa: E402
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import plain  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from patram_trust.slip import NAMES, NUMBERS, decide_slip, from_json, from_text  # noqa: E402

KEY = {"gross_weight_kg": "gross_kg", "bag_weight_kg": "bags_kg", "net_weight_kg": "net_kg", "rate_per_quintal": "rate_per_quintal",
       "amount": "amount", "amount_paid": "paid", "slip_number": "slip_no", "date": "date", "trader_name": "trader",
       "farmer_name": "farmer", "crop": "crop"}


def same(k, got, truth) -> bool:
    if k in NUMBERS:
        return got == truth
    f = lambda s: plain(re.sub(r"[\u0902]", "", hindi.plain(s))) if k in NAMES else "/".join(  # noqa: E731
        str(int(x)) for x in re.findall(r"\d+", str(s).translate(hindi.DIGITS)))
    return f(got) == f(truth)


def truth_of(row: dict) -> dict:
    p = row["on_paper"]
    return {k: p.get(s) for k, s in KEY.items()} | {"deductions_total": sum(p["charges"].values())}


def main(argv: list[str] | None = None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="outputs/day4/slips")
    ap.add_argument("-v", action="store_true", help="show every slip")
    a = ap.parse_args(argv)
    run = ROOT / a.run
    got = {p: {r["id"]: r["text"] for r in read_jsonl(run / f"{p}_raw.jsonl")} for p in ("slip", "slip_copy", "markdown")}
    tally, reads, names, log = defaultdict(Counter), defaultdict(Counter), defaultdict(list), []
    for row in read_jsonl(ROOT / "data/slips/set/labels.jsonl"):
        i, t = row["id"], truth_of(row)
        if i not in got["markdown"]:
            continue
        group = "turned upright" if row.get("copy_of") else ("real" if i.startswith("real") else "Gemini") + ", " + \
            ("Hindi digits" if row["digits"] == "devanagari" else "ordinary digits")
        three = {"JSON": from_json(parse_json_answer(got["slip"].get(i, ""))), "JSON, digits kept": from_json(parse_json_answer(got["slip_copy"].get(i, ""))),
                 "page text": from_text(got["markdown"][i])}
        for name, r in three.items():
            for k in NUMBERS:
                if t[k] is not None:
                    reads[group][name, r[k] == t[k]] += 1
        d = decide_slip({p: got[p].get(i, "") for p in ("slip", "slip_copy")}, got["markdown"][i])
        tally[group]["slips"] += 1
        tally[group][d["page"]] += 1
        for k, f in d["fields"].items():
            part = "names" if k in NAMES else "values"
            ok = f["value"] is None and t[k] is None or f["value"] is not None and t[k] is not None and same(k, f["value"], t[k])
            tally[group][part, f["decision"], ok] += 1
            tally[group][part, "plain", f["read"] is None and t[k] is None or f["read"] is not None and t[k] is not None and same(k, f["read"], t[k])] += 1
            if part == "names" and f["value"]:
                names[group].append(difflib.SequenceMatcher(None, hindi.plain(f["value"]), hindi.plain(t[k])).ratio())
            log.append({"id": i, "field": k, "truth": t[k], **f, "ok": ok})
        if a.v:
            print(f"\n{i} [{group}] page: {d['page']} {d['why']}")
            for k in NUMBERS:
                f = d["fields"].get(k, {})
                print(f"   {k:18} paper {t[k]!s:8} read {[r[k] for r in three.values()]!s:32} -> {f.get('decision')} {f.get('value')} {f.get('why')}")
            print("   ", {k: (t[k], d["fields"].get(k, {}).get("value"), d["fields"].get(k, {}).get("decision")) for k in ("slip_number", "date", *NAMES)})
    print("\nNumbers read right, of those on the paper (7 per slip)\n\n| Slips | n | JSON | JSON, digits kept | page text |\n|---|---|---|---|---|")
    for g, c in reads.items():
        print(f"| {g} | {tally[g]['slips']} | " + " | ".join(f"{c[n, True]}/{c[n, True] + c[n, False]}" for n in ("JSON", "JSON, digits kept", "page text")) + " |")
    print("\n| Slips | plain wrong (numbers, slip no., date) | silent errors with checks | accepted right | held back wrong / right | names read right (all go to a person) | slips accept / review / abstain |\n|---|---|---|---|---|---|---|")
    for g, c in tally.items():
        held = lambda ok: c["values", "review", ok] + c["values", "abstain", ok]  # noqa: E731
        print(f"| {g} | {c['values', 'plain', False]} of {c['values', 'plain', False] + c['values', 'plain', True]} | **{c['values', 'accept', False]}** | {c['values', 'accept', True]} | "
              f"{held(False)} / {held(True)} | {c['names', 'plain', True]} of {c['names', 'plain', True] + c['names', 'plain', False]} | {c['accept']} / {c['review']} / {c['abstain']} |")
    (run / "scored.json").write_text(json.dumps(log, ensure_ascii=False, indent=0), encoding="utf-8")


if __name__ == "__main__":
    main()
