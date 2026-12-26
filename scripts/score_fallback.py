"""What if the reader sends no token probabilities? The two final tests again, with today's rules, with and without them.

    python scripts/score_fallback.py        # 100 new invoices and 250 new receipts, from Patram's saved answers; no GPU

Some servers leave them out. patram_trust/api.py then marks every answer as hesitant, so what no sum confirms goes to a person. This measures the price of that.
"""
from __future__ import annotations

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.api import UNSURE  # noqa: E402
from patram_trust.bill import decide_bill  # noqa: E402
from patram_trust.decide import decide  # noqa: E402
from patram_trust.signals import token_probs  # noqa: E402


def bare(rec: dict) -> dict:
    """The answer as patram_trust/api.py hands it over when the server sent only text."""
    return {**rec, "tokens": [rec["text"]], "logprobs": [UNSURE], "alternatives": {}}


def job(x) -> Counter:
    kind, how, *a = x
    c = Counter()
    if kind == "invoices":
        from scripts.evaluate import count_page
        from scripts.score_stress import field_rows
        pid, rec, text, again, look, lab, _ = a
        rec = rec if how else bare(rec)
        d, n = decide(rec, text, again, look), Counter()
        rows, right = field_rows(rec, d, lab["ground_truth"])
        c["wrong"] = len(count_page(n, pid, rows, right, d))
        c["values"], c["accepted"] = sum(v for k, v in n.items() if isinstance(k, str)), n["accept", True] + n["accept", False]
        return c
    from scripts.score_receipts import rows_of, same
    rec, page, key = a
    d = decide_bill(rec["pred"], page, token_probs(rec if how else bare(rec)))
    for k, (truth, plain) in rows_of(rec["pred"], key)[0].items():
        got = d["fields"].get(k)
        accepted = plain != "blank" and d["page"] != "abstain" and bool(got) and got["decision"] == "accept"
        c += Counter(values=1, accepted=accepted, wrong=accepted and not (truth is not None and same(k.split(".")[-1], got["value"], truth)))
    return c


def main() -> None:
    from scripts.score_enlarged import unread_invoices
    from scripts.score_unread_receipts import SETS, load
    jobs = [("invoices", how, *p) for how in (True, False) for p in unread_invoices()]
    for name in SETS:
        records, pages, keys = load(name)
        jobs += [("receipts", how, r, pages.get(r["id"]) or "", keys[r["id"]]) for how in (True, False) for r in records]
    c: dict = {}
    with ProcessPoolExecutor(6) as pool:
        for x, n in zip(jobs, pool.map(job, jobs, chunksize=20)):
            c[x[0], x[1]] = c.get((x[0], x[1]), Counter()) + n
    print("\nIf the reader sends no token probabilities (today's rules, pages seen before)\n\n| | values | accepted with them | wrong among them | accepted without | wrong among them |\n|---|---|---|---|---|---|")
    for k, words in (("invoices", "100 new GST invoices"), ("receipts", "250 new receipts")):
        a, b = c[k, True], c[k, False]
        print(f"| {words} | {a['values']} | {a['accepted'] / a['values']:.1%} | {a['wrong']} | {b['accepted'] / b['values']:.1%} | {b['wrong']} |")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
