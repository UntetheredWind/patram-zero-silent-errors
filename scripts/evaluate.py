"""One command, one table: what reaches the user, on every test set that has been read by Patram.

    python scripts/evaluate.py                 # every set and table, no GPU needed
    python scripts/evaluate.py --set hindi     # one set, with every wrong value that was accepted
    python scripts/evaluate.py --check         # the same, and compare with the numbers we published (results/evaluation.txt)

Patram's saved answers are unpacked from results/ if they are not there yet.

A "silent error" is a wrong value that the system accepts. Repaired values count by the value handed to the user.
"""
from __future__ import annotations

import argparse
import contextlib
import difflib
import io
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.decide import decide  # noqa: E402
from patram_trust.score import judge, score_invoice  # noqa: E402

SETS = {   # name: (what it is, folder with Patram's answers, extra re-reads)
    "day2": ("200 synthetic GST invoices, English (rules were designed on these)", "outputs/day2", "outputs/day3/design/reread_raw.jsonl"),
    "day3": ("100 synthetic GST invoices, English (held out on day 3, seen since)", "outputs/day3/holdout", None),
    "hindi": ("11 public Hindi invoices, 15 pages with their copies (rules were designed on these)", "outputs/day4/run", None),
    "fresh": ("50 synthetic GST invoices, English (first score, with frozen rules: 1 silent error; rules changed since)", "outputs/day4/fresh_english", None),
    "fresh_hindi": ("26 public Hindi invoices and credit notes (first score, with frozen rules: 25 silent errors; rules fixed since)", "outputs/day4/fresh_hindi", None),
}
PUBLISHED = ROOT / "results/evaluation.txt"
LABELS = {"day2": "data/synth_clean", "day3": "data/synth_holdout", "fresh": "data/synth_fresh",
          "hindi": "data/reading_test/labels.jsonl", "fresh_hindi": "data/fresh_hindi/labels.jsonl"}


def english(name: str):
    """(page id, [(field, truth, plain verdict)], judge function) for the made-up invoices."""
    folder = ROOT / LABELS[name]

    def one(i, pred):
        gold = json.loads((folder / f"labels/{i}.json").read_text(encoding="utf-8"))["ground_truth"]
        rows = {r["field"]: (r["gold"], {"correct": "right", "missing": "blank"}.get(r["verdict"], "wrong")) for r in score_invoice(pred, gold)}
        return rows, lambda k, v: judge(k.split(".")[-1], v, rows[k][0]) == "correct"
    return one


def hindi_pages(name: str):
    from scripts.score_reading import date, fold, money, score_fields
    labels = {r["id"]: r for r in read_jsonl(ROOT / LABELS[name])}

    def one(i, pred):
        rows = {k: (truth, verdict) for k, verdict, truth, _ in score_fields(pred, labels[i])}

        def right(k, v):
            kind, truth = k.split(".")[-1], rows[k][0]
            if kind in ("quantity", "unit_price", "gst_rate", "taxable_value", "cgst", "sgst", "igst", "round_off", "grand_total"):
                return money(v) == money(truth or 0)
            return (date if "date" in kind else fold)(v) == (date if "date" in kind else fold)(truth)
        return rows, right
    return one


def count_page(c: Counter, pid: str, rows: dict, right, d: dict) -> list[tuple]:
    """Add one page to the counts. rows: {field: (truth, plain verdict)}. Returns the wrong values that were accepted."""
    silent = []
    for k, (truth, plain) in rows.items():
        c["plain " + plain] += 1
        got = d["fields"].get(k)
        what = "abstain" if got is None and plain == "blank" else got["decision"] if got else "accept"
        if d["page"] == "abstain" and what == "accept":
            what = "review"
        ok = plain == "right" if got is None or got["value"] == got["read"] else right(k, got["value"])
        c[what, ok] += 1
        if what == "accept" and not ok:
            silent.append((pid, k, truth, got and got["value"]))
        if got and got["value"] != got["read"]:
            c["repaired", ok] += 1
    return silent


def run(name: str) -> dict:
    title, folder, more = SETS[name]
    folder = ROOT / folder
    if not (folder / "extract_raw.jsonl").exists():
        return {"name": name, "title": title, "missing": True}
    page = {r["id"]: r["text"] for r in read_jsonl(folder / "markdown_raw.jsonl")}
    rereads: dict[str, list] = {}
    for r in read_jsonl(ROOT / more if more else folder / "reread_raw.jsonl"):
        rereads.setdefault(r["id"], []).append(r)
    truth_of = (hindi_pages if "hindi" in name else english)(name)
    c, pages, silent = Counter(), Counter(), []
    for rec in read_jsonl(folder / "extract_raw.jsonl"):
        rows, right = truth_of(rec["id"], rec["pred"])
        d = decide(rec, page.get(rec["id"]), rereads.get(rec["id"], []))
        pages[d["page"]] += 1
        silent += count_page(c, rec["id"], rows, right, d)
    return {"name": name, "title": title, "c": c, "pages": pages, "silent": silent}


class Tee(io.StringIO):
    """Keeps what is printed, so that it can be compared afterwards."""
    def write(self, s):
        sys.__stdout__.write(s)
        return super().write(s)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", choices=SETS)
    ap.add_argument("--check", action="store_true", help="compare with results/evaluation.txt")
    ap.add_argument("--publish", action="store_true", help="write results/evaluation.txt")
    a = ap.parse_args()
    from scripts.saved import unpack
    if new := unpack():
        print(f"{new} saved files unpacked from results/\n")
    if not (a.check or a.publish):
        return tables(a.set)
    with contextlib.redirect_stdout(Tee()) as out:
        tables(None)
    if a.publish:
        PUBLISHED.write_text(public(out.getvalue()), encoding="utf-8", newline="\n")
    was, now = PUBLISHED.read_text(encoding="utf-8").splitlines(), public(out.getvalue()).splitlines()
    lines = [x for x in difflib.unified_diff(was, now, "published", "now", lineterm="", n=0)]
    print("\n".join(lines) if lines else f"\nSame as the published numbers, all {len(now)} lines.")
    sys.exit(bool(lines))


def public(text: str) -> str:
    """Without the real pharmacy bills, whose answers are not in the repository."""
    return "\n".join(line.rstrip() for line in text.split("\nReal pharmacy bills")[0].splitlines()).strip() + "\n"


def tables(only: str | None) -> None:
    names = [only] if only else list(SETS)
    if not only:
        from scripts import first_scores
        first_scores.main()
        from scripts import rigour
        rigour.whole_bills()
        print("\n\nEverything below uses TODAY'S rules. Most of these pages have been seen since, so quote the table above, not these.\n")
    with ProcessPoolExecutor(max_workers=min(3, len(names))) as pool:
        results = list(pool.map(run, names))
    print("| Test set | plain Patram: wrong values, all silent | with checks: silent errors | sent to review or abstained (wrong / right) | "
          "accepted without a person | repaired right / wrong | pages accept / review / abstain |\n|---|---|---|---|---|---|---|")
    for r in results:
        if r.get("missing"):
            print(f"| {r['title']} | not read yet |")
            continue
        c, n = r["c"], sum(v for k, v in r["c"].items() if isinstance(k, str))
        held = lambda ok: c["review", ok] + c["abstain", ok]  # noqa: E731
        acc = c["accept", True] + c["accept", False]
        print(f"| {r['title']} | {c['plain wrong']} of {n} | **{c['accept', False]}** | {held(False)} / {held(True)} | {acc / n:.0%} | "
              f"{c['repaired', True]} / {c['repaired', False]} | " + " / ".join(str(r["pages"][k]) for k in ("accept", "review", "abstain")) + " |")
    if only:
        for x in results[0]["silent"]:
            print("silent:", *x)
    else:
        from scripts import compare_routes, failures, money, plot_tradeoff, recheck_features, score_enlarged, score_marks, score_redaction, score_bills, score_doubt, score_fallback, score_fresh, score_outside, score_paper, score_receipts, score_slips, score_stress, score_unread_receipts
        score_stress.print_tables()
        score_paper.main()
        score_fresh.main()
        score_receipts.print_table()
        compare_routes.main()
        plot_tradeoff.strict()
        score_enlarged.design()
        print("\nThe two tests of 25 December once more, with today's rules (their first scores are in the table at the top)")
        score_enlarged.invoices(score_enlarged.unread_invoices(), False, False)
        score_unread_receipts.main()
        print("\nThe GST invoices made by somebody else, with today's rules")
        score_outside.main([])
        score_fallback.main()
        recheck_features.own()
        score_doubt.main()
        print("\nHandwritten mandi slips (18; the rules were designed on these)")
        score_slips.main([])
        print()
        score_redaction.main([])
        print()
        score_marks.main([])
        money.main([])
        print("\nEvery wrong value accepted in a first score, with frozen rules, by cause (docs/failures.md)\n")
        failures.main([])
        score_bills.print_table()                # last: public() cuts here


if __name__ == "__main__":
    main()
