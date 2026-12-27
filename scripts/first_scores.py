"""The table we quote: every test scored with the rules as they were frozen BEFORE Patram read its pages. No GPU needed.

    python scripts/first_scores.py

results/rules/ holds the rules of each freeze with their fingerprints, taken at the time (scripts/freeze.py). This checks the fingerprints, runs the old
rules on Patram's saved answers, and compares every wrong value that was accepted with docs/silent_errors.csv.
"""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
RULES = ROOT / "results/rules"
TESTS = {   # name in silent_errors.csv: (what it is, frozen rules)
    "clean invoices, day 3": ("100 clean GST invoices, synthetic", "day3"),
    "clean invoices, day 4": ("50 clean GST invoices, synthetic", "day4"),
    "Hindi": ("26 Hindi invoices and credit notes, public", "day4"),
    "stress": ("142 stress pages: damage, tricks, misprints", "day5_stress"),
    "fresh stress": ("60 fresh stress pages, strongest damage", "day5_fresh"),
    "CORD v2 test": ("100 CORD v2 test receipts, public benchmark", "day5_fresh"),
    "SROIE test": ("361 SROIE test receipts, public benchmark", "day5_bills"),
    "new invoices": ("100 new GST invoices, each a different one, synthetic", "day7"),
    "new receipts": ("250 new public receipts, from the unused training parts of CORD and SROIE", "day7"),
    "outside invoices": ("84 GST invoices made by somebody else, synthetic, 24 with a hidden instruction", "day9"),
}


def check_fingerprints(rules: Path) -> str:
    """When these rules were frozen. Stops if a file is not the one that was frozen (line endings do not count: git may change them)."""
    frozen = json.loads((rules / "frozen.json").read_text(encoding="utf-8"))
    for name, was in frozen["sha256"].items():
        lf = (rules / Path(name).name).read_bytes().replace(b"\r\n", b"\n")
        assert was in {hashlib.sha256(x).hexdigest() for x in (lf, lf.replace(b"\n", b"\r\n"))}, f"{rules.name}/{Path(name).name} is not the frozen file"
    return frozen["frozen_at"]


def day3(per_page: dict | None = None) -> tuple[Counter, list]:
    """Before accept / review / abstain existed, a value was either marked as suspect or not."""
    from patram_trust.batch import read_jsonl
    from patram_trust.checks import check_page
    from patram_trust.score import judge, score_invoice
    run, c, silent, again = ROOT / "outputs/day3/holdout", Counter(), [], defaultdict(list)
    for r in read_jsonl(run / "reread_raw.jsonl"):
        again[r["id"]].append(r)
    page = {r["id"]: r["text"] for r in read_jsonl(run / "markdown_raw.jsonl")}
    for r in read_jsonl(run / "extract_raw.jsonl"):
        gold = json.loads((ROOT / f"data/synth_holdout/labels/{r['id']}.json").read_text(encoding="utf-8"))["ground_truth"]
        checks = check_page(r, page.get(r["id"]), again[r["id"]])
        for row in score_invoice(r["pred"], gold):
            c["plain " + {"correct": "right", "missing": "blank"}.get(row["verdict"], "wrong")] += 1
            got = checks.get(row["field"])
            ok = judge(row["field"].split(".")[-1], got["value"], row["gold"]) == "correct" if got else row["verdict"] == "correct"
            what = "review" if got and got["status"] == "suspect" else "accept"
            c[what, ok] += 1
            if what == "accept" and not ok:
                silent.append((r["id"], row["field"]))
        if per_page is not None:
            per_page[r["id"]] = c - sum(per_page.values(), Counter())
    return c, silent


def one(test: str) -> tuple[Counter, list]:
    if test == "clean invoices, day 3":
        return day3()
    if test in ("clean invoices, day 4", "Hindi"):
        from scripts.evaluate import run
        r = run("fresh" if "day 4" in test else "fresh_hindi")
        return r["c"], [x[:2] for x in r["silent"]]
    if test in ("CORD v2 test", "SROIE test"):
        from scripts.score_receipts import load, score
        r = score(*load("cord" if "CORD" in test else "sroie", "test"))
        return r["c"], [x[:2] for x in r["silent"]]
    from scripts import score_fresh, score_stress
    if test == "new invoices":
        from scripts.score_enlarged import unread_invoices
        c, silent = Counter(), []
        for pid, rec, text, again, look, lab, _ in unread_invoices():
            d = score_stress.decide(rec, text, again, look)
            silent += score_stress.count_page(c, pid, *score_stress.field_rows(rec, d, lab["ground_truth"]), d)
        return c, [x[:2] for x in silent]
    if test == "outside invoices":
        from scripts.score_outside import first
        return first()
    if test == "new receipts":
        from scripts import score_receipts, score_unread_receipts
        records, pages, keys = [], {}, {}
        for name in score_unread_receipts.SETS:                     # both sets have an unread-068
            a, b, k = score_unread_receipts.load(name)
            records += [r | {"id": f"{name}-{r['id']}"} for r in a]
            pages |= {f"{name}-{i}": x for i, x in b.items()}
            keys |= {f"{name}-{i}": x for i, x in k.items()}
        r = score_receipts.score(records, pages, keys)
        return r["c"], [x[:2] for x in r["silent"]]
    jobs = score_stress.load(ROOT / score_stress.RUN, ROOT / score_stress.DATA) if test == "stress" else \
        score_fresh.jobs(ROOT / score_fresh.FRESH, "fresh_", ROOT / score_fresh.KEYS)
    done = [score_stress.stress_page(j) for j in jobs]
    return sum((r["c"] for r in done), Counter()), [x[:2] for r in done for x in r["silent"]]


def child(test: str) -> None:
    import patram_trust
    # The frozen rules first; what did not exist yet, or is not a rule, comes from today's code.
    patram_trust.__path__ = [str(RULES / TESTS[test][1]), str(ROOT / "patram_trust")]
    c, silent = one(test)
    import patram_trust.checks as used
    assert RULES in Path(used.__file__).parents, "today's rules were used by mistake"
    right, wrong = c["accept", True], c["accept", False]
    print(json.dumps({"values": sum(v for k, v in c.items() if isinstance(k, str)), "plain": c["plain wrong"], "right": right, "wrong": wrong, "silent": silent}))


def start(test: str) -> dict:
    r = subprocess.run([sys.executable, *(["-S"] if sys.flags.no_site else []), __file__, "--child", test], cwd=ROOT, capture_output=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(f"{test}:\n{r.stderr}")
    return json.loads(r.stdout.splitlines()[-1])


def main() -> None:
    from scripts.saved import unpack
    unpack()
    print("FIRST SCORES: every test scored once, with the rules frozen before Patram read its pages\n\n| Test | rules frozen | values | wrong from Patram alone, with no warning | "
          "wrong and accepted with our checks | accepted without a person | right among accepted |\n|---|---|---|---|---|---|---|")
    listed = defaultdict(list)
    for x in csv.DictReader((ROOT / "docs/silent_errors.csv").open(encoding="utf-8")):
        listed[x["test"]].append((x["page"], x["field"]))
    with ThreadPoolExecutor(len(TESTS)) as pool:
        results = dict(zip(TESTS, pool.map(start, TESTS)))
    total, different = Counter(), []
    for test, r in results.items():
        acc = r["right"] + r["wrong"]
        print(f"| {TESTS[test][0]} | {check_fingerprints(RULES / TESTS[test][1])} | {r['values']:,} | {r['plain']} | **{r['wrong']}** | {acc / r['values']:.1%} | {r['right'] / acc:.1%} |")
        total.update({k: r[k] for k in ("values", "plain", "wrong", "right")})
        if sorted(map(tuple, r["silent"])) != sorted(listed[test]):
            different.append(test)
    acc = total["right"] + total["wrong"]
    print(f"| All | | {total['values']:,} | {total['plain']:,} | **{total['wrong']}** | {acc / total['values']:.1%} | {total['right'] / acc:.1%} |")
    print("\n" + (f"NOT the errors listed in docs/silent_errors.csv: {different}" if different else "The wrong values are exactly those listed in docs/silent_errors.csv."))
    if different:
        raise SystemExit(1)


if __name__ == "__main__":
    child(sys.argv[2]) if sys.argv[1:2] == ["--child"] else main()
