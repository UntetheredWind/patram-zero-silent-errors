"""Score the test with people. The rules are in docs/people_test/README.md and were written before anybody took the test.

    python scripts/score_people.py                # reads results/people/*.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.score import judge  # noqa: E402
from patram_trust.signals import fields_of  # noqa: E402

WAYS = {"all": "check everything", "marked": "check the marked values"}


def wrong_values(pid: str, values: dict) -> tuple[list[str], list[str]]:
    """(values that are not what the bill prints, values left empty although the bill prints them)"""
    gold = fields_of(json.loads((ROOT / f"data/unread_invoices/labels/{pid}.json").read_text(encoding="utf-8"))["ground_truth"])
    wrong, empty = [], []
    for k in gold.keys() | values.keys():
        g, v = gold.get(k), values.get(k)
        if v in (None, ""):
            empty += [k] if g is not None else []
        elif g is None:
            wrong += [k] if str(v).strip() not in ("0", "0.0") else []
        elif judge(k.split(".")[-1], str(v).replace(",", "") if isinstance(g, (int, float)) else v, g) != "correct":
            wrong.append(k)
    return sorted(wrong), sorted(empty)


def person(r: dict) -> dict:
    out = {}
    for way in WAYS:
        bills = [b for b in r["bills"] if b["way"] == way and not b["practice"]]
        found = [wrong_values(b["bill"], b["values"]) for b in bills]
        out[way] = {"bills": len(bills), "seconds": sum(b["seconds"] - b["away"] for b in bills), "wrong": sum(len(w) for w, _ in found), "empty": sum(len(e) for _, e in found)}
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    people = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((ROOT / "results/people").glob("*.json"))]
    if not people:
        print("no results yet in results/people")
        return
    print("| Person | on the project | handles bills at work | " + " | ".join(f"{w}: minutes per bill | wrong values left | left empty" for w in WAYS.values()) + " |\n|" + "---|" * 9)
    full = []
    for r in people:
        p = person(r)
        whole = all(p[w]["bills"] == 5 for w in WAYS)
        full += [p] if whole else []
        cells = " | ".join(f"{p[w]['seconds'] / 60 / max(p[w]['bills'], 1):.1f} | {p[w]['wrong']} | {p[w]['empty']}" for w in WAYS)
        print(f"| {r['person']}{'' if whole else ' (not finished, not counted)'} | {'yes' if r['project'] else 'no'} | {'yes' if r['work'] else 'no'} | {cells} |")
    if full:
        print(f"| Middle value of {len(full)} | | | " + " | ".join(f"{median(p[w]['seconds'] for p in full) / 300:.1f} | {median(p[w]['wrong'] for p in full):g} | {median(p[w]['empty'] for p in full):g}" for w in WAYS) + " |")


if __name__ == "__main__":
    main()
