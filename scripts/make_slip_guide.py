"""Guide for people who write test slips by hand in Hindi, and the answer key, from one list of numbers.

    python scripts/make_slip_guide.py      # -> data/slips/real/{guide.md,slips_hindi.md,key.json}

Made-up people and numbers. "on_paper" is what the writer is asked to write, "sums_give" is what the arithmetic says.
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data/slips/real"
S = [  # no, trader, farmer, crop, date, slip no, gross, bags, rate, charges, digits, changes on paper, how to vary it
    (1, "Shree Ganesh Traders", "Ramesh Patel", "Wheat", "12/11/2026", 21, 1480, 40, 2425, {"weighing": 144, "labour": 216}, "1 2 3", {}, "Blue pen, ruled paper, neat, one item per line. This is the easy one."),
    (2, "Mahavir Anaj Bhandar", "Suresh Yadav", "Soybean", "14/11/2026", 64, 920, 20, 4700, {"weighing": 90, "labour": 135}, "1 2 3", {}, "Draw a rough table: words on the left, numbers on the right. Black pen, plain paper."),
    (3, "Kisan Trading Company", "Mohan Lal", "Paddy", "15/11/2026", 107, 1860, 60, 2320, {"weighing": 180, "labour": 270}, "१ २ ३", {}, "Hindi digits, written neatly."),
    (4, "Balaji Traders", "Kamla Devi", "Mustard", "17/11/2026", 38, 760, 20, 5900, {"weighing": 74, "labour": 111}, "१ २ ३", {}, "Hindi digits, written fast and messy, lines not straight."),
    (5, "Krishna Traders", "Dinesh Kumar", "Gram (chana)", "18/11/2026", 152, 540, 15, 5400, {"weighing": 53, "labour": 79}, "1 2 3", {"amount": 28530}, "**Mistake on purpose:** write the amount as 28530 (the correct amount is 28350). Do not mark it."),
    (6, "Narmada Trading", "Gopal Sharma", "Maize", "20/11/2026", 83, 1325, 25, 2150, {"weighing": 130, "labour": 195}, "1 2 3", {"bags_kg": None}, "**Leave out the bag weight line.** Fold or crumple the paper before the photo."),
    (7, "Jai Kisan Traders", "Vijay Singh", "Cotton", "21/11/2026", 19, 432, 12, 7200, {"weighing": 42, "labour": 63, "commission": 300}, "1 2 3", {}, "Three charges. Write one number wrong, **cross it out** and write the correct one beside it. Use a small scrap of paper."),
    (8, "Annapurna Traders", "Sita Bai", "Groundnut", "24/11/2026", 95, 615, 15, 6300, {"weighing": 60, "labour": 90}, "1 2 3", {}, "Also write the paid amount in Hindi words: सैंतीस हज़ार छह सौ पचास रुपये. Take the photo tilted and in dim light."),
]
WORDS = [("Slip no. / Date", "पर्ची नं. / दिनांक"), ("Farmer", "किसान"), ("Crop", "फसल"), ("Total weight", "कुल वजन"),
         ("Bag weight", "बोरी वजन"), ("Net weight", "शुद्ध वजन"), ("Rate per quintal", "भाव प्रति क्विंटल"), ("Amount", "रकम"),
         ("Weighing charge", "तुलाई"), ("Labour charge", "मजदूरी"), ("Commission", "आढ़त"), ("Paid", "भुगतान")]
HINDI = {1: ("श्री गणेश ट्रेडर्स", "रमेश पटेल", "गेहूं"), 2: ("महावीर अनाज भंडार", "सुरेश यादव", "सोयाबीन"),
         3: ("किसान ट्रेडिंग कंपनी", "मोहन लाल", "धान"), 4: ("बालाजी ट्रेडर्स", "कमला देवी", "सरसों"),
         5: ("कृष्णा ट्रेडर्स", "दिनेश कुमार", "चना"), 6: ("नर्मदा ट्रेडिंग", "गोपाल शर्मा", "मक्का"),
         7: ("जय किसान ट्रेडर्स", "विजय सिंह", "कपास"), 8: ("अन्नपूर्णा ट्रेडर्स", "सीता बाई", "मूंगफली")}
CHARGE = {"weighing": "तुलाई", "labour": "मजदूरी", "commission": "आढ़त"}
DEV = str.maketrans("0123456789", "०१२३४५६७८९")


def hindi(k: dict, n: int) -> str:
    """The slip exactly as it should be written."""
    p, (trader, farmer, crop) = k["on_paper"], HINDI[n]
    rows = [trader, "", f"पर्ची नं. {p['slip_no']}", f"दिनांक {p['date']}", "", f"किसान: {farmer}", f"फसल: {crop}", "",
            f"कुल वजन: {p['gross_kg']} किलो"]
    rows += [f"बोरी वजन: {p['bags_kg']} किलो"] if p["bags_kg"] else []
    rows += [f"शुद्ध वजन: {p['net_kg']} किलो", "", f"भाव: {p['rate_per_quintal']} रु. प्रति क्विंटल", f"रकम: {p['amount']}", ""]
    rows += [f"{CHARGE[c]}: {v}" for c, v in p["charges"].items()] + ["", f"भुगतान: {p['paid']}"]
    rows += ["सैंतीस हज़ार छह सौ पचास रुपये"] if n == 8 else []
    text = "\n".join(rows)
    return text.translate(DEV) if k["digits"].startswith("१") else text


if __name__ == "__main__":
    key, md = [], ["# Slips to write by hand in Hindi\n", "| English | Write in Hindi |\n|---|---|"]
    md += [f"| {a} | {b} |" for a, b in WORDS]
    md.append("")
    for n, trader, farmer, crop, date, no, gross, bags, rate, ch, digits, change, vary in S:
        net = gross - bags
        assert net * rate % 100 == 0
        amount = net * rate // 100
        true = {"gross_kg": gross, "bags_kg": bags, "net_kg": net, "rate_per_quintal": rate, "amount": amount, "paid": amount - sum(ch.values())}
        p = {**true, **change}
        key.append({"id": f"real_{n:02d}", "source": "handwritten", "digits": digits, "vary": vary, "sums_give": true,
                    "on_paper": {"trader": trader, "slip_no": no, "date": date, "farmer": farmer, "crop": crop, **p, "charges": ch}})
        rows = [("Trader (top of the slip)", trader), ("Slip no. / Date", f"{no} / {date}"), ("Farmer", farmer), ("Crop", crop),
                ("Total weight", f"{p['gross_kg']} kg"), ("Bag weight", f"{p['bags_kg']} kg" if p["bags_kg"] else "(leave out)"),
                ("Net weight", f"{p['net_kg']} kg"), ("Rate per quintal", p["rate_per_quintal"]), ("Amount", p["amount"]),
                *[(k.capitalize(), v) for k, v in ch.items()], ("**Paid**", f"**{p['paid']}**")]
        md += [f"## Slip {n}\n", f"- **Digits:** {digits}\n- **How:** {vary}\n", "| Line | Value |\n|---|---|", *[f"| {a} | {b} |" for a, b in rows], ""]
        print(n, crop, "|", p["gross_kg"], p["bags_kg"], p["net_kg"], p["rate_per_quintal"], p["amount"], ch, p["paid"], "| sums", true["amount"], true["paid"])
    (OUT / "guide.md").write_text("\n".join(md), encoding="utf-8")
    page = ["# Eight slips to copy by hand\n\nWrite what is inside each box. Everything outside the boxes is only a note for you.\n"]
    for row, k in zip(S, key):
        k["hindi"] = hindi(k, row[0])
        page.append(f"## Slip {row[0]}\n\n**How:** {k['vary']}\n\n```text\n{k['hindi']}\n```\n")
    page.append("## Photos\n\nOne slip per photo, whole slip in view. Save as real_01, real_02, ... in data/slips/real.\n")
    (OUT / "slips_hindi.md").write_text("\n".join(page), encoding="utf-8")
    (OUT / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
