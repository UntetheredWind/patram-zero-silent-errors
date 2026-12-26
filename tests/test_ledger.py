"""Real trade bills with planted misreads: does a wrong digit get through? No GPU.

    python tests/test_ledger.py [-v]

Takes Patram's readings of the 33 development bills and changes one digit of one number that a sum speaks for: first in the
table answer only, then in the page text as well (the same misreading twice, the hard case).
"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.bill import number  # noqa: E402
from patram_trust.discover import values  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from patram_trust.ledger import align, decide_ledger  # noqa: E402
from scripts.score_bills import load  # noqa: E402

SEEDS = 12


def bill(job) -> tuple[Counter, list]:
    label, table, head, page = job
    c, missed = Counter(), []
    clean = decide_ledger(table, head, page)
    sure = [x for x, v in clean["cells"].items() if v["decision"] == "accept" and values(v["value"]) and v["value"] == v["read"]
            and values(clean["rows"][x[0]][x[1]]) is not None]
    a = parse_json_answer(table)
    if not sure or clean["source"] != "JSON" or len(a["rows"]) != len(clean["rows"]):
        return c, missed
    for seed in range(SEEDS):
        rng = random.Random(f"{seed}{label['id']}")
        i, j = rng.choice(sure)
        old = str(clean["cells"][i, j]["value"])
        at = rng.choice([k for k, ch in enumerate(old) if ch.isdigit()])
        new = old[:at] + rng.choice([d for d in "0123456789" if d != old[at]]) + old[at + 1:]
        row = list(a["rows"][i].values()) if isinstance(a["rows"][i], dict) else a["rows"][i]
        spots = [k for k, v in enumerate(row) if str(v) == old]
        if len(spots) != 1 or number(new) == number(old):
            continue
        bad = json.dumps({**a, "rows": [[new if (r, k) == (i, spots[0]) else v for k, v in enumerate(x.values() if isinstance(x, dict) else x)]
                                        for r, x in enumerate(a["rows"])]})
        for both in (False, True):
            d = decide_ledger(bad, head, re.sub(rf"(?<![\d.,]){re.escape(old)}(?![\d.,])", new, page) if both else page)
            got = d["cells"].get((i, j)) if d["columns"] == clean["columns"] else None
            right = got is not None and number(got["value"]) == number(old)
            what = "held back" if got is None or got["decision"] != "accept" else "right in the end" if right else "MISSED"
            c["twice" if both else "once", what] += 1
            if what == "MISSED":
                missed.append(("twice" if both else "once", label["id"], clean["columns"][j], old, new, d["rules"]))
    return c, missed


def main() -> None:
    cols, rows = align(["Qty/Fr", "Item", "MRP", "Rate", "GST% GST Amt.", "Net Amt."], [["10+2", "A", "x", "5.00", "4.00", "12", "4.80", "44.80"]])
    assert cols == ["Qty", "Free", "Item", "MRP", "Rate", "GST%", "GST Amt.", "Net Amt."] and rows == [["10", "2", "A x", "5.00", "4.00", "12", "4.80", "44.80"]], (cols, rows)
    if not (ROOT / "outputs/day5/bills_dev/table_raw.jsonl").exists():
        print("ok: columns line up (no readings of real bills here)")
        return
    c, missed = Counter(), []
    with ProcessPoolExecutor(6) as pool:
        for x, m in pool.map(bill, load("dev"), chunksize=3):
            c, missed = c + x, missed + m
    for how in ("once", "twice"):
        n = sum(v for k, v in c.items() if k[0] == how)
        print(f"one digit misread {how}: {n} planted,", {k[1]: v for k, v in c.items() if k[0] == how})
        assert n > 100
    for m in missed if "-v" in sys.argv else []:
        print(*m, sep=" | ")
    assert c["once", "MISSED"] <= 0.03 * sum(v for k, v in c.items() if k[0] == "once"), missed


if __name__ == "__main__":
    main()
