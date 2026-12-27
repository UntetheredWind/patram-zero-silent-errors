"""What the wrong amounts were worth: by how many rupees Patram alone was off, and how much of that reached nobody. No GPU needed.

    python scripts/money.py        # the table
    python scripts/money.py -v     # and every wrong amount that was accepted

Counted on the seven tests of GST invoices, each with the rules frozen before Patram read its pages (as in scripts/first_scores.py), and on the
handwritten slips with today's rules. A wrong amount is one Patram read differently from what is printed; "rupees off" is the difference between the
two. The receipts of CORD and SROIE are left out: they are in rupiah and ringgit.

This counts differences on test pages, most of them made up. It is not money anyone lost.
"""
from __future__ import annotations

import contextlib
import csv
import io
import json
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.first_scores import RULES, TESTS  # noqa: E402

INVOICES = [t for t in TESTS if "receipt" not in TESTS[t][0]]
KINDS = {"grand_total": "the amount to pay", "cgst": "the tax", "sgst": "the tax", "igst": "the tax", "taxable_value": "value before tax, prices",
         "unit_price": "value before tax, prices"}
SLIP = {"net_payable": "the amount to pay", "amount_paid": "the amount to pay", "amount": "value before tax, prices", "gross_amount": "value before tax, prices",
        "rate_per_quintal": "value before tax, prices", "deductions_total": "value before tax, prices"}
ORDER = ["the amount to pay", "the tax", "value before tax, prices"]
CAUSE = {"place": "the right number in the wrong line or column (quantity and price swapped, say)", "expected": "what should be there, where the page prints nothing or a misprint",
         "misread": "a misread that nothing contradicted", "repair": "our own wrong repair"}


def child(test: str) -> None:
    import patram_trust
    patram_trust.__path__ = [str(RULES / TESTS[test][1]), str(ROOT / "patram_trust")]          # the frozen rules first, as in first_scores.py
    from patram_trust.score import normalise
    from scripts import evaluate, first_scores, score_stress
    rows_out = []

    def note(pid, k, truth, read, what, ok):
        kind = k.split(".")[-1]
        a, b = normalise(kind, read), normalise(kind, truth) if truth is not None else 0.0
        if kind in KINDS and isinstance(a, float) and isinstance(b, float) and abs(a - b) >= 0.005:
            rows_out.append([pid, k, b, a, "accepted wrong" if what == "accept" and not ok else "corrected" if what == "accept" else "held for a person"])

    if test == "clean invoices, day 3":                  # before accept / review / abstain existed: a value was marked as suspect or not
        from patram_trust.batch import read_jsonl
        from patram_trust.checks import check_page
        from patram_trust.score import judge, score_invoice
        run, again = ROOT / "outputs/day3/holdout", defaultdict(list)
        for r in read_jsonl(run / "reread_raw.jsonl"):
            again[r["id"]].append(r)
        page = {r["id"]: r["text"] for r in read_jsonl(run / "markdown_raw.jsonl")}
        for r in read_jsonl(run / "extract_raw.jsonl"):
            gold = json.loads((ROOT / f"data/synth_holdout/labels/{r['id']}.json").read_text(encoding="utf-8"))["ground_truth"]
            checks = check_page(r, page.get(r["id"]), again[r["id"]])
            for row in score_invoice(r["pred"], gold):
                got = checks.get(row["field"])
                if row["verdict"] not in ("correct", "missing") and got:
                    ok = judge(row["field"].split(".")[-1], got["value"], row["gold"]) == "correct"
                    note(r["id"], row["field"], row["gold"], got["read"], "review" if got["status"] == "suspect" else "accept", ok)
    else:
        count = evaluate.count_page

        def counted(c, pid, rows, right, d):
            for k, (truth, plain) in rows.items():
                got = d["fields"].get(k)
                if plain != "wrong" or not got:
                    continue
                what = "review" if d["page"] == "abstain" and got["decision"] == "accept" else got["decision"]
                note(pid, k, truth, got["read"], what, got["value"] != got["read"] and right(k, got["value"]))
            return count(c, pid, rows, right, d)
        modules = [evaluate, score_stress]
        if test == "outside invoices":
            from scripts import score_outside
            modules.append(score_outside)
        for m in modules:
            m.count_page = counted
        first_scores.one(test)
    import patram_trust.checks as used
    assert RULES in Path(used.__file__).parents, "today's rules were used by mistake"
    print(json.dumps(rows_out))


def start(test: str) -> list:
    r = subprocess.run([sys.executable, *(["-S"] if sys.flags.no_site else []), __file__, "--child", test], cwd=ROOT, capture_output=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(f"{test}:\n{r.stderr}")
    return [[test, *x] for x in json.loads(r.stdout.splitlines()[-1])]


def slips() -> list:
    from scripts import score_slips
    with contextlib.redirect_stdout(io.StringIO()):
        score_slips.main([])
    out = []
    for x in json.loads((ROOT / "outputs/day4/slips/scored.json").read_text(encoding="utf-8")):
        a, b = x.get("read"), x.get("truth")
        if x["field"] in SLIP and isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) >= 0.005:
            out.append(["slips", x["id"], x["field"], float(b), float(a),
                        "accepted wrong" if x["decision"] == "accept" and not x["ok"] else "corrected" if x["decision"] == "accept" else "held for a person"])
    return out


def rs(x: float) -> str:
    return f"Rs {x:,.0f}"


def table(title: str, rows: list, kinds: dict) -> None:
    print(f"\n{title}\n\n| Amounts Patram alone read wrong | values | rupees off, in all | half of them off by more than | stopped or corrected by the checks | rupees | accepted wrong | rupees |\n"
          "|---|---|---|---|---|---|---|---|")
    groups = defaultdict(list)
    for r in rows:
        groups[kinds[r[2].split(".")[-1]]].append(r)
    for name in [*[g for g in ORDER if g in groups], "all"]:
        g = rows if name == "all" else groups[name]
        off = [abs(r[4] - r[3]) for r in g]
        bad = [abs(r[4] - r[3]) for r in g if r[5] == "accepted wrong"]
        print(f"| {name} | {len(g)} | {rs(sum(off))} | {rs(statistics.median(off)) if off else '-'} | {len(g) - len(bad)} | {rs(sum(off) - sum(bad))} | "
              f"**{len(bad)}** | {rs(sum(bad))} |")


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8") if hasattr(sys.stdout, "reconfigure") else None
    verbose = "-v" in (argv if argv is not None else sys.argv[1:])
    with ThreadPoolExecutor(len(INVOICES)) as pool:
        rows = [x for part in pool.map(start, INVOICES) for x in part]
    pages = len({(r[0], r[1]) for r in rows})
    table(f"What the wrong amounts were worth: {len(INVOICES)} tests of GST invoices, rules frozen before each; {pages} pages had a wrong amount", rows, KINDS)
    big = max(rows, key=lambda r: abs(r[4] - r[3]))
    print(f"\nThe largest: {big[2].split('.')[-1].replace('_', ' ')} printed {big[3]:,.2f}, read {big[4]:,.2f} ({big[5]}).")
    causes = {(x["test"], x["page"], x["field"]): x["cause"] for x in csv.DictReader((ROOT / "docs/silent_errors.csv").open(encoding="utf-8"))}
    why = Counter(CAUSE.get(causes[tuple(r[:3])], "something else") for r in rows if r[5] == "accepted wrong")
    print("Of the accepted ones: " + "; ".join(f"{n} {name}" for name, n in why.most_common()) + ". Causes as judged in docs/silent_errors.csv.")
    table("The same on the handwritten mandi slips, today's rules", slips(), SLIP)
    print("\nDifferences on test pages, most of them made up; not money anyone lost. Receipts in rupiah and ringgit are left out.")
    if verbose:
        for r in rows:
            if r[5] == "accepted wrong":
                print("accepted wrong:", *r)


if __name__ == "__main__":
    child(sys.argv[2]) if sys.argv[1:2] == ["--child"] else main()
