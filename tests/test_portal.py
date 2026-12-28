"""The GST portal look-up: what a person pastes from the portal's "Search Taxpayer" answer is read and compared with the bill.

    python tests/test_portal.py

The pasted answers are made up (but for the portal's reply to a number it does not know, which is its own), laid out with the labels of the portal's manual: once a label per line, once everything in one line with tabs.
Nothing here opens a connection, and nothing fills in the portal's picture puzzle: a person does the search.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.gst import gstin_check_char  # noqa: E402
from patram_trust.memory import confirm, recall  # noqa: E402
from patram_trust.planted import answer  # noqa: E402
from patram_trust.portal import compare, day, read  # noqa: E402
from patram_trust.translate import to_hindi  # noqa: E402

G = "27AAPFU0939F1Z" + gstin_check_char("27AAPFU0939F1Z")
ELSE = "24AABCT1332L1Z" + gstin_check_char("24AABCT1332L1Z")
BILL = {"seller_name": "M/s. Sharma Traders", "seller_gstin": G, "invoice_date": "20/12/2026", "cgst": 7, "sgst": 7, "igst": 0}


def lines(**changed) -> str:
    said = {"GSTIN/UIN": G, "Legal Name of Business": "SHARMA TRADERS PRIVATE LIMITED", "Trade Name": "SHARMA TRADERS", "Effective Date of registration": "01/07/2017",
            "Constitution of Business": "Private Limited Company", "GSTIN / UIN  Status": "Active", "Taxpayer Type": "Regular",
            "Administrative Office": "(JURISDICTION - CENTER) Zone - PUNE", "Principal Place of Business": "12 MG Road, Pune, Maharashtra, 411001"} | changed
    return "".join(f"{k}\n{v}\n" for k, v in said.items() if v is not None)


def levels(pasted: str, **bill) -> list[str]:
    out = compare(pasted, BILL | bill)
    for x in out["found"]:
        assert to_hindi(x["text"]), x["text"]
    assert out["agrees"] == all(x["level"] == "fine" for x in out["found"]) and bool(out["party"]) <= out["agrees"]
    return [x["level"] for x in out["found"]]


def main() -> None:
    assert read(lines()) == {"gstin": G, "legal": "SHARMA TRADERS PRIVATE LIMITED", "trade": "SHARMA TRADERS", "since": "01/07/2017", "form": "Private Limited Company", "status": "Active", "type": "Regular"}
    assert read(lines().replace("\n", "\t")) == read(lines())                                              # copied from a table: everything in one line
    assert read(lines().replace("\n", " : ").upper()) == {k: v.upper() for k, v in read(lines()).items()}
    assert day("2026-12-20") == day("20/12/2026") == day("20 Dec 2026") and day("31/02/2026") is None and day("soon") is None

    # the bill and the portal agree
    assert levels(lines()) == ["fine", "fine"]
    assert levels(lines(), seller_name="Sharma Traders Pvt Ltd") == ["fine", "fine"]                      # the legal name, shortened
    assert levels(lines(**{"Trade Name": "NA"}), seller_name="SHARMA TRADERS PRIVATE LIMITED") == ["fine", "fine"]
    assert compare(lines(), BILL)["party"] == {"who": "seller", "gstin": G, "name": "M/s. Sharma Traders"}
    assert levels(lines(**{"Taxpayer Type": "Composition"}), cgst=0, sgst=0) == ["fine", "fine"]          # a composition dealer who charges no tax

    # they do not
    assert levels(lines(), seller_name="Verma Agencies") == ["contradiction", "fine"]
    assert levels(lines(**{"GSTIN/UIN": ELSE})) == ["stop"]
    assert levels(lines(**{"GSTIN / UIN  Status": "Cancelled suo-moto", "Effective Date of Cancellation": "31/03/2023"})) == ["contradiction", "fine"]
    assert levels(lines(**{"GSTIN / UIN  Status": "Cancelled", "Date of Cancellation": "31/03/2027"})) == ["unusual", "fine"]          # cancelled after the bill
    assert levels(lines(**{"GSTIN / UIN  Status": "Cancelled on application of Taxpayer"})) == ["contradiction", "fine"]
    assert levels(lines(**{"GSTIN / UIN  Status": "Suspended"})) == ["unusual", "fine"]
    assert levels(lines(**{"GSTIN / UIN  Status": "Inactive"})) == ["unusual", "fine"]
    assert levels(lines(**{"Effective Date of registration": "01/01/2027"})) == ["contradiction", "fine", "fine"]
    assert levels(lines(**{"Taxpayer Type": "Composition"})) == ["contradiction", "fine", "fine"]
    assert levels("The GSTIN/UIN that you have entered is invalid. Please enter a valid GSTIN/UIN.") == ["contradiction"]          # the real portal's words, 28 December 2026, for a made-up number

    # not enough to say anything, and that is said
    assert levels("Dear Sir, please find the bill attached.") == ["unusual"] and levels("") == ["unusual"]
    assert levels(lines(**{"GSTIN/UIN": None})) == ["unusual", "fine", "fine"] and not compare(lines(**{"GSTIN/UIN": None}), BILL)["party"]
    assert levels(lines(**{"GSTIN / UIN  Status": None})) == ["unusual", "fine"]
    assert levels(lines(), seller_gstin=None) == ["unusual", "fine", "fine"] and not compare(lines(), BILL | {"seller_gstin": None})["party"]
    assert not compare(lines(), BILL | {"seller_gstin": G[:-1] + ("A" if G[-1] != "A" else "B")})["party"]          # a GSTIN whose check character fails is never remembered

    # through the page's entry point, with Hindi beside it; a confirmed supplier is then known on the next bill
    out = answer({"portal": {"pasted": lines(), "values": BILL, "memory": {}}})
    assert out["agrees"] and out["found"][0]["hi"]["text"] and out["memory"]["parties"] == [{"who": "seller", "gstin": G, "name": "M/s. Sharma Traders", "from": "portal"}]
    assert "memory" not in answer({"portal": {"pasted": lines(), "values": BILL | {"seller_name": "Verma Agencies"}, "memory": {}}})
    rows = [{"key": "seller_gstin", "value": G, "read": G, "by": None, "why": "x"}, {"key": "seller_name", "value": "M/s. Sharma Traders", "read": "M/s. Sharma Traders", "by": None, "why": "x"}]
    known = recall(rows, confirm({}, out["party"]))
    assert [r["by"] for r in known] == ["memory", "memory"] and "GST portal" in known[0]["why"] and to_hindi(known[0]["why"])
    print("the GST portal's answer is read in two layouts; 5 bills agree with it, 10 do not, 6 pasted texts are not enough\nok")


if __name__ == "__main__":
    main()
