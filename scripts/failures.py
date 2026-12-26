"""Collect every wrong value that was accepted in a test's first score, with its cause, and count them.

    python scripts/failures.py            # count docs/silent_errors.csv (no other files needed)
    python scripts/failures.py --build    # write it again from the saved first scores in outputs/

The causes were assigned by hand, by looking at the page or at Patram's two answers. "our repair" is not a matter of opinion: Patram had read the printed value
and our checks replaced it.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CSV = ROOT / "docs/silent_errors.csv"
CAUSES = {
    "place": "right value, wrong label, line or column",
    "misread": "misread, and nothing contradicted it",
    "expected": "Patram wrote what should be there",
    "repair": "our own repair was wrong",
    "cut": "right words, cut elsewhere than in the key",
    "key": "the answer key is wrong",
}
EXPECTED = {("awkward-blank-08", "grand_total"), ("misprint-line-06", "items.0.taxable_value"), ("misprint-line-09", "items.0.taxable_value"),
            ("test-004", "items.0.name"), ("test-006", "items.1.name"), ("test-038", "items.3.name"), ("test-041", "items.4.name")}
KEY = {("test-016", "items.4.name"), ("test-098", "items.0.name")}
CUT = {"photocopy-strong-08", "test-016", "test-017", "test-018", "test-039", "test-049", "test-059", "test-067", "test-087"}
SROIE = {   # receipt 350 has two: the name (cut) and the address
    "key": {"000", "025", "119", "134", "190", "206", "341"}, "misread": {"046", "168", "239", "240"},
    "place": {"013", "091", "146", "198", "263", "332", "333", "342", "355"},      # mostly the shop's other name; twice the total before or after rounding
    "cut": {"027", "033", "151", "174", "176", "192", "242", "244", "260", "265", "269"},
}
PLACE = {"inv_0037", "awkward-tight-07", "skew-medium-03", "skew-strong-03", "skew-strong-04", "skew-strong-05", "test-026", "test-095", "test-097", "test-099"}

NEW = {   # new receipts: page: cause, or {field: cause}. CORD by comparing the key with Patram's answer, SROIE on the page itself
    **dict.fromkeys(["cord-unread-020", "cord-unread-028", "cord-unread-056", "cord-unread-156", "sroie-unread-091", "sroie-unread-149"], "place"),
    **dict.fromkeys(["cord-unread-081", "cord-unread-120", "cord-unread-153", "sroie-unread-068", "sroie-unread-143", "sroie-unread-153"], "key"),
    "cord-unread-141": "misread", "cord-unread-052": {"items.1.quantity": "place"}, "cord-unread-077": {"items.4.name": "key", "subtotal": "place", "total": "place"},
    "sroie-unread-132": {"seller_address": "key"}, "sroie-unread-146": {"total": "place"},
}


def collect() -> list[dict]:
    rows = []
    for x in csv.DictReader((ROOT / "outputs/day3/holdout/wrong_answers.csv").open(encoding="utf-8-sig")):
        if x["check"] == "ok" and x["after_check"] == "wrong":
            rows.append(("clean invoices, day 3", x["id"], x["field"], x["gold"], x["checked_value"]))
    text = lambda f: [s for s in (ROOT / "outputs" / f).read_text(encoding="utf-8").splitlines() if s.startswith("silent:")]  # noqa: E731
    rows.append(("clean invoices, day 4", "inv_0029", "buyer_name", "Janata Surgicals", "Janata Surgeries"))
    assert text("day4/fresh_english/first_score.txt") == ["silent: inv_0029 buyer_name Janata Surgicals Janata Surgeries"]
    for s in text("day4/fresh_hindi/first_score.txt"):
        rows.append(("Hindi", *s.removeprefix("silent: ").split()))
    labels = ROOT / "data/stress/labels"                                  # printed values, where the line alone cannot be split
    for s in text("day5/stress/first_score.txt"):
        pid, field, rest = s.removeprefix("silent: ").split(" ", 2)
        gold = printed(json.loads((labels / f"{pid}.json").read_text(encoding="utf-8"))["ground_truth"], field)
        assert rest.startswith(str(gold)), (s, gold)
        rows.append(("stress", pid, field, str(gold), rest[len(str(gold)):].strip()))
    for test, f in (("fresh stress", "day5/fresh_score.txt"), ("CORD v2 test", "day5/cord_test_score.txt")):
        for s in text(f):
            cells = [c.strip() for c in s.split("|")]
            rows.append((test, *cells[-4:]))
    for s in (ROOT / "outputs/day5/sroie_test_score.txt").read_text(encoding="utf-8").split("\nSROIE:")[1].splitlines():
        if s.startswith("silent:"):
            rows.append(("SROIE test", *[c.strip() for c in s.split("|")][-4:]))
    for s in text("day7/unread_receipts_score.txt"):
        name, page, *rest = [c.strip() for c in s.split("|")][1:]
        rows.append(("new receipts", f"{name}-{page}", *rest))
    for s in (ROOT / "outputs/day7/unread_invoices_score.txt").read_text(encoding="utf-8").splitlines():
        if s.startswith("with |"):
            rows.append(("new invoices", *[c.strip() for c in s.split("|")][1:]))
    return [dict(zip(("test", "page", "field", "printed", "accepted"), r)) for r in rows]


def printed(gold: dict, field: str):
    if m := re.fullmatch(r"items\.(\d+)\.(\w+)", field):
        items = gold["line_items"]
        return items[int(m[1])].get(m[2]) if int(m[1]) < len(items) else None
    return gold.get(field)


def patram_said(x: dict):
    """The value in Patram's own answer, before any check."""
    from patram_trust.batch import read_jsonl
    from patram_trust.extract import parse_json_answer
    folder, prompt = {"clean invoices, day 3": ("day3/holdout", "extract"), "clean invoices, day 4": ("day4/fresh_english", "extract"), "Hindi": ("day4/fresh_hindi", "extract"),
                      "stress": ("day5/stress", "extract"), "fresh stress": ("day5/stress_fresh", "extract"), "CORD v2 test": ("day5/cord_test", "bill"),
                      "SROIE test": ("day5/sroie_test", "bill")}[x["test"]]
    pid = f"fresh_{x['page']}" if x["test"] == "fresh stress" else x["page"]
    r = next(r for r in read_jsonl(ROOT / "outputs" / folder / f"{prompt}_raw.jsonl") if r["id"] == pid)
    return printed(parse_json_answer(r["text"]) or {"line_items": []}, x["field"])


def cause(x: dict) -> str:
    from patram_trust.planted import equal
    if x["test"] == "new invoices":
        return "repair"                    # both: a GSTIN put together from second-choice characters
    if x["test"] == "new receipts":
        c = NEW.get(x["page"], "cut")
        return c if isinstance(c, str) else c.get(x["field"], "cut")
    at, said = (x["page"], x["field"]), patram_said(x)
    if said is not None and equal(said, x["printed"]) and not equal(said, x["accepted"]):
        return "repair"
    if x["test"] == "SROIE test":
        special = {("test-267", "seller_name"): "place", ("test-267", "seller_address"): "cut", ("test-350", "seller_name"): "cut", ("test-350", "seller_address"): "expected"}
        return special.get(at) or next(c for c, pages in SROIE.items() if x["page"].removeprefix("test-") in pages)
    if at in KEY:
        return "key"
    if at in EXPECTED:
        return "expected"
    if x["page"] in CUT:
        return "cut"
    return "place" if x["test"] == "Hindi" or x["page"] in PLACE else "misread"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    if ap.parse_args(argv).build:
        rows = [x | {"cause": cause(x)} for x in collect()]
        with CSV.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    rows = list(csv.DictReader(CSV.open(encoding="utf-8")))
    tests, n = list(dict.fromkeys(x["test"] for x in rows)), Counter((x["cause"], x["test"]) for x in rows)
    print("| Cause | " + " | ".join(tests) + " | all |\n|---|" + "---|" * (len(tests) + 1))
    for c, words in CAUSES.items():
        print(f"| {words} | " + " | ".join(str(n[c, t]) for t in tests) + f" | {sum(n[c, t] for t in tests)} |")
    from patram_trust.stakes import stakes
    print("| all | " + " | ".join(str(sum(n[c, t] for c in CAUSES)) for t in tests) + f" | {len(rows)} |")
    kinds, m = {"amount": "amounts, prices, quantities, taxes", "code": "GSTINs, invoice numbers, dates, HSN codes", "text": "names, descriptions, addresses"}, Counter((stakes(x["field"]), x["test"]) for x in rows)
    print("\nThe same by what a wrong value would cost\n\n| What kind of value | " + " | ".join(tests) + " | all |\n|---|" + "---|" * (len(tests) + 1))
    for k, words in kinds.items():
        print(f"| {words} | " + " | ".join(str(m[k, t]) for t in tests) + f" | {sum(m[k, t] for t in tests)} |")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
