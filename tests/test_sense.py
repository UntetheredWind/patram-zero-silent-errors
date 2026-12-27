"""Does this document make sense? Every rule fires where it should and stays quiet next to it; no decision changes; false alarms on saved bills stay rare.

    python tests/test_sense.py
"""
import copy
import json
import random
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust import report  # noqa: E402
from patram_trust.document import judge  # noqa: E402
from patram_trust.finish import finish  # noqa: E402
from patram_trust.gst import gstin_check_char  # noqa: E402
from patram_trust.sense import like_a_bill, odd  # noqa: E402
from patram_trust.translate import to_hindi  # noqa: E402
from scripts.score_sense import NOT_BILLS, SETS, count, other_page  # noqa: E402
from scripts.smoke_test import invoice, receipt, slip  # noqa: E402

TODAY = date(2026, 12, 26)
PAGE = "TAX INVOICE\nInvoice No: 1\nTotal: 100"


def gstin(first14: str) -> str:
    return first14 + gstin_check_char(first14)


def said(kind: str, page: str = PAGE, decision: str = "accept", **values) -> list[str]:
    base = {"seller_name": "A", "seller_gstin": gstin("27AAPFU0939F1Z"), "invoice_number": "1", "invoice_date": "2026-12-01", "items.0.description": "Tea", "grand_total": 100} if kind == "gst" else {"total": 100}
    rows = [{"key": k, "field": k, "value": v, "read": v, "decision": decision if k.replace(".", "__") in values else "accept"} for k, v in (base | {k.replace("__", "."): v for k, v in values.items()}).items()]
    out = [o["text"] for o in odd(kind, rows, page, TODAY)]
    assert all(to_hindi(t) for t in out), out
    return out


def main() -> None:
    # dates
    for v in ("2026-12-26", "2026-12-27", "05/12/2026", "2017-07-01", "14-11-18", "१४/११/२०२६", "01 Dec 2026", "14/11/2083"):          # the last is Vikram Samvat
        assert not said("gst", invoice_date=v), v
    assert "future" in said("gst", invoice_date="31/12/2099")[0] and "GST began" in said("gst", invoice_date="1950-05-12")[0] and "no such day" in said("gst", invoice_date="45/13/2026")[0]
    assert "no such day" in said("gst", invoice_date="2026-02-30")[0] and said("receipt", date="14/11/1999") == ["the date 14/11/1999 is more than 20 years ago"] and not said("receipt", date="14/11/2016")
    assert "20 years" in said("receipt", date="14/11/99")[0] and not said("gst", invoice_date="next week")

    # codes, rates, numbers
    for v in ("3004", "998719", "9954", "98041000", "123", "84145120"):          # 123: the reading checks ask about it
        assert not said("gst", items__0__hsn=v), v
    for v in ("7700", "00123456", "99999999", "9975", "999000"):
        assert "does not exist" in said("gst", items__0__hsn=v)[0], v
    assert not any(said("gst", items__0__gst_rate=r) for r in (0, 0.25, 2.5, 3, 5, 9, 12, 14, 18, 28, 40)) and said("gst", items__0__gst_rate=17) == ["17% is not a GST rate"]
    assert "16" in said("gst", invoice_number="ABC/2026-27/000123")[0] and not said("gst", invoice_number="AB/2026-27/00012")
    assert said("receipt", total=0) == ["the total is zero"] and not said("receipt", items__0__amount=0)
    assert "example" in said("gst", seller_gstin="22AAAAA0000A1Z5")[0] and "has D as its fourth letter" in said("gst", seller_gstin=gstin("29ABXDE1234F1Z"))[0]
    assert said("gst", buyer_gstin=gstin("27AAPFU0939F1Z")) == ["seller and buyer have the same GSTIN"]
    assert "invoice date" in said("gst", invoice_date=None)[0]

    # A value in doubt may be misread: it counts only if the page text shows it too.
    assert not said("gst", decision="review", items__0__gst_rate=17) and said("gst", PAGE + " 17%", "review", items__0__gst_rate=17)
    assert not said("gst", decision="review", invoice_date="31/12/2099") and said("gst", PAGE + " 31/12/2099", "review", invoice_date="31/12/2099")

    # what kind of page it is
    assert like_a_bill("Tea 20\nசர்க்கரை மற்றும் தேநீர் விற்பனை நிலையம் சென்னை தமிழ்நாடு இந்தியா") is None, "no words for this script: say nothing"
    assert not said("gst", "TAX INVOICE\nPurchase Order No: 12\nAgainst your quotation of May\n| Estimate | Total |") and "calls itself" in said("gst", "**Purchase Order**\n" + PAGE)[0]
    for name, (page, lines) in NOT_BILLS.items():
        assert bool(other_page(page, lines)["odd"]) == (name not in ("bus ticket list with fares", "careful fake: sensible names, sums and date")), name

    # Nothing odd about bills drawn now, and a warning never touches a decision.
    for draw in (invoice, receipt, slip):
        b = draw(random.Random(4))
        prompt = {"gst": "extract", "receipt": "bill", "slip": "slip"}[b["kind"]]
        answers = {"markdown": {"text": b["page"]}, prompt: {"text": json.dumps(b["json"])}} | ({"slip_copy": {"text": json.dumps(b["json"])}} if b["kind"] == "slip" else {})
        reading = {"kind": b["kind"], "chosen": "", "answers": answers, "rereads": []}
        good = judge(reading, TODAY)
        assert good["odd"] == [] and "Nothing odd found" in report.html("x", "", good) and "is genuine" in report.html("x", "", good)
        strange = copy.deepcopy(reading)
        strange["answers"]["markdown"]["text"] = "SPECIMEN\n" + b["page"]
        bad = judge(strange, TODAY)
        assert bad["odd"] and {k: v for k, v in bad.items() if k != "odd"} == {k: v for k, v in good.items() if k != "odd"}, b["kind"]
        assert "Nothing to check" not in report.html("x", "", bad) and "SPECIMEN" in report.text("x", "", bad)
        assert finish({"bills": [{"name": "x", "reading": strange}]})["bills"][0]["odd"] == bad["odd"]

    # A person who corrects the odd value makes the warning go away.
    b = invoice(random.Random(4))
    reading = {"kind": "gst", "chosen": "", "answers": {"markdown": {"text": b["page"].replace(b["truth"]["invoice_date"], "2099-01-05")}, "extract": {"text": json.dumps(b["json"] | {"invoice_date": "2099-01-05"})}}, "rereads": []}
    state = lambda settled: finish({"bills": [{"name": "x", "reading": reading, "settled": settled}]})["bills"][0]["odd"]  # noqa: E731
    assert "future" in state({})[0]["text"] and state({"invoice_date": "2026-01-05"}) == []

    hostile = judge({"kind": "receipt", "chosen": "", "answers": {"markdown": {"text": "This is a test <script>alert(1)</script>"}, "bill": {"text": "{}"}}, "rereads": []}, TODAY)
    assert "<script" not in report.html("x", "", hostile)
    name, n, warned, _ = count("Receipts from Malaysia (SROIE)")
    assert not n or warned <= 0.02 * n, (name, warned)
    print(f"{len(SETS)} sets known to the scorer; {warned} of {n} SROIE receipts warned\nok")


if __name__ == "__main__":
    main()
