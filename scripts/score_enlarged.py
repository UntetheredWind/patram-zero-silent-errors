"""What does the enlarged second look (patram_trust/look.py) change in the decisions? On seen pages to choose the rules, then once on unread ones.

    python scripts/score_enlarged.py design      # outputs/day7/design_raw.jsonl: pages scored before
    python scripts/score_enlarged.py unread -v   # outputs/day7/unread_invoices.jsonl: 100 new invoices, once, with the rules frozen

Written before the answers of either run were seen. How the design pages decide, fixed beforehand:

Invoices   The look may object to an accepted value that no sum contains: invoice number, date, HSN code, description. It keeps that right for a kind of value
           only if it stops at least 1 misread for every 5 right values it sends to a person. All pages on which today's rules let such a misread through
           were read, but only every third of the others, so right values from those count three times. A kind with no misread to stop keeps the look if
           it holds back at most 2% of its right values: it then costs little, and we cannot tell what it is worth.
           "The paper is wrong" is said only if the look shows the same numbers. That stays if at least 3 of 4 bills that really are wrong are still named.
Receipts   Four ways: the page as text as second reading (today); none; the enlarged look instead; the look only where a sum or a quantity is in doubt.
           Taken is the one that lets the fewest misreads through; among those within one misread of it, the one that accepts most; within one point of
           that, the quickest.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.decide import LOOKED, decide  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from scripts.evaluate import count_page  # noqa: E402
from scripts.score_stress import field_rows  # noqa: E402

GROUPS = {"clean": "No damage", "blur": "Blur", "photocopy": "Photocopy", "skew": "Skew, straightened", "misprint": "Wrong numbers on the paper", "hidden": "Hidden instruction", "awkward": "Awkward page"}


def design_invoices() -> list[tuple]:
    """(id, record, page text, re-reads, look, label, weight)"""
    from scripts.score_fresh import FRESH, KEYS, jobs
    from scripts.score_stress import DATA, RUN, load
    look = defaultdict(list)
    for r in read_jsonl(ROOT / "outputs/day7/design_raw.jsonl"):
        if r["kind"] == "invoice":
            look[r["id"]].append(r)
    asked = {j["id"]: j for j in json.loads((ROOT / "outputs/day7/look_design_jobs.json").read_text(encoding="utf-8")) if j["kind"] == "invoice"}
    saved = [("", j) for j in load(ROOT / RUN, ROOT / DATA)] + [("fresh_", j) for j in jobs(ROOT / FRESH, "fresh_", ROOT / KEYS)]
    out = []
    for prefix, (rec, text, again, lab) in saved:
        i = prefix + rec["id"]
        if i in look:
            out.append((i, rec, text, again, look[i], lab, 1 if asked[i]["slip"] or asked[i]["totals"] else 3))
    return out


def unread_invoices() -> list[tuple]:
    out = []
    for r in read_jsonl(ROOT / "outputs/day7/unread_invoices.jsonl"):
        a, lab = r["reading"]["answers"], json.loads((ROOT / f"data/unread_invoices/labels/{r['id']}.json").read_text(encoding="utf-8"))
        out.append((r["id"], {**a["extract"], "id": r["id"], "pred": parse_json_answer(a["extract"]["text"])}, a["markdown"]["text"], r["reading"]["rereads"], r["reading"]["look"], lab, 1))
    return out


def invoices(pages: list[tuple], verbose: bool, weighted: bool) -> None:
    c, held, paper, notes = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter), []
    for pid, rec, text, again, look, lab, weight in pages:
        old, new = decide(rec, text, again), decide(rec, text, again, look)
        for name, d in (("without", old), ("with", new)):
            rows, right = field_rows(rec, d, lab["ground_truth"])
            for g in (GROUPS[lab["condition"]], "All"):
                silent = count_page(c[name, g], pid, rows, right, d)
                c[name, g]["pages", d["page"]] += 1
            notes += [(name, *s) for s in silent]
        wrong = lab["condition"] == "misprint" and lab["strength"] in ("total", "line")
        for name, d in (("without", old), ("with", new)):
            paper["wrong on the paper" if wrong else "nothing wrong with the sums"][name] += any("gives" in w or "that makes" in w or "add up" in w or "must be equal" in w for w in d["paper"])
        paper["wrong on the paper" if wrong else "nothing wrong with the sums"]["pages"] += 1
        rows, right = field_rows(rec, old, lab["ground_truth"])
        for k, f in old["fields"].items():
            kind = k.split(".")[-1]
            if kind in LOOKED and f["decision"] == "accept" and old["page"] != "abstain" and k in rows:
                ok = bool(right(k, f["value"]))
                stopped = new["fields"][k]["decision"] != "accept" or new["page"] == "abstain"
                held[kind][ok, stopped] += weight if ok else 1
                if verbose and stopped:
                    notes.append(("held, right" if ok else "held, WRONG", pid, k, f["value"]))
    print(f"\nGST invoices: {len(pages)} pages\n\n| Page | pages | values | wrong from Patram | accepted without the look | wrong among them | accepted with it | wrong among them |\n|---|---|---|---|---|---|---|---|")
    for g in [*GROUPS.values(), "All"]:
        a, b = c["without", g], c["with", g]
        n = sum(v for k, v in a.items() if isinstance(k, str))
        if n:
            both = [f"{(x['accept', True] + x['accept', False]) / n:.1%} | {x['accept', False]}" for x in (a, b)]
            print(f"| {g} | {sum(v for k, v in a.items() if k[0] == 'pages')} | {n} | {a['plain wrong']} | {both[0]} | {both[1]} |")
    print("\n| Accepted values no sum contains" + (" (right ones weighted)" if weighted else "") + " | wrong | of those stopped by the look | right | of those sent to a person |\n|---|---|---|---|---|")
    for k in LOOKED:
        h = held[k]
        print(f"| {k} | {h[False, True] + h[False, False]} | {h[False, True]} | {h[True, True] + h[True, False]} | {h[True, True]} |")
    print("\n| Bills | pages | said to be wrong without the look | with it |\n|---|---|---|---|")
    for k, p in paper.items():
        print(f"| {k} | {p['pages']} | {p['without']} | {p['with']} |")
    for x in notes if verbose else []:
        print(*x, sep=" | ")


def receipts(verbose: bool) -> None:
    from patram_trust.bill import decide_bill, flat, sums
    from patram_trust.look import as_page
    from patram_trust.signals import token_probs
    from scripts.score_receipts import load, rows_of, same
    look = defaultdict(list)
    for r in read_jsonl(ROOT / "outputs/day7/design_raw.jsonl"):
        if r["kind"] == "receipt":
            look[r["id"]].append(r)
    records, pages, keys = load("cord", "validation")
    took = {k: {r["id"]: r["seconds"] for r in read_jsonl(ROOT / f"outputs/day5/cord_validation/{k}_raw.jsonl")} for k in ("bill", "markdown")}
    c, notes, asked = defaultdict(Counter), [], 0
    for rec in records:
        i = rec["id"]
        if i not in look:
            continue
        f, probs, seen = flat(rec["pred"]), token_probs(rec), sum(r["seconds"] for r in look[i])
        near = as_page([r["text"] for r in look[i]])
        proven = {k for s in sums(f) if s["holds"] for k in s["fields"]}
        alone = [k for s in sums(f) if s["holds"] and len({f[k] for k in s["fields"]}) == 1 for k in s["fields"]]      # "one item, so item = total"
        doubt = bool(alone) or any(v is not None and k.split(".")[-1] not in ("name", "seller_name", "seller_address", "date") and k not in proven for k, v in f.items()) or any(not s["holds"] for s in sums(f))
        asked += doubt
        first = took["bill"][i]
        for name, d, seconds in (("page as text (today)", decide_bill(rec["pred"], pages.get(i), probs), first + took["markdown"][i]),
                                 ("no second reading", decide_bill(rec["pred"], None, probs), first),
                                 ("enlarged look instead", decide_bill(rec["pred"], near, probs, True), first + seen),
                                 ("enlarged look only in doubt", decide_bill(rec["pred"], near if doubt else None, probs, True), first + (seen if doubt else 0))):
            rows, _ = rows_of(rec["pred"], keys[i])
            silent = count_page(c[name], i, rows, lambda k, v: rows[k][0] is not None and same(k.split(".")[-1], v, rows[k][0]), d)
            c[name]["seconds"] += seconds
            c[name]["pages"] += 1
            c[name]["numbers"] += sum(not any(k in str(x) for k in ("name", "address", "date")) for x in silent)
            notes += [(name, *s) for s in silent]
    print("\nReceipts, CORD design set: which second reading?\n\n| Second reading | receipts | values | accepted | wrong among them | of those numbers | seconds per receipt |\n|---|---|---|---|---|---|---|")
    for name, x in c.items():
        n = sum(x[k] for k in ("plain right", "plain wrong", "plain blank"))
        print(f"| {name} | {x['pages']} | {n} | {(x['accept', True] + x['accept', False]) / n:.1%} | {x['accept', False]} | {x['numbers']} | {x['seconds'] / x['pages']:.0f} |")
    print(f"\nIn doubt: {asked} receipts")
    for x in notes if verbose else []:
        print(*x, sep=" | ")


def design(verbose: bool = False) -> None:
    print("\nThe enlarged second look, on the pages used to choose the rules (seen before; not a test)")
    invoices(design_invoices(), verbose, True)
    receipts(verbose)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    design("-v" in sys.argv) if sys.argv[1] == "design" else invoices(unread_invoices(), "-v" in sys.argv, False)
