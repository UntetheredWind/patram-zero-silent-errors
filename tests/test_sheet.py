"""A mark sheet: the sums are found on the page, and a number is accepted only if a sum holds and a second reading shows it.

    python tests/test_sheet.py

The pages here are written by hand, in the shapes Patram gives a table (with | and as HTML). No answer of Patram is in this test.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from patram_trust.sheet import decide, load, tables  # noqa: E402

PAGE = """# Narmada Valley Board of Secondary Education

Name of the Candidate: **Meera Nair** Roll Number: **4512098**

| Subject Code | Subject | Maximum Marks | Theory | Practical | Total |
|---|---|---|---|---|---|
| 101 | English Language | 100 | 61 | 18 | 79 |
| 041 | Mathematics | 100 | 72 | 19 | 91 |
| 086 | Science | 100 | 48 | 27 | 75 |
| 087 | Social Science | 100 | 55 | 16 | 71 |
| 402 | Information Technology | 100 | 39 | 44 | 83 |
| **Grand Total** | | 500 | 275 | 124 | 399 |

Percentage: **79.80%** Result: **PASS**

Minimum pass marks in each subject: 33
"""
ROWS = [("101", "English Language", 100, 61, 18, 79), ("041", "Mathematics", 100, 72, 19, 91), ("086", "Science", 100, 48, 27, 75), ("087", "Social Science", 100, 55, 16, 71),
        ("402", "Information Technology", 100, 39, 44, 83)]
SECOND = {"candidate": "Meera Nair", "roll_number": "4512098", "marks": [dict(zip(["Subject Code", "Subject", "Maximum Marks", "Theory", "Practical", "Total"], r)) for r in ROWS],
          "grand_total": {"Maximum Marks": 500, "Theory": 275, "Practical": 124, "Total": 399}, "percentage": "79.80%", "result": "PASS"}
ASKED = {"student_name": "Meera Nair", "roll_number": "4512098", "percentage": 79.8, "result": "PASS"}


def by(d: dict, where: str, row: str | None = None, column: str | None = None) -> dict:
    return next(v for v in d["values"] if v["where"] == where and (row is None or row in (v["row"] or "")) and (column is None or v["column"] == column))


def reviewed(d: dict) -> list[tuple]:
    return [(v["where"], v["column"]) for v in d["values"] if v["decision"] != "accept"]


if __name__ == "__main__":
    d = decide(PAGE, SECOND, ASKED)
    assert d["rules"][0] == "Theory + Practical = Total" and "Total adds up to 399" in d["rules"] and "79.80% is Total out of Maximum Marks" in d["rules"], d["rules"]
    assert not reviewed(d) and not d["paper"] and len(d["values"]) == 5 * 4 + 4 + 4, (reviewed(d), d["paper"], len(d["values"]))
    assert all("Subject Code" != v["column"] for v in d["values"])                      # a code is in no sum

    # a misread that no longer fits: 72 read as 12. The row breaks its sum and the column its total, so nothing of that row is accepted, nor the total.
    d = decide(PAGE.replace("| 72 |", "| 12 |"), SECOND, ASKED)
    assert by(d, "cell", "Mathematics", "Theory")["why"] == "breaks a sum the other rows keep" and by(d, "total", column="Theory")["decision"] == "review"
    assert by(d, "cell", "Science", "Theory")["decision"] == "accept" and not d["paper"], d["paper"]            # the second reading still says 72: Patram's mistake, not the paper's

    # both readings agree on a row that does not add up: the paper's own mistake
    bad = [dict(r) for r in SECOND["marks"]]
    bad[1]["Total"] = 81
    d = decide(PAGE.replace("| 91 |", "| 81 |"), SECOND | {"marks": bad}, ASKED)
    assert d["paper"] and "72 + 19 is 91, the page prints 81" in d["paper"][0] and by(d, "cell", "Mathematics", "Total")["decision"] == "review", d["paper"]

    # the second reading has another number: no sum can tell which reading is right about the page
    other = [dict(r) for r in SECOND["marks"]]
    other[2]["Practical"] = 21
    d = decide(PAGE, SECOND | {"marks": other}, ASKED)
    assert reviewed(d) == [("cell", "Practical")] and by(d, "cell", "Science", "Practical")["why"] == "the second reading does not show it", reviewed(d)

    # the printed total is wrong, and both readings show it
    d = decide(PAGE.replace("| 399 |", "| 409 |"), SECOND | {"grand_total": SECOND["grand_total"] | {"Total": 409}}, ASKED)
    assert any("adds up to 399, the page prints 409" in x for x in d["paper"]) and by(d, "total", column="Total")["decision"] == "review" and by(d, "percentage")["decision"] == "review"
    assert by(d, "cell", "Science", "Total")["decision"] == "accept"                    # its row still adds up

    # the percentage is wrong; cut off instead of rounded is fine
    d = decide(PAGE.replace("79.80%", "97.80%"), SECOND | {"percentage": "97.80%"}, ASKED | {"percentage": 97.8})
    assert any("399 of 500 is 79.80%, the page prints 97.80%" in x for x in d["paper"]) and by(d, "percentage")["decision"] == "review", d["paper"]
    assert by(decide(PAGE.replace("79.80%", "79.8%"), SECOND, ASKED), "percentage")["decision"] == "accept"

    # passed, with a paper below the pass mark
    low = PAGE.replace("| 39 | 44 | 83 |", "| 9 | 14 | 23 |").replace("| 275 | 124 | 399 |", "| 245 | 94 | 339 |").replace("79.80%", "67.80%")
    marks = [dict(r) for r in SECOND["marks"]]
    marks[4] |= {"Theory": 9, "Practical": 14, "Total": 23}
    second = SECOND | {"marks": marks, "grand_total": {"Maximum Marks": 500, "Theory": 245, "Practical": 94, "Total": 339}, "percentage": "67.80%"}
    d = decide(low, second, ASKED | {"percentage": 67.8})
    assert any("Information Technology has 23 where 33 are needed" in x for x in d["paper"]) and reviewed(d) == [("result", None)], (d["paper"], reviewed(d))
    d = decide(low.replace("**PASS**", "**FAIL**"), second | {"result": "FAIL"}, ASKED | {"percentage": 67.8, "result": "FAIL"})
    assert not d["paper"] and not reviewed(d), (d["paper"], reviewed(d))

    # no pass mark anywhere: the verdict cannot be checked, and is not accepted
    assert by(decide(PAGE.replace("Minimum pass marks in each subject: 33", ""), SECOND, ASKED), "result")["why"] == "nothing on the page says when a paper is passed"

    # a roll number on which the readings differ; without a second reading nothing is accepted
    assert by(decide(PAGE, SECOND, ASKED | {"roll_number": "4512093"}), "roll")["decision"] == "review"
    assert all(v["decision"] == "review" for v in decide(PAGE, None, None)["values"])

    # the same table as HTML, the total's heading across two columns; and with the total row one cell short
    html = "<table><tr>" + "".join(f"<th>{c}</th>" for c in ["Subject Code", "Subject", "Maximum Marks", "Theory", "Practical", "Total"]) + "</tr>" + "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in ROWS) + "<tr><td colspan=\"2\"><b>Grand Total</b></td><td>500</td><td>275</td><td>124</td><td>399</td></tr></table>"
    start, end = PAGE.index("| Subject Code"), PAGE.index("Percentage")
    assert len(tables(PAGE[:start] + html + "\n\n" + PAGE[end:])[0][1]) == 6
    assert not reviewed(decide(PAGE[:start] + html + "\n\n" + PAGE[end:], SECOND, ASKED))
    assert not reviewed(decide(PAGE.replace("| **Grand Total** | | 500", "| **Grand Total** | 500"), SECOND, ASKED))

    # Hindi words, the pass mark as a column, the JSON as a bare list with a fence around it
    hindi = """परीक्षार्थी का नाम: सुनीता वर्मा अनुक्रमांक: 5120733

| क्र. | विषय | पूर्णांक | उत्तीर्णांक | प्राप्तांक |
|---|---|---|---|---|
| 1 | हिन्दी | 100 | 33 | 71 |
| 2 | गणित | 100 | 33 | 28 |
| 3 | विज्ञान | 100 | 33 | 64 |
| योग | | 300 | 99 | 163 |

प्रतिशत: 54.33% परिणाम: अनुत्तीर्ण
"""
    second = load('```json\n[{"क्र.": 1, "विषय": "हिन्दी", "पूर्णांक": 100, "उत्तीर्णांक": 33, "प्राप्तांक": 71}, {"क्र.": 2, "विषय": "गणित", "पूर्णांक": 100, "उत्तीर्णांक": 33, "प्राप्तांक": 28},'
                  ' {"क्र.": 3, "विषय": "विज्ञान", "पूर्णांक": 100, "उत्तीर्णांक": 33, "प्राप्तांक": 64}, {"विषय": "योग", "पूर्णांक": 300, "उत्तीर्णांक": 99, "प्राप्तांक": 163}]\n```')
    d = decide(hindi, second, {"percentage": "54.33", "result": "अनुत्तीर्ण", "roll_number": None})
    assert not reviewed(d) and not d["paper"] and "54.33% is प्राप्तांक out of पूर्णांक" in d["rules"], (reviewed(d), d["rules"])
    d = decide(hindi.replace("अनुत्तीर्ण", "उत्तीर्ण"), second, {"percentage": "54.33", "result": "उत्तीर्ण"})
    assert any("गणित has 28 where 33 are needed" in x for x in d["paper"]), d["paper"]
    print("ok")
