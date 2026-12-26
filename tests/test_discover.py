"""Template-free sums, on table readings Patram already gave us and on bills written out by hand. No GPU.

    python tests/test_discover.py

The tables come from Patram's page texts of the 350 made-up invoices (three layouts), whose lines we know. The hand-written ones
follow the columns of real trade bills: free pieces, discounts, tax on top.
"""
from __future__ import annotations

import copy
import json
import random
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import number  # noqa: E402
from patram_trust.discover import decide_table, table_of, values  # noqa: E402

RUNS = [("outputs/day2", "data/synth_clean"), ("outputs/day3/holdout", "data/synth_holdout"), ("outputs/day4/fresh_english", "data/synth_fresh")]
KIND = [(r"(?i)^(qty|quantity)", "quantity"), (r"(?i)^rate", "unit_price"), (r"(?i)taxable", "taxable_value")]
REAL = """| Qty. | Disc | Product | HSN | Pack | MRP | Rate | Amount | Taxable | GST% | GST Amt. | Net Amt. |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | | SHAMPOO A | 330510 | 60ML | 315.00 | 213.5600 | 213.56 | 209.29 | 18 | 37.68 | 246.97 |
| 9 | 3 | SHAMPOO B | 330510 | 60ML | 315.00 | 213.5600 | 1922.04 | 1883.60 | 18 | 339.04 | 2222.64 |
| 10 | 2 | TABLET C | 300490 | 10TAB | 157.65 | 112.6100 | 1126.10 | 1103.58 | 12 | 132.42 | 1236.00 |

Amount 3261.70 Discount 65.23 Total 3706.00"""


def judge(job) -> Counter:
    text, items, seed = job
    c, t = Counter(), table_of(text)
    if not t:
        return Counter(["no table"])
    cols, rows = t[0], [r for r in t[1] if values(r[0]) is not None]
    if len(rows) != len(items):
        return Counter(["lines missing"])
    names = {j: next((k for rx, k in KIND if re.search(rx, h)), None) for j, h in enumerate(cols)}
    if "taxable_value" not in names.values():
        names |= {j: "taxable_value" for j, h in enumerate(cols) if re.match(r"(?i)amount", h)}
    if seed is not None:                                             # misread one digit of one judged number
        rng, rows = random.Random(seed), copy.deepcopy(rows)
        spots = [(i, j) for i in range(len(rows)) for j, k in names.items() if k and values(rows[i][j])]
        i, j = rng.choice(spots)
        s = rows[i][j]
        at = rng.choice([n for n, ch in enumerate(s) if ch.isdigit()])
        rows[i][j] = s[:at] + rng.choice([d for d in "123456789" if d != s[at]]) + s[at + 1:]
    d = decide_table(cols, rows, text)
    c["paper blamed"] += bool(d["paper"])
    for (i, j), x in d["cells"].items():
        if names.get(j):
            gold = items[i][names[j]]
            c["accepted" if x["decision"] == "accept" else "held back", "right" if abs(number(x["value"]) - gold) < 0.005 else "wrong"] += 1
            c["repaired"] += x["value"] != x["read"]
    c["judged numbers"] += sum(1 for k in names.values() if k) * len(rows)
    c["pages"] += 1
    return c


def main() -> None:
    cols, rows = table_of(REAL)
    d = decide_table(cols, rows, REAL)
    print("found on a real layout:", *d["rules"], sep="\n   ")
    assert all(x["decision"] == "accept" for x in d["cells"].values()) and not d["paper"]
    bad = copy.deepcopy(rows)
    bad[1][8] = "1883.80"                                            # the first reading only: repaired
    x = decide_table(cols, bad, REAL)["cells"][1, 8]
    assert x["decision"] == "accept" and number(x["value"]) == 1883.6, x
    d = decide_table(cols, bad, REAL.replace("1883.60", "1883.80"))  # both readings: the paper
    assert d["cells"][1, 8]["decision"] == "review" and d["paper"], d
    print("wrong on the paper:", d["paper"][0]["why"])

    pages = [(r["text"], json.loads((ROOT / lab / f"labels/{r['id']}.json").read_text(encoding="utf-8"))["ground_truth"]["line_items"])
             for run, lab in RUNS for r in read_jsonl(ROOT / run / "markdown_raw.jsonl")]
    if pages:
        with ProcessPoolExecutor(6) as pool:
            for name, seeds in (("as Patram read them", [None]), ("one digit misread", range(4))):
                jobs = [(t, g, None if s is None else f"{s}{n}") for s in seeds for n, (t, g) in enumerate(pages)]
                c = sum(pool.map(judge, jobs, chunksize=16), Counter())
                print(name + ":", dict(c))
                assert c["accepted", "wrong"] <= 0.002 * c["accepted", "right"], c


if __name__ == "__main__":
    main()
