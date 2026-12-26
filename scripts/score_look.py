"""Second-look trial: which way of asking again does not repeat Patram's mistakes, and still confirms what was right?

    python scripts/score_look.py outputs/day7/look_raw.jsonl [-v]

Written before the answers were seen. For every number or code of the first reading that has a known truth, the second look is searched for it, on the
line of the same article (invoice numbers and totals: anywhere in the answer). A misread value it shows again would be confirmed by mistake: "repeated".
A right value it does not show would go to a person for nothing: "lost". Compared on the same pages with the second reading we use today, the page
written out as text, whose lines are searched in the same way.

The rule for going on, fixed beforehand: over all pages together, a way of asking is worth building if it repeats at most half as many misread values
as today's second reading, and confirms at least 90% of the right values that one confirms. If several do, the one that repeats least.

Left out: values put in the wrong column. They are printed on the page, so any honest reading shows them; no second look can object.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import _misread, number, page_numbers, plain  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from patram_trust.score import score_invoice  # noqa: E402

READ = {"quantity", "unit_price", "amount", "taxable_value", "total", "subtotal"}
CODES = {"hsn", "invoice_number"}
ARMS = {"today": "second reading of today", (False, False): "whole page, written normally", (False, True): "whole page, character by character",
        (True, False): "enlarged, written normally", (True, True): "enlarged, character by character"}


def value(kind: str, got, right: bool, truths: list, article: str | None, where: str) -> dict | None:
    """One value of the first reading, if a second look can speak about it."""
    if kind in CODES:
        return {"kind": kind, "got": plain(got), "right": right, "article": article, "where": where} if plain(got) else None
    v = number(got)
    if v is None or not right and kind != "quantity" and not any(_misread(abs(v), abs(t)) for t in truths if t is not None):
        return None
    return {"kind": kind, "got": abs(v), "right": right, "article": article, "where": where}


def receipt_values() -> dict[str, list[dict]]:
    from patram_trust.bill import flat
    from scripts.score_receipts import load, rows_of
    out = defaultdict(list)
    for split in ("validation", "test"):
        records, _, keys = load("cord", split)
        for r in records:
            f = flat(r["pred"])
            for k, (truth, verdict) in rows_of(r["pred"], keys[r["id"]])[0].items():
                kind = k.split(".")[-1]
                if kind in READ and verdict != "blank" and truth is not None:
                    name = f.get(re.sub(r"\.\w+$", ".name", k)) if k.startswith("items.") else None
                    out[r["id"]].append(value(kind, f[k], verdict == "right", [number(truth)], name, k))
    return out


def invoice_values() -> dict[str, list[dict]]:
    out = defaultdict(list)
    for run, data, prefix in (("day5/stress", "stress", ""), ("day5/stress_fresh", "stress_fresh", "fresh_")):
        for r in read_jsonl(ROOT / f"outputs/{run}/extract_raw.jsonl"):
            path = ROOT / f"data/{data}/labels/{r['id'].removeprefix(prefix)}.json"
            if r["id"].startswith("seen_") or not path.exists():
                continue
            pred = parse_json_answer(r["text"])
            for x in score_invoice(pred, json.loads(path.read_text(encoding="utf-8"))["ground_truth"]):
                kind = x["field"].split(".")[-1]
                if x["gold"] is None or x["pred"] is None or kind not in READ | CODES or x["field"] == "taxable_value":
                    continue
                name = None
                if x["field"].startswith("items."):
                    items = pred.get("items") or []
                    i = int(x["field"].split(".")[1])
                    name = items[i].get("description") if i < len(items) else None
                out[r["id"]].append(value(kind, x["pred"], x["verdict"] == "correct", [number(x["gold"])], name, x["field"]))
    return out


def bill_values(ids: set[str]) -> dict[str, list[dict]]:
    """The labelled lines of the pharmacy bills, judged as in score_bills.py."""
    from patram_trust.discover import NOT_MONEY, QTY, RATE
    from patram_trust.ledger import decide_ledger
    from scripts.score_bills import AMOUNT, OTHER, line_of, load
    out = defaultdict(list)
    for label, table, head, page in load("test"):
        if label["id"] not in ids:
            continue
        d, used = decide_ledger(table, head, page), set()
        for x in label["required"]:
            i = line_of(x, d["rows"], used)
            if i is None:
                continue
            used.add(i)
            for j, h in enumerate(d["columns"]):
                if QTY.search(h) and not re.search(r"(?i)disc|free|fr\b", h):
                    kind, truths = "quantity", [x["qty"]]
                elif AMOUNT.search(h) and not OTHER.search(h) and not RATE.search(h) and not NOT_MONEY.search(h) and h.strip().lower() != "value":
                    kind, truths = "amount", x["amounts"] or []
                else:
                    continue
                truths, v = [t for t in truths if t is not None], number(d["rows"][i][j])
                if truths and v is not None:
                    out[label["id"]].append(value(kind, v, any(abs(v - t) <= 0.011 for t in truths), truths, x["brand"], f"{x['brand']}, {h}"))
    return out


def shown(v: dict, text: str, spelled: bool) -> bool:
    """Does this answer show the value, on the line of its article?"""
    lines = [re.sub(r"[^\S\n]+", "", x) if spelled else x for x in re.sub(r"(?i)<br\s*/?>", " ", re.sub(r"(?i)</tr>", "\n", text)).splitlines()]
    if v["article"]:
        a = plain(v["article"])
        like = [max((SequenceMatcher(None, a, plain(x)[i:i + len(a)]).ratio() for i in range(max(1, len(plain(x)) - len(a) + 1))), default=0) for x in lines]
        if not like or max(like) < 0.7:
            return False
        lines = [part for i, x in enumerate(lines) if like[i] >= max(like) - 0.05 for part in lines[i:i + 1 + ("|" not in x)]]   # receipts: numbers may be below
    if v["kind"] in CODES:
        return any(v["got"] in ([plain(p) for p in re.split(r"[|\s]|</?t[dh][^>]*>", x)] if v["article"] else plain(x)) for x in lines)
    return any(abs(n - v["got"]) < 0.001 for x in lines for n in page_numbers(x))


def today(ids: set[str]) -> dict[str, str]:
    runs = ("day5/stress", "day5/stress_fresh", "day5/bills_test", "day5/cord_test", "day5/cord_validation")
    return {r["id"]: r["text"] for run in runs for r in read_jsonl(ROOT / f"outputs/{run}/markdown_raw.jsonl") if r["id"] in ids}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("answers", type=Path)
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    looks, kind_of, cut = defaultdict(list), {}, 0
    for r in read_jsonl(a.answers):
        looks[r["id"], (r["view"] != "page", r["spelled"])].append(r["text"])
        kind_of[r["id"]] = r["kind"]
        cut += bool(r.get("truncated"))
    ids = {i for i in kind_of if all(len(looks[i, arm]) == 1 + arm[0] for arm in ARMS if arm != "today")}       # finished pages only
    first, page = receipt_values() | invoice_values() | bill_values(ids), today(ids)
    c, rows = Counter(), []
    for i in sorted(ids):
        for v in filter(None, first[i]):
            seen = {arm: shown(v, page.get(i, ""), False) if arm == "today" else any(shown(v, t, arm[1]) for t in looks[i, arm]) for arm in ARMS}
            for group in (kind_of[i], "all"):
                c[group, v["right"], "n"] += 1
                for arm, s in seen.items():
                    c[group, v["right"], arm] += s
            if not v["right"]:
                rows.append((i, v["where"], v["got"], [ARMS[k] for k, s in seen.items() if s]))
    print(f"\nSecond-look trial: {len(ids)} pages that Patram had misread, {c['all', False, 'n']} misread values, {c['all', True, 'n']} right ones; {cut} answers cut off\n")
    groups = [g for g in ("all", "bill", "receipt", "invoice") if c[g, True, "n"]]
    print("| Asked again how | " + " | ".join(f"{g}: misreads repeated | {g}: right values confirmed" for g in groups) + " |\n|---|" + "---|---|" * len(groups))
    for arm, name in ARMS.items():
        print(f"| {name} | " + " | ".join(f"{c[g, False, arm]} of {c[g, False, 'n']} | {c[g, True, arm]} of {c[g, True, 'n']}" for g in groups) + " |")
    good = [arm for arm in ARMS if arm != "today" and 2 * c["all", False, arm] <= c["all", False, "today"] and c["all", True, arm] >= 0.9 * c["all", True, "today"]]
    best = min(good, key=lambda arm: c["all", False, arm], default=None)
    print("\nWorth building, by the rule fixed beforehand: " + (ARMS[best] if best else "none"))
    for r in rows if a.v else []:
        print(*r[:3], "| repeated by:", ", ".join(r[3]) or "none")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
