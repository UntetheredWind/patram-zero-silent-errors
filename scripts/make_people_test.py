"""The test with people: is checking only the marked values faster than checking everything, and do more errors stay in?

    python scripts/make_people_test.py            # -> docs/people_test/index.html, one file that runs in any browser without internet

Needs the pages and answers of the 100 new invoices (data/unread_invoices, outputs/day7). The right answers are not in the file.
"""
from __future__ import annotations

import base64
import io
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.document import judge  # noqa: E402
from patram_trust.finish import settle  # noqa: E402
from scripts.score_enlarged import unread_invoices  # noqa: E402
from scripts.score_stress import field_rows  # noqa: E402

OUT = ROOT / "docs/people_test/index.html"
EACH = {"clean": 1, "blur": 2, "photocopy": 2}              # bills of each kind in each half
CHANGED_SINCE = {"unread-036", "unread-090"}                # our rules were changed because of these two pages
PRACTICE = {"all": "unread-074", "marked": "unread-064"}


def halves() -> tuple[list[str], list[str]]:
    """Two sets of five bills, drawn by chance. Every bill has at least one value Patram read wrong; at most 36 values, to keep it short."""
    pool: dict[str, list] = {}
    for pid, rec, _, _, _, lab, _ in unread_invoices():
        rows, _ = field_rows(rec, {"fields": {}}, lab["ground_truth"])
        wrong = sum(v == "wrong" for _, v in rows.values())
        if lab["condition"] in EACH and wrong and len(rows) <= 36 and pid not in CHANGED_SINCE | set(PRACTICE.values()):
            pool.setdefault(lab["condition"], []).append((pid, wrong, len(rows)))
    rng = random.Random(1)
    while True:                                             # the first draw in which both halves are about equally hard
        a, b = [], []
        for kind, n in EACH.items():
            x = rng.sample(pool[kind], 2 * n)
            a, b = a + x[:n], b + x[n:]
        if abs(sum(x[1] for x in a) - sum(x[1] for x in b)) <= 1 and abs(sum(x[2] for x in a) - sum(x[2] for x in b)) <= 8:
            rng.shuffle(a)
            rng.shuffle(b)
            return [x[0] for x in a], [x[0] for x in b]


def picture(pid: str) -> str:
    page = Image.open(next((ROOT / "data/unread_invoices/images").glob(f"{pid}.*"))).convert("RGB")
    page.thumbnail((1500, 2000))
    out = io.BytesIO()
    page.save(out, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


def bills(ids: list[str]) -> dict[str, dict]:
    """What Patram read, and what our checks make of it."""
    out = {}
    for r in read_jsonl(ROOT / "outputs/day7/unread_invoices.jsonl"):
        if r["id"] in ids:
            rows = [{"key": x["key"], "field": x["field"], "read": x["read"], "ours": x["value"], "open": x["by"] is None, "why": x["why"]} for x in settle(r["reading"], {})]
            assert judge(r["reading"])["page"] != "abstain", r["id"]
            out[r["id"]] = {"image": picture(r["id"]), "rows": rows}
    return out


def main() -> None:
    a, b = halves()
    data = {"halves": {"X": a, "Y": b}, "practice": PRACTICE, "bills": bills([*a, *b, *PRACTICE.values()])}
    page = (ROOT / "scripts/people_test.html").read_text(encoding="utf-8")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")), encoding="utf-8", newline="\n")
    for name, ids in data["halves"].items():
        rows = [r for i in ids for r in data["bills"][i]["rows"]]
        print(f"half {name}: {', '.join(ids)}: {len(rows)} values, {sum(r['open'] for r in rows)} marked")
    print(f"{OUT.relative_to(ROOT)} {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
