"""250 receipts that neither Patram nor the rules had seen: did the changes made after the first scores hold? Scored once, with the rules frozen.

    python scripts/score_unread_receipts.py -v        # needs outputs/day7/unread/{cord,sroie}_unread/{bill,markdown}_raw.jsonl, and look_raw.jsonl

Written before the answers were there. The number we quote is the row "new rules", over both sets: what a user of scripts/check_document.py gets. Beside it, on the
same answers: the rules frozen before the first tests, and the new rules without any second reading.

Second question, on the CORD receipts: of the numbers Patram misread, how many does the enlarged look repeat, and how many the page as text? The same comparison as in
the trial of 25 December (scripts/score_look.py), this time on receipts that were not picked for their errors.
"""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FOLDER, OLD = ROOT / "outputs/day7/unread", ROOT / "results/rules/day5_bills"
SETS = {"cord": "CORD v2, 150 receipts", "sroie": "SROIE, 100 receipts"}


def load(name: str) -> tuple[list[dict], dict, dict]:
    from patram_trust.batch import read_jsonl
    from patram_trust.extract import parse_json_answer
    records = [{**r, "pred": parse_json_answer(r["text"])} for r in read_jsonl(FOLDER / f"{name}_unread/bill_raw.jsonl")]
    return records, {r["id"]: r["text"] for r in read_jsonl(FOLDER / f"{name}_unread/markdown_raw.jsonl")}, {r["id"]: r["truth"] for r in read_jsonl(ROOT / f"data/{name}/unread.jsonl")}


def child(how: str) -> None:
    """Prints {set: {receipt: [values, wrong from Patram, accepted, wrong among them, of those numbers]}} and the errors."""
    if how == "old":
        import patram_trust
        patram_trust.__path__ = [str(OLD), str(ROOT / "patram_trust")]
    from patram_trust.bill import decide_bill
    from patram_trust.signals import token_probs
    from scripts.score_receipts import rows_of, same
    out, errors = {}, []
    for name in SETS:
        records, pages, keys = load(name)
        out[name] = {}
        for rec in records:
            d, n = decide_bill(rec["pred"], None if how == "once" else pages.get(rec["id"]) or "", token_probs(rec)), [0] * 5
            for k, (truth, plain) in rows_of(rec["pred"], keys[rec["id"]])[0].items():
                kind, got = k.split(".")[-1], d["fields"].get(k)
                accepted = plain != "blank" and d["page"] != "abstain" and bool(got) and got["decision"] == "accept"
                wrong = accepted and not (truth is not None and same(kind, got["value"], truth))
                n = [a + b for a, b in zip(n, (1, plain == "wrong", accepted, wrong, wrong and "name" not in kind and kind not in ("seller_address", "date")))]
                if wrong:
                    errors.append((name, rec["id"], k, truth, got["value"]))
            out[name][rec["id"]] = n
    print(json.dumps({"pages": out, "errors": errors}, ensure_ascii=False))


def ranges(rows: list[list[int]]) -> str:
    rng, found = random.Random(1), []
    for _ in range(2000):
        n = [sum(x) for x in zip(*rng.choices(rows, k=len(rows)))]
        found.append((n[2] / n[0], 1 - n[3] / n[2]))
    a, b = (sorted(x) for x in zip(*found))
    return f"95% ranges, receipts drawn again: {a[50]:.1%} to {a[1949]:.1%} accepted, {b[50]:.1%} to {b[1949]:.1%} right among accepted"


def repeated() -> None:
    from patram_trust.batch import read_jsonl
    from patram_trust.bill import flat, number
    from scripts.score_look import ARMS, READ, shown, value
    from scripts.score_receipts import rows_of
    records, pages, keys = load("cord")
    looks, c, ids = defaultdict(list), Counter(), set()
    for r in read_jsonl(FOLDER / "look_raw.jsonl"):
        looks[r["id"], (r["view"] != "page", r["spelled"])].append(r["text"])
        ids.add(r["id"])
    for rec in records:
        f = flat(rec["pred"])
        for k, (truth, verdict) in rows_of(rec["pred"], keys[rec["id"]])[0].items() if rec["id"] in ids else []:
            kind = k.split(".")[-1]
            if kind in READ and verdict != "blank" and truth is not None:
                v = value(kind, f[k], verdict == "right", [number(truth)], f.get(k.rsplit(".", 1)[0] + ".name") if k.startswith("items.") else None, k)
                if v:
                    c[v["right"], "n"] += 1
                    for arm in ARMS:
                        c[v["right"], arm] += shown(v, pages.get(rec["id"], ""), False) if arm == "today" else any(shown(v, t, arm[1]) for t in looks[rec["id"], arm])
    print(f"\nDoes another look repeat the mistake? {len(ids)} CORD receipts\n\n| Asked again how | misread numbers repeated | right numbers confirmed |\n|---|---|---|")
    for arm, name in ARMS.items():
        print(f"| {name} | {c[False, arm]} of {c[False, 'n']} | {c[True, arm]} of {c[True, 'n']} |")


def main() -> None:
    got = {}
    for how in ("old", "new", "once"):
        r = subprocess.run([sys.executable, __file__, "--child", how], cwd=ROOT, capture_output=True, encoding="utf-8", env=os.environ | {"PYTHONUTF8": "1"})
        if r.returncode:
            raise SystemExit(r.stderr)
        got[how] = json.loads(r.stdout.splitlines()[-1])
    print("\n250 receipts that were new on 25 December\n\n| Accepted without a person, and wrong among them | " + " | ".join(SETS.values()) + " | both | wrong numbers, both |\n|---|---|---|---|---|")
    for how, name in (("old", "rules of the first scores"), ("new", "**new rules**"), ("once", "new rules, read once")):
        sums = [[sum(x) for x in zip(*got[how]["pages"][s].values())] for s in SETS]
        both = [sum(x) for x in zip(*sums)]
        print(f"| {name} | " + " | ".join(f"{n[2] / n[0]:.1%}, {n[3]} wrong ({n[3] / n[2]:.1%})" for n in (*sums, both)) + f" | {both[4]} |")
    rows = [n for s in SETS for n in got["new"]["pages"][s].values()]
    print(f"\n{sum(n[0] for n in rows):,} values, {sum(n[1] for n in rows)} wrong from Patram alone. New rules, {ranges(rows)}.")
    if (FOLDER / "look_raw.jsonl").exists():
        repeated()
    for x in got["new"]["errors"] if "-v" in sys.argv else []:
        print("silent:", *x, sep=" | ")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    child(sys.argv[2]) if sys.argv[1:2] == ["--child"] else main()
