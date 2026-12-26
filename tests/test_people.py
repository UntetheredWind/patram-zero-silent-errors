"""The test with people: the file asks the right things, gives nothing away, and the scoring is fair. No GPU.

    python tests/test_people.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.signals import fields_of  # noqa: E402
from scripts.score_people import person, wrong_values  # noqa: E402

GOLD = lambda pid: fields_of(json.loads((ROOT / f"data/unread_invoices/labels/{pid}.json").read_text(encoding="utf-8"))["ground_truth"])  # noqa: E731


def main() -> None:
    page = (ROOT / "docs/people_test/index.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r"^const DATA = (\{.*\});$", page, re.M)[1])
    x, y = data["halves"]["X"], data["halves"]["Y"]
    assert len({*x, *y, *data["practice"].values()}) == 12 and len(x) == len(y) == 5
    assert "ground_truth" not in page and "http" not in page.replace("http://www.w3.org", ""), "no answers, no internet"
    wrong = {}
    for half in (x, y):
        for way, which in (("all", "read"), ("marked", "ours")):
            found = [wrong_values(p, {r["key"]: r[which] for r in data["bills"][p]["rows"] if way == "all" or not r["open"]})[0] for p in half]
            wrong[way, half is x] = sum(map(len, found))
        for p in half:
            gold = GOLD(p)
            assert wrong_values(p, gold) == ([], []), p
            typed = {k: f"{v:,.2f}" if isinstance(v, (int, float)) else str(v).lower() if v and "gstin" not in k else v for k, v in gold.items()}
            assert wrong_values(p, typed) == ([], []), (p, wrong_values(p, typed), "commas and capitals do not matter")
            assert wrong_values(p, gold | {"grand_total": gold["grand_total"] + 1, "invoice_date": None}) == (["grand_total"], ["invoice_date"])
    print("wrong values a person starts with:", {("X" if h else "Y", w): n for (w, h), n in wrong.items()})
    assert abs(wrong["all", True] - wrong["all", False]) <= 1 and wrong["marked", True] == wrong["marked", False] == 0
    r = {"bills": [{"bill": p, "way": w, "practice": False, "seconds": 70.0, "away": 10.0, "values": GOLD(p)} for w, h in (("all", x), ("marked", y)) for p in h]}
    assert person(r) == {w: {"bills": 5, "seconds": 300.0, "wrong": 0, "empty": 0} for w in ("all", "marked")}
    print("ok")


if __name__ == "__main__":
    main()
