"""How sure are the first scores, what does each check add, and do simpler methods do as well? No GPU needed, about a minute.

    python scripts/rigour.py               # prints the tables and compares them with results/rigour.txt
    python scripts/rigour.py --publish     # writes results/rigour.txt

Everything here uses the rules as they were frozen before each test, on the saved answers.

Ranges    95%, by drawing whole documents again with replacement (2,000 times), because the values of one page are not independent. The stress pages are
          copies of a few invoices with different damage, so there the invoice is drawn, not the page. They say how much the scores would move with other
          documents of the same kind, not how they would look on another kind.
Bills     the same first scores counted by bill: how many need no person, how many are wrong with nobody told (printed by scripts/evaluate.py).
Ablation  one check at a time stops objecting, and everything else stays. A value it alone held back is then accepted.
Simpler   accept what both readings show; or accept what has a high token probability, with the cut-off that is best for it, chosen WITH the answers.
"""
from __future__ import annotations

import importlib
import json
import os
import random
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.first_scores import RULES, TESTS, day3, one  # noqa: E402

OUT = ROOT / "results/rigour.txt"
VARIANTS = {"full": "all checks", "sums": "without the sums", "second": "without the second reading (it also proves repairs)", "gstin": "without the GST number and state rules",
            "tokens": "without token probability", "repair": "without repairs", "look": "without the enlarged look (only the last two invoice tests had one)", "paper": "without the check for errors on the paper (it explains, the sums already hold back)"}
FAMILIES = {"GST invoices and credit notes": ["clean invoices, day 4", "Hindi", "stress", "fresh stress"], "Receipts": ["CORD v2 test", "SROIE test"],
            "100 new GST invoices, final rules": ["new invoices"], "84 GST invoices made by somebody else": ["outside invoices"],
            "250 new receipts, final rules": ["new receipts"]}
DRAWS = 2000


class Never(dict):
    def get(self, *_):
        return False


def switch_off(what: str) -> None:
    """Make one check stop objecting, in the frozen rules loaded in this process."""
    import patram_trust.bill as bill
    import patram_trust.checks as checks
    import patram_trust.decide as decide
    import patram_trust.locate as locate
    import patram_trust.paper as paper
    import patram_trust.signals as signals

    def put(name, new, *modules):
        found = [m for m in modules if hasattr(m, name)]
        if not found:                         # older rules had fewer checks; the newest must have them all
            assert "day5_bills" not in decide.__file__, name
            print("lacks", name)
        for m in found:
            setattr(m, name, new)
    if what == "sums":
        fine = lambda f: [signals.Equation("no sum is checked", [k for k in signals.Equation.values(f)], lambda x: True, lambda x, k: None)]  # noqa: E731
        put("equations", fine, signals, decide, locate, paper)
        put("words_flag", lambda *_: {"grand_total": False}, decide, checks, locate)
        put("sums", lambda f: [], bill)
        put("_vouched", lambda f, page: {k for k, v in f.items() if k.split(".")[-1] not in (*bill.HEAD, "name", "quantity") and bill.number(v) is not None}, bill)
    if what == "second":
        put("agreement_flags", lambda *_: Never(), decide)
        put("in_total", lambda *_: None, decide)
    if what == "gstin":
        put("check_gstin", lambda *_: None, checks)
        put("gstins_by_place", lambda *_: ([], []), checks)
        put("rule_flags", lambda *_: {}, checks)
    if what == "tokens":
        put("token_probs", lambda rec: {}, decide)
    if what == "repair":
        old = decide.check_page
        put("check_page", lambda *a: {k: c | ({"status": "suspect", "value": c["read"]} if c["status"] == "repaired" else {}) for k, c in old(*a).items()}, decide)
        put("_repair", lambda *_: {}, bill)
    if what == "paper":
        put("paper_errors", lambda *_: [], decide, checks)


def copy_of(answer: dict | None) -> str:
    """A second reading of a receipt that never objects: the first answer, written as lines."""
    import patram_trust.bill as bill
    f, lines = bill.flat(answer), {}
    for k, v in f.items():
        if v is not None:
            lines.setdefault(k.rsplit(".", 1)[0], []).append(str(v))
    return "\n".join(" ".join(x) for x in lines.values())


def child(test: str, what: str) -> None:
    """One test with one check switched off. Prints {page: [values, wrong from Patram, accepted, wrong among them]} and every value for the simple methods."""
    import patram_trust
    patram_trust.__path__ = [str(RULES / TESTS[test][1]), str(ROOT / "patram_trust")]
    pages: dict[str, list] = {}
    blank: dict[str, int] = {}
    person: dict[str, bool] = {}       # is anything on the page marked, with or without an answer key
    simple: list[tuple] = []
    if test == "clean invoices, day 3":
        found: dict[str, Counter] = {}
        day3(found)
        for i, c in found.items():
            pages[i] = [sum(v for k, v in c.items() if isinstance(k, str)), c["plain wrong"], c["accept", True] + c["accept", False], c["accept", False]]
            blank[i] = c["plain blank"]
            person[i] = c["review", True] + c["review", False] > 0                 # no page decision yet on that day
        print(json.dumps({"pages": pages, "blank": blank, "person": person, "simple": []}))
        return
    import patram_trust.bill as bill
    import patram_trust.signals as signals
    import scripts.evaluate as evaluate
    import scripts.score_receipts as receipts
    import scripts.score_stress as stress
    switch_off(what)
    asked: dict = {}
    receipt = test in ("CORD v2 test", "SROIE test", "new receipts")

    def watch(old):
        def go(rec, text=None, more=(), *look):
            asked.update(rec=rec, text=text, more=more)
            if receipt:
                return old(rec, copy_of(rec) if what == "second" else text, None if what == "tokens" else more)
            return old(rec, " " if what == "second" else text, [] if what == "second" else more, *(() if what == "look" else look))
        return go
    outside = [importlib.import_module("scripts.score_outside")] if test == "outside invoices" else []          # older rules lack what it needs
    for module in (evaluate, stress, *outside):
        module.decide = watch(module.decide)
    receipts.decide_bill = watch(receipts.decide_bill)
    count = evaluate.count_page

    def counted(c, pid, rows, right, d):
        mine = Counter()
        silent = count(mine, pid, rows, right, d)
        c.update(mine)
        pages[pid] = [len(rows), mine["plain wrong"], mine["accept", True] + mine["accept", False], mine["accept", False]]
        blank[pid] = mine["plain blank"]
        person[pid] = d["page"] != "accept"
        if what == "full":
            text = asked["text"] or ""
            if receipt:
                probs, words, numbers = asked["more"] or {}, " " + bill._text(text) + " ", bill.page_numbers(text)
                f = bill.flat(asked["rec"])
                differs = {k: bill.plain(v) not in bill.plain(text) if k in bill.HEAD else f" {bill._text(v)} " not in words if k.endswith("name")
                           else bill.number(v) is None or abs(bill.number(v)) not in numbers for k, v in f.items() if v is not None}
            else:
                probs, differs = signals.token_probs(asked["rec"]) if asked["rec"].get("tokens") else {}, signals.agreement_flags(asked["rec"].get("pred"), text)
            for k, (_, plain) in rows.items():
                if plain == "blank":
                    simple.append((None, False, False, pid))
                else:                  # a value that is not on the page and was not given is accepted by every method, ours too
                    given = k in d["fields"]
                    simple.append((round((probs.get(k) or {}).get("min", 0.0), 4) if given else 1.0, not differs.get(k, False), plain == "right", pid))
        return silent
    for module in (evaluate, receipts, stress, *outside):
        module.count_page = counted
    one(test)
    print(json.dumps({"pages": pages, "blank": blank, "person": person, "simple": simple}))


def start(job: tuple[str, str]) -> dict:
    r = subprocess.run([sys.executable, __file__, "--child", *job], cwd=ROOT, capture_output=True, encoding="utf-8", env=os.environ | {"PYTHONUTF8": "1"})
    if r.returncode:
        raise SystemExit(f"{job}:\n{r.stderr}")
    return json.loads(r.stdout.splitlines()[-1]) | {"lacks": [x[6:] for x in r.stdout.splitlines() if x.startswith("lacks ")]}


def documents(test: str, pages: dict[str, list]) -> list[list[int]]:
    """The counts per document: stress pages made from the same invoice belong together."""
    out: dict[str, list[int]] = {}
    for pid, n in pages.items():
        key = re.search(r"-(\d\d)(-blur)?$", pid)[1] if "stress" in test else pid
        out[key] = [a + b for a, b in zip(out.get(key, [0] * 4), n)]
    return list(out.values())


def measures(rows: list[list[int]]) -> list[float]:
    """Share accepted, share right among accepted, share of Patram's wrong values that did not get through."""
    n, wrong, acc, silent = map(sum, zip(*rows))
    return [acc / n, 1 - silent / acc if acc else 1.0, 1 - silent / wrong if wrong else 1.0]


def ranges(groups: list[list[list[int]]]) -> list[tuple[float, float]]:
    rng, found = random.Random(1), []
    for _ in range(DRAWS):
        found.append(measures([x for g in groups for x in rng.choices(g, k=len(g))]))
    return [(sorted(x)[int(0.025 * DRAWS)], sorted(x)[int(0.975 * DRAWS)]) for x in zip(*found)]


def best_cut(rows: list[tuple], most: float) -> tuple[int, int]:
    """(accepted, wrong) for the lowest token probability cut-off whose share of wrong values stays within `most`."""
    best, n, wrong, items = (0, 0), 0, 0, sorted((r for r in rows if r[0] is not None), key=lambda r: -r[0])
    for i, (p, _, ok, *_) in enumerate(items):
        n, wrong = n + 1, wrong + (not ok)
        if (i + 1 == len(items) or items[i + 1][0] != p) and wrong / n <= most:
            best = (n, wrong)
    return best


def tables() -> str:
    from scripts.saved import unpack
    unpack()
    ablated = [t for ts in FAMILIES.values() for t in ts]
    jobs = [("clean invoices, day 3", "full")] + [(t, v) for t in ablated for v in VARIANTS]
    with ThreadPoolExecutor(6) as pool:
        got = dict(zip(jobs, pool.map(start, jobs)))
    out = ["HOW SURE ARE THE FIRST SCORES? 95% ranges, documents drawn again with replacement", "",
           "| Test | documents | accepted without a person | right among accepted | Patram's wrong values stopped |", "|---|---|---|---|---|"]
    groups = {t: documents(t, got[t, "full"]["pages"]) for t in TESTS}
    cell = lambda x, r: f"{x:.1%} ({r[0]:.1%} to {r[1]:.1%})"  # noqa: E731
    for t, g in groups.items():
        out.append(f"| {TESTS[t][0]} | {len(g)} | " + " | ".join(map(cell, measures(g), ranges([g]))) + " |")
    out.append(f"| All | {sum(map(len, groups.values()))} | " + " | ".join(map(cell, measures(sum(groups.values(), [])), ranges(list(groups.values())))) + " |")

    out += ["", "WHAT DOES EACH CHECK ADD? One at a time stops objecting; the 100 clean invoices of day 3 are left out, their rules had no accept or review yet", "",
            "| | " + " | ".join(f"{f}: accepted | wrong among them" for f in FAMILIES) + " |", "|---|" + "---|---|" * len(FAMILIES)]
    total = lambda f, v: [sum(x) for x in zip(*(p for t in FAMILIES[f] for p in got[t, v]["pages"].values()))]  # noqa: E731
    for v, name in VARIANTS.items():
        same = [v != "full" and total(f, v) == total(f, "full") for f in FAMILIES]
        out.append(f"| {name} | " + " | ".join("no change | no change" if s else f"{total(f, v)[2] / total(f, v)[0]:.1%} | {total(f, v)[3]}" for f, s in zip(FAMILIES, same)) + " |")

    lacks = {TESTS[t][1]: x for t in ablated for x in [sorted({n for v in VARIANTS for n in got[t, v]["lacks"]})] if x}
    out += ["", "Not yet in the rules of that day, so nothing to switch off: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in sorted(lacks.items()))]
    out += ["", "DO SIMPLER METHODS DO AS WELL? Same answers", "", "| | " + " | ".join(f"{f}: accepted | wrong among them" for f in FAMILIES) + " |",
            "|---|" + "---|---|" * len(FAMILIES)]
    rows = {f: [tuple(x) for t in FAMILIES[f] for x in got[t, "full"]["simple"]] for f in FAMILIES}
    line = lambda name, pick: out.append(f"| {name} | " + " | ".join(  # noqa: E731
        f"{pick(f)[0] / len(rows[f]):.1%} | {pick(f)[1]} ({pick(f)[1] / max(pick(f)[0], 1):.1%})" for f in FAMILIES) + " |")
    line("our checks", lambda f: tuple(total(f, "full")[2:]))
    line("Patram alone, everything accepted", lambda f: (sum(r[0] is not None for r in rows[f]), sum(r[0] is not None and not r[2] for r in rows[f])))
    line("both readings show it", lambda f: (sum(r[1] for r in rows[f]), sum(r[1] and not r[2] for r in rows[f])))
    line("token probability, best cut-off for our share of wrong values", lambda f: best_cut(rows[f], total(f, "full")[3] / total(f, "full")[2]))
    for f in FAMILIES:
        assert total(f, "full")[0] == len(rows[f])
    return "\n".join(out) + "\n"


def outcome(asked: bool, wrong: bool, empty: bool) -> str:
    """One bill. Something left empty asks nobody by itself: a person is asked only if something is marked."""
    return "asked" if asked else "bad" if wrong else "empty" if empty else "good"


def bills_of(got: dict) -> tuple[Counter, Counter]:
    """Bills of one test by outcome(): (with our checks, Patram alone). "also": a person is asked and a wrong value got through as well."""
    ours, alone = Counter(), Counter()
    for pid, (_, wrong, _, silent) in got["pages"].items():
        ours[outcome(got["person"][pid], silent > 0, got["blank"][pid] > 0)] += 1
        ours["also"] += got["person"][pid] and silent > 0
        alone[outcome(False, wrong > 0, got["blank"][pid] > 0)] += 1
    return ours, alone


def by_bill(values: list[tuple], keep) -> Counter:
    """The same for a simpler method. values: the "simple" list of child(); keep: whether the method accepts a value."""
    bills: dict[str, list[bool]] = {}
    for r in values:
        b = bills.setdefault(r[3], [False, False, False])              # held back, wrong accepted, left empty
        if r[0] is None:
            b[2] = True
        elif keep(r):
            b[1] |= not r[2]
        else:
            b[0] = True
    return Counter(outcome(*b) for b in bills.values())


def whole_bills() -> None:
    """The first scores counted by bill, not by value. A bill is one page or document as Patram read it: a damaged copy counts by itself."""
    with ThreadPoolExecutor(6) as pool:
        got = dict(zip(TESTS, pool.map(start, [(t, "full") for t in TESTS])))
    print("\n\nWHOLE BILLS: the first scores again, counted by bill and not by value. Not a new test: all of these have been seen since their first score.\n"
          "A bill is one page or document as read, so every damaged copy counts by itself (the ranges of scripts/rigour.py draw those together: 1,091).\n"
          "A person is asked when anything on the page is marked. On receipts that includes values with no answer key, and \"all right\" can only mean that\n"
          "every value with an answer key is right.\n\n"
          "| Test, first score | bills | no person needed, all right | no person asked, yet something wrong | a person is asked (of these, a wrong value also got through) | "
          "nothing marked, nothing wrong, something left empty | Patram alone: all right | something wrong | nothing wrong, something left empty |\n"
          "|---|---|---|---|---|---|---|---|---|")
    total, total_alone, values = Counter(), Counter(), Counter()
    for t, g in got.items():
        for size, wrong, _, silent in g["pages"].values():
            values.update(values=size, plain=wrong, silent=silent)
        ours, alone = bills_of(g)
        total += ours
        total_alone += alone
        print(bill_line(TESTS[t][0], ours, alone))
    print(bill_line("All", total, total_alone))
    assert values == Counter(values=23832, plain=1054, silent=185), values            # the published totals, or the count is not of the same thing

    new = got["new invoices"]
    rows = new["simple"]
    acc, silent = (sum(p[i] for p in new["pages"].values()) for i in (2, 3))
    n = best_cut(rows, silent / acc)[0]                                  # the token probability at which best_cut stops, for our share of wrong values
    cut = sorted((r[0] for r in rows if r[0] is not None), reverse=True)[n - 1] if n else 2.0
    ours, alone = bills_of(new)
    print("\nOnly the 100 new invoices are set beside simpler methods: on receipts our checks also mark values with no answer key, which those methods never decide.\n\n"
          "| Whole bills, 100 new invoices | no person, all right | no person, something wrong | nothing wrong, something left empty | a person is asked |\n"
          "|---|---|---|---|---|")
    for name, c in (("Patram alone, everything accepted", alone),
                    ("Accept what both readings show", by_bill(rows, lambda r: r[1])),
                    ("Accept by token probability, cut-off set to our share of errors (chosen with the answers)", by_bill(rows, lambda r: r[0] >= cut)),
                    ("**Our checks**", ours)):
        print(f"| {name} | {c['good']} | {c['bad']} | {c['empty']} | {c['asked']} |")


def bill_line(name: str, ours: Counter, alone: Counter) -> str:
    n = sum(alone.values())
    share = lambda c, k: f"{c[k]} ({c[k] / n:.0%})"  # noqa: E731
    return (f"| {name} | {n:,} | {share(ours, 'good')} | **{ours['bad']}** | {share(ours, 'asked')}, {ours['also']} | {ours['empty']} | "
            f"{share(alone, 'good')} | {alone['bad']} | {alone['empty']} |")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["--child"]:
        child(*sys.argv[2:4])
    else:
        text = tables()
        print(text)
        if "--publish" in sys.argv:
            OUT.write_text(text, encoding="utf-8", newline="\n")
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("Same as results/rigour.txt." if same else "NOT the same as results/rigour.txt.")
        sys.exit(not same)
