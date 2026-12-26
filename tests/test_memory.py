"""Remembering suppliers: when a value is confirmed, when it is only offered, and what is never learned. No GPU.

    python tests/test_memory.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.finish import finish  # noqa: E402
from patram_trust.gst import gstin_check_char  # noqa: E402
from patram_trust.memory import learn, plain_name, recall, seen_before  # noqa: E402

READ = {x["id"]: x["reading"] for x in json.loads((ROOT / "docs/demo/examples.json").read_text(encoding="utf-8"))}
A, B, OTHER = "30DBOPP8274W1ZD", "33POYCB9104J2Z1", "33ONMPA2212L1Z0"


def bill(gstin, name, by=None, number="7/26"):
    rows = [("seller_gstin", gstin, by), ("seller_name", name, by), ("buyer_gstin", B, "checks"), ("buyer_name", "Balaji Roadways Limited", "checks"), ("invoice_number", number, "checks")]
    return [{"key": k, "field": k, "value": v, "read": v, "why": "no sum confirms it", "by": b} for k, v, b in rows]


def seller(rows):
    return [(r["value"], r["by"], r.get("known")) for r in rows[:2]]


def main() -> None:
    m = learn({}, bill(A, "Sahyadri Office Supplies", "typed"), "p1", True)
    assert [x["gstin"] for x in m["parties"]] == [A, B] and len(learn(m, bill(A, "SAHYADRI  Office Supplies.", "typed"), "p1", True)["parties"]) == 2
    same = recall(bill(A, "Sahyadri Office Supplies"), m)
    assert seller(same) == [(A, "memory", None), ("Sahyadri Office Supplies", "memory", None)]
    # one character off: offered, never filled in; a namesake with another GSTIN goes back to the person even if the checks had accepted it
    assert seller(recall(bill(A[:-1] + "O", "Sahyadri Office Supplies"), m))[0] == (A[:-1] + "O", None, A)
    assert seller(recall(bill(OTHER, "Sahyadri Office Supplies", "checks"), m)) == [(OTHER, None, A), ("Sahyadri Office Supplies", "checks", None)]
    # the right GSTIN under a strange name: the name is asked, and the GSTIN is not confirmed by it
    assert seller(recall(bill(A, "Indus Services"), m)) == [(A, None, None), ("Indus Services", None, "Sahyadri Office Supplies")]
    assert seller(recall(bill(OTHER, "Indus Services"), m)) == [(OTHER, None, None), ("Indus Services", None, None)], "an unknown supplier stays as it was"
    assert not any("known" in r for r in recall(bill(B, "Indus Services"), m)[:2]), "the buyer's GSTIN is not known as a seller's"
    # the court case in the README: the supplier printed the GSTIN of the buyer's branch in another state, genuine and with a fitting check character
    branch = "27POYCB9104J2Z" + gstin_check_char("27POYCB9104J2Z")
    b = {r["key"]: r for r in recall([r | ({"value": branch, "read": branch} if r["key"] == "buyer_gstin" else {}) for r in bill(A, "Sahyadri Office Supplies", "checks")], m)}["buyer_gstin"]
    assert b["by"] is None and b["known"] == B and "another branch" in b["why"]
    assert not learn({}, bill(A[:-1] + "O", "X y"), "p", True)["parties"][:-1], "a GSTIN whose check character is wrong is not learned"
    assert learn({}, bill(A, "Sahyadri"), "p", False)["parties"] == [], "a bill saved with a note teaches no names"
    assert plain_name("त्रिवेणी पाइप्स") != plain_name("त्रिवेणी पाईप्स") and plain_name("शर्मा  ट्रेडर्स.") == plain_name("शर्मा ट्रेडर्स")

    assert not seen_before(bill(A, "Sahyadri"), "p1", m["bills"]), "saving the same page twice, to Excel and to Tally, is no double bill"
    assert seen_before(bill(A, "Sahyadri", number="7-26"), "p2", m["bills"]) and not seen_before(bill(A, "Sahyadri", number="8/26"), "p2", m["bills"])
    assert not seen_before(bill(OTHER, "Sahyadri"), "p2", m["bills"])

    # the pair in the demo: the photocopy is finished first, then the blurred photo of the same bill
    one, two = ({"name": n, "reading": READ[f"fresh_{n}-strong-02"], "ticket": n} for n in ("photocopy", "blur"))
    f = finish({"bills": [one], "format": "xlsx"})
    b = finish({"bills": [two], "memory": f["memory"]})["bills"][0]
    row = {r["key"]: r for r in b["rows"]}
    assert (row["seller_gstin"]["known"], row["buyer_gstin"]["known"]) == (A, B) and row["seller_gstin"]["by"] is None
    two["settled"] = {k: row[k].get("known", row[k]["read"]) for k in b["open"]}
    done = finish({"bills": [two], "memory": f["memory"]})["bills"][0]
    assert not done["open"] and [p["keys"] for p in done["problems"]] == [["invoice_number"]]
    assert finish({"bills": [two], "memory": f["memory"], "format": "xlsx"})["refused"] == "One of these bills was saved before"
    assert "file" in finish({"bills": [two | {"insist": True}], "memory": f["memory"], "format": "xlsx"})
    assert "saved before" in finish({"bills": [one, two], "format": "xlsx"})["refused"], "two photos of one bill in the same file"
    assert finish({"bills": [one]}) == finish({"bills": [one], "memory": {}}), "without a memory nothing changes"
    print("ok")


if __name__ == "__main__":
    main()
