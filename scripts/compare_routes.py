"""Receipts, a change made AFTER the first scores: who decides the names, addresses and dates that no sum contains?

    python scripts/compare_routes.py

    old rules         the second reading must show the text too (frozen before the test; these are the first scores)
    new rules         Patram's token probability decides text; sums decide numbers, as before
    numbers as well   token probability also accepts numbers that no sum confirms. Not used: see the wrong numbers
    probability only  no checks at all
    read once         the new rules without any second reading, about half the reading time

Every cut-off is chosen on the 120 design receipts, none on the test receipts. The totals of the test receipts were known when the change was made,
so this is a measured change, not an independent test.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.bill import TEXT, decide_bill  # noqa: E402
from patram_trust.signals import token_probs  # noqa: E402
from scripts.score_receipts import load, rows_of, same  # noqa: E402


def values(name: str, split: str, once: bool = False) -> list[dict]:
    """Every judged value: its lowest token probability, whether Patram was right, whether the new rules accept it and are right then."""
    records, pages, keys = load(name, split)
    out = []
    for rec in records:
        probs, (rows, _) = token_probs(rec), rows_of(rec["pred"], keys[rec["id"]])
        d = decide_bill(rec["pred"], None if once else pages.get(rec["id"]), probs)
        for k, (truth, verdict) in rows.items():
            kind, got = k.split(".")[-1], d["fields"].get(k)
            out.append({"text": kind in TEXT, "p": -1.0 if verdict == "blank" else (probs.get(k) or {}).get("min") or 0.0, "right": verdict == "right",
                        "accept": verdict != "blank" and d["page"] != "abstain" and bool(got) and got["decision"] == "accept",
                        "final": truth is not None and bool(got) and same(kind, got["value"], truth), "handed back": d["page"] == "abstain"})
    return out


def new(v: dict):
    return v["final"] if v["accept"] else None


def and_numbers(cut: float):
    return lambda v: new(v) if v["accept"] or v["text"] or v["handed back"] or v["p"] < cut else v["right"]


def alone(cut: float):
    return lambda v: v["right"] if v["p"] >= cut else None


def result(rows: list[dict], rule) -> tuple[int, int, int]:
    """(values, accepted, wrong among them)"""
    got = [x for x in map(rule, rows) if x is not None]
    return len(rows), len(got), got.count(False)


def lowest(rows: list[dict], rule, most: float) -> float:
    """The lowest cut-off whose share of wrong values stays within `most`."""
    for cut in sorted({v["p"] for v in rows if v["p"] >= 0}):
        _, n, wrong = result(rows, rule(cut))
        if n and wrong / n <= most:
            return cut
    return 1.1


def main() -> None:
    from scripts.first_scores import start
    design = values("cord", "validation") + values("sroie", "train")
    tests = {"CORD v2 test": values("cord", "test"), "SROIE test": values("sroie", "test")}
    _, n, wrong = result(design, new)
    by_p, by_n = lowest(design, alone, wrong / n), lowest([v for v in design if not v["text"]], and_numbers, 0.01)
    old = {t: (r["values"], r["right"] + r["wrong"], r["wrong"]) for t in tests for r in [start(t)]}
    both = [v for rows in tests.values() for v in rows]
    print("\nReceipts, changed after the first scores: token probability decides names, addresses and dates; sums still decide numbers\n\n"
          "| Accepted without a person, and wrong among them | " + " | ".join(tests) + " | both | wrong numbers, both |\n|---|---|---|---|---|")
    once = {t: values(n, "test", True) for t, n in (("CORD v2 test", "cord"), ("SROIE test", "sroie"))}
    cell = lambda r: f"{r[1] / r[0]:.1%}, {r[2]} wrong ({r[2] / r[1]:.1%})"  # noqa: E731
    number = lambda rule: result([v for v in both if not v["text"]], rule)  # noqa: E731
    print("| old rules, frozen (first scores) | " + " | ".join(cell(old[t]) for t in tests) + f" | {cell(tuple(map(sum, zip(*old.values()))))} | {number(new)[2]} |")
    for name, rule in (("**new rules**", new), (f"numbers as well, from {by_n:.2f} (not used)", and_numbers(by_n)), (f"probability only, from {by_p:.2f}", alone(by_p))):
        print(f"| {name} | " + " | ".join(cell(result(rows, rule)) for rows in tests.values()) + f" | {cell(result(both, rule))} | {number(rule)[2]} |")
    print("| **new rules, read once** | " + " | ".join(cell(result(rows, new)) for rows in once.values()) + f" | {cell(result(sum(once.values(), []), new))} | "
          f"{result([v for v in sum(once.values(), []) if not v['text']], new)[2]} |")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
