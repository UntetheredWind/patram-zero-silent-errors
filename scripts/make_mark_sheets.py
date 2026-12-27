"""Twenty made-up school and college mark sheets: a paper that is no bill, but whose numbers add up.

    python scripts/make_mark_sheets.py        # data/mark_sheets/images/*.png, labels.jsonl, manifest.jsonl; same seed, same sheets

Every board, school, pupil and roll number is invented, and each sheet says so in its footer. Four layouts, five sheets each:

    school       Subject | Maximum Marks | Marks Obtained, a total row, percentage, result
    board        Subject Code | Subject | Maximum Marks | Theory | Practical | Total
    hindi        the same in Hindi words (विषय, पूर्णांक, उत्तीर्णांक, प्राप्तांक), with the pass mark of every subject as a column
    university   Paper Code | Paper | Max. Marks | Min. Marks | Internal | External | Total; on some a failed paper

One sheet of every layout prints a mistake of its own (a total, a row, the percentage, the result), and six are damaged as a poor scan would be.
"""
from __future__ import annotations

import html
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT, SEED, SCALE = ROOT / "data/mark_sheets", 61, 1.5
FIRST = ["Aarav", "Meera", "Kabir", "Ananya", "Rohan", "Sneha", "Imran", "Lakshmi", "Tenzin", "Harpreet", "Nandini", "Joseph", "Farah", "Vikram", "Pooja", "Arjun", "Rekha", "Sameer", "Divya", "Manoj"]
LAST = ["Kulkarni", "Sharma", "Nair", "Banerjee", "Yadav", "Fernandes", "Qureshi", "Reddy", "Gill", "Patel", "Mishra", "Thomas", "Bora", "Chauhan", "Iyer", "Solanki", "Das", "Rathore", "Pillai", "Verma"]
HINDI = ["सुनीता वर्मा", "राकेश मीणा", "पूजा चौहान", "अमित तिवारी", "कविता जोशी"]
BOARDS = {"school": ("Sarvodaya Vidya Mandir, Ratanpur", "Annual Examination 2025-26 · Class IX"), "board": ("Narmada Valley Board of Secondary Education", "Secondary School Examination, March 2026"),
          "hindi": ("विंध्याचल माध्यमिक शिक्षा परिषद्", "हाईस्कूल परीक्षा 2026 · अंक सूची"), "university": ("Tapti Institute of Science and Commerce", "B.Sc. Third Semester Examination, December 2025 · Statement of Marks")}
SUBJECTS = {"school": ["English", "Hindi", "Mathematics", "Science", "Social Science", "Computer Applications", "Sanskrit"],
            "board": [("101", "English Language"), ("085", "Hindi Course B"), ("041", "Mathematics"), ("086", "Science"), ("087", "Social Science"), ("402", "Information Technology")],
            "hindi": ["हिन्दी", "अंग्रेज़ी", "गणित", "विज्ञान", "सामाजिक विज्ञान", "संस्कृत"],
            "university": [("BSC-301", "Real Analysis"), ("BSC-302", "Electromagnetism"), ("BSC-303", "Organic Chemistry"), ("BSC-304", "Data Structures"), ("BSC-305", "Environmental Studies"),
                           ("BSC-306", "Physics Laboratory")]}
LOOKS = ["font-family:Georgia,serif", "font-family:Arial,sans-serif", "font-family:'Times New Roman',serif", "font-family:Verdana,sans-serif;font-size:13px", "font-family:Cambria,serif"]
DAMAGE = {3: ("blur", "light"), 6: ("photocopy", "light"), 9: ("skew", "light"), 12: ("blur", "medium"), 15: ("photocopy", "light"), 18: ("skew", "light")}
MISPRINT = {4: "total", 5: "row", 14: "percentage", 19: "result"}       # sheet number: what the paper gets wrong


def sheet(i: int) -> dict:
    rng = random.Random(SEED * 1000 + i)
    kind = ["school", "board", "hindi", "university"][i % 4]
    wrong = MISPRINT.get(i)
    weak = kind == "university" and i % 8 == 3 or wrong == "result"         # a paper below its pass mark
    n = rng.randint(5, 6)
    rows = []
    for k, s in enumerate(rng.sample(SUBJECTS[kind], n)):
        low = k == 1 and weak
        if kind == "school":
            rows.append({"subject": s, "cells": {"Maximum Marks": 100, "Marks Obtained": rng.randint(38, 99)}})
        elif kind == "hindi":
            rows.append({"subject": s, "cells": {"पूर्णांक": 100, "उत्तीर्णांक": 33, "प्राप्तांक": rng.randint(36, 98)}})
        elif kind == "board":
            top = rng.choice([80, 70])
            a, b = rng.randint(top * 2 // 5, top - 1), rng.randint((100 - top) // 2, 100 - top)
            rows.append({"subject": s[1], "code": s[0], "cells": {"Maximum Marks": 100, "Theory": a, "Practical": b, "Total": a + b}})
        else:
            a, b = (rng.randint(10, 18), rng.randint(8, 19)) if low else (rng.randint(14, 30), rng.randint(30, 68))      # a weak paper stays below 40
            rows.append({"subject": s[1], "code": s[0], "cells": {"Max. Marks": 100, "Min. Marks": 40, "Internal": a, "External": b, "Total": a + b}})
    cols = list(rows[0]["cells"])
    got, full, least = cols[-1], cols[0], {"hindi": "उत्तीर्णांक", "university": "Min. Marks"}.get(kind)
    total = {c: sum(r["cells"][c] for r in rows) for c in cols}
    percent = round(100 * total[got] / total[full], 2)
    passed = all(r["cells"][got] >= (r["cells"][least] if least else 33) for r in rows)
    said = None
    if wrong == "total":
        was, total[got] = total[got], total[got] + rng.choice([-10, 10, 100])
        said = f"the column {got} adds up to {was}, the sheet prints {total[got]}"
    elif wrong == "row":
        r = rows[2]
        was = r["cells"]["Total"]
        r["cells"]["Total"] = was + rng.choice([-9, 9, 10])
        total["Total"] = sum(x["cells"]["Total"] for x in rows)
        percent = round(100 * total[got] / total[full], 2)
        said = f"{r['subject']}: {r['cells']['Theory']} + {r['cells']['Practical']} is {was}, the sheet prints {r['cells']['Total']}"
    elif wrong == "percentage":
        was, percent = percent, round(percent + rng.choice([-1.8, 1.8, 9.0]), 2)
        said = f"{total[got]} of {total[full]} is {was:.2f}%, the sheet prints {percent:.2f}%"
    elif wrong == "result":
        passed, said = True, "a paper is below its minimum, and the sheet prints PASS"
    name = HINDI[i // 4] if kind == "hindi" else f"{FIRST[i]} {LAST[(i * 7 + 3) % 20]}"
    result = ("उत्तीर्ण" if passed else "अनुत्तीर्ण") if kind == "hindi" else "PASS" if passed else "FAIL"
    return {"id": f"marks_{i + 1:02d}", "template": kind, "condition": DAMAGE.get(i, ("clean", ""))[0], "strength": DAMAGE.get(i, ("clean", ""))[1], "misprint": {"kind": wrong, "says": said} if wrong else None,
            "student": name, "roll": str(rng.randint(2_100_000, 9_899_999)), "columns": cols, "rows": rows, "total_row": total, "percentage": percent, "result": result,
            "look": LOOKS[i % 5], "seed": SEED * 1000 + i}


def page(s: dict) -> str:
    e, kind, hi = html.escape, s["template"], s["template"] == "hindi"
    board, exam = BOARDS[kind]
    code = "code" in s["rows"][0]
    lead = (["Subject Code" if kind == "board" else "Paper Code"] if code else ["क्र." if hi else "S. No."]) + ["विषय" if hi else "Paper" if kind == "university" else "Subject"]
    head = "".join(f"<th>{e(c)}</th>" for c in lead + s["columns"])
    body = "".join("<tr>" + f"<td class=c>{e(r['code']) if code else k + 1}</td><td>{e(r['subject'])}</td>" + "".join(f"<td class=n>{r['cells'][c]}</td>" for c in s["columns"]) + "</tr>"
                   for k, r in enumerate(s["rows"]))
    foot = f"<tr class=t><td colspan=2>{'योग' if hi else 'Grand Total' if code else 'Total'}</td>" + "".join(f"<td class=n>{s['total_row'][c]}</td>" for c in s["columns"]) + "</tr>"
    words = {"name": "परीक्षार्थी का नाम" if hi else "Name of the Candidate", "roll": "अनुक्रमांक" if hi else "Roll Number", "pct": "प्रतिशत" if hi else "Percentage", "res": "परिणाम" if hi else "Result"}
    note = "" if kind in ("hindi", "university") else "<p class=s>Minimum pass marks in each subject: 33</p>"
    made = "यह अंक सूची एक सॉफ़्टवेयर परीक्षण के लिए गढ़ी गई है। असली नहीं है।" if hi else "Specimen made up for a software test. Not a real mark sheet."
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;background:#fff}} .inv{{width:780px;padding:34px 40px;{s['look']};color:#111;font-size:14px}}
h1{{font-size:21px;text-align:center;margin:0 0 4px}} h2{{font-size:14px;text-align:center;font-weight:normal;margin:0 0 18px}}
.who{{display:flex;justify-content:space-between;margin:0 0 14px}} table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #333;padding:6px 8px}} th{{background:#eee;font-size:13px}} .n,.c{{text-align:center}} .t td{{font-weight:bold}}
.sum{{display:flex;justify-content:space-between;margin:16px 0 0;font-size:15px}} .s{{font-size:12px;color:#333;margin:14px 0 0}} .f{{font-size:11px;color:#555;margin:26px 0 0;text-align:center}}
</style></head><body><div class="inv"><h1>{e(board)}</h1><h2>{e(exam)}</h2>
<div class="who"><span>{words['name']}: <b>{e(s['student'])}</b></span><span>{words['roll']}: <b>{s['roll']}</b></span></div>
<table><tr>{head}</tr>{body}{foot}</table>
<div class="sum"><span>{words['pct']}: <b>{s['percentage']:.2f}%</b></span><span>{words['res']}: <b>{e(s['result'])}</b></span></div>{note}
<p class="f">{made}</p></div></body></html>"""


def main() -> None:
    import cv2
    from playwright.sync_api import sync_playwright

    from patram_trust.synth.damage import damage
    from patram_trust.synth.render import render_png
    (OUT / "images").mkdir(parents=True, exist_ok=True)
    sheets = [sheet(i) for i in range(20)]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        tab = browser.new_page(viewport={"width": 860, "height": 1200}, device_scale_factor=SCALE)
        for s in sheets:
            s["image"] = f"images/{s['id']}.png"
            render_png(tab, page(s), str(OUT / s["image"]), SCALE)
            if s["condition"] != "clean":
                cv2.imwrite(str(OUT / s["image"]), damage(cv2.imread(str(OUT / s["image"])), s["condition"], s["strength"], s["seed"]))
        browser.close()
    with open(OUT / "labels.jsonl", "w", encoding="utf-8") as a, open(OUT / "manifest.jsonl", "w", encoding="utf-8") as b:
        for s in sheets:
            a.write(json.dumps({k: v for k, v in s.items() if k not in ("look", "seed")}, ensure_ascii=False) + "\n")
            b.write(json.dumps({"id": s["id"], "image": s["image"], "template": s["template"], "condition": s["condition"]}) + "\n")
    print(len(sheets), "mark sheets;", sum(bool(s["misprint"]) for s in sheets), "with a mistake of their own;", sum(s["condition"] != "clean" for s in sheets), "damaged")


if __name__ == "__main__":
    main()
