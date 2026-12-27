"""Six handwritten bills that are no mandi slips: what to write by hand, and the answer key, fixed before Patram reads any of them.

    python scripts/make_bill_guide.py      # -> docs/handwritten_bills/{README.md, key.json}; stops if a bill does not add up as planned

Every person, shop and number is made up. No Indian mobile number starts with 5, and no vehicle has the state code MP 00.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs/handwritten_bills"

# items: name, quantity, unit, rate, amount as written. A rate of None: the bill shows only the amount.
BILLS = [
    {"id": "bill_1", "title": "Hardware shop", "language": "English", "digits": "1 2 3",
     "how": "Blue pen, ruled paper, neat. Draw the table with a pen, four columns. This is the easy one.",
     "tests": "a plain table: quantity x rate on every line, then the total",
     "seller": "GUPTA HARDWARE STORE", "number": "318", "date": "05/12/2026",
     "items": [("GI wire", 5, "kg", 92, 460), ("Nails 3 inch", 2, "kg", 85, 170), ("Tarpaulin 12 x 18", 3, "pcs", 640, 1920), ("Rope", 40, "m", 14, 560)],
     "totals": {"total": 3110}, "hide": ["Anil Verma", "55501 23418"],
     "text": """GUPTA HARDWARE STORE

Bill No. 318            Date 05/12/2026
Name: Anil Verma        Ph: 55501 23418

Item               | Qty   | Rate | Amount
GI wire            | 5 kg  | 92   | 460
Nails 3 inch       | 2 kg  | 85   | 170
Tarpaulin 12 x 18  | 3 pcs | 640  | 1920
Rope               | 40 m  | 14   | 560

                         Total   3110"""},
    {"id": "bill_2", "title": "Lorry freight", "language": "English", "digits": "1 2 3",
     "how": "Write it fast, on plain paper, **without a table and without lines**. Any pen.",
     "tests": "no columns, charges without a quantity, an advance and a balance",
     "seller": "BALAJI ROAD LINES", "number": "77", "date": "09/12/2026",
     "items": [("Wheat", 85, "quintal", 42, 3570), ("Loading", None, None, None, 340), ("Toll", None, None, None, 260)],
     "totals": {"total": 4170, "advance": 2000, "balance": 2170}, "hide": ["Mohan Yadav", "22 Station Road, Rampur", "55502 71869", "MP 00 AB 4471"],
     "text": """BALAJI ROAD LINES

Bill No. 77      9/12/2026
Party: Mohan Yadav, 22 Station Road, Rampur
Mob. 55502 71869
Truck No. MP 00 AB 4471

Wheat 85 quintal x 42 = 3570
Loading 340
Toll 260

Total 4170/-
Advance 2000/-
Balance 2170/-"""},
    {"id": "bill_3", "title": "Workshop repair", "language": "English", "digits": "1 2 3",
     "how": "Messy, lines not straight. For the belt, first write the amount **240, cross it out**, and write 420 beside it.",
     "tests": "a crossed-out number, a subtotal with a discount, and codes (6204, B-56) that look like amounts",
     "seller": "SAI ENGINEERING WORKS", "number": "1042", "date": "12/12/2026",
     "items": [("Motor rewinding", 1, None, 1850, 1850), ("Bearing 6204", 2, None, 145, 290), ("Belt B-56", 2, None, 210, 420), ("Labour", None, None, None, 350)],
     "totals": {"subtotal": 2910, "discount": 110, "total": 2800}, "hide": ["Farhan Shaikh", "55503 90642", "farhan@example"],
     "text": """SAI ENGINEERING WORKS

No. 1042        Date 12/12/26
Customer: Farhan Shaikh
Ph 55503 90642     UPI: farhan@example

Motor rewinding    1 x 1850     1850
Bearing 6204       2 x 145       290
Belt B-56          2 x 210       420
Labour                           350

Sub total   2910
Discount     110
Net amount  2800"""},
    {"id": "bill_4", "title": "Sacks, with a mistake", "language": "English", "digits": "1 2 3",
     "how": "**Mistake on purpose:** write the total as **7520**. The right total is 7250. Do not correct or mark it. Fold or crumple the paper before the photo.",
     "tests": "a bill that is wrong on the paper: the words say 7250, the number says 7520",
     "seller": "LAXMI BAG STORE", "number": "56", "date": "15/12/2026",
     "items": [("Jute bags 50 kg", 120, None, 38, 4560), ("Plastic bags", 200, None, 11.5, 2300), ("Sewing thread", 6, None, 65, 390)],
     "totals": {"total": 7520}, "sums_give": {"total": 7250}, "hide": ["Sunita Sharma", "Ward 7, Rampur", "55504 18356"],
     "text": """LAXMI BAG STORE

Bill No. 56       Date 15/12/2026
Name: Sunita Sharma, Ward 7, Rampur
Mobile 55504 18356

Jute bags 50 kg     120 x 38       4,560
Plastic bags        200 x 11.50    2,300
Sewing thread         6 x 65         390

Total   7,520
Rupees seven thousand two hundred fifty only"""},
    {"id": "bill_5", "title": "Grocery on credit", "language": "Hindi", "digits": "1 2 3",
     "how": "Hindi words, ordinary digits. Take the photo a little tilted and in dim light.",
     "tests": "Hindi item names, one line without a rate, part paid and part owed",
     "seller": "श्री राम किराना स्टोर", "number": "204", "date": "18/12/2026",
     "items": [("चावल", 10, "किलो", 48, 480), ("तुअर दाल", 3, "किलो", 156, 468), ("सरसों तेल", 2, "लीटर", 165, 330), ("चीनी", 5, "किलो", 44, 220), ("जीरा 250 ग्राम", None, None, None, 90)],
     "totals": {"total": 1588, "advance": 1000, "balance": 588}, "hide": ["कविता देवी", "55505 36027"],
     "text": """श्री राम किराना स्टोर

बिल नं. 204        दिनांक 18/12/2026
नाम: कविता देवी
मोबाइल: 55505 36027

चावल         10 किलो x 48     480
तुअर दाल      3 किलो x 156    468
सरसों तेल     2 लीटर x 165    330
चीनी          5 किलो x 44     220
जीरा 250 ग्राम                 90

कुल    1588
जमा    1000
बाकी    588"""},
    {"id": "bill_6", "title": "Loading and stitching sacks", "language": "Hindi", "digits": "१ २ ३",
     "how": "Hindi words **and Hindi digits**. Write large and clearly: this is the hardest one for Patram.",
     "tests": "handwritten Hindi digits, where Patram read only 2 of 14 numbers on our mandi slips",
     "seller": "नर्मदा हमाल समूह", "number": "45", "date": "21/12/2026",
     "items": [("भराई", 180, "बोरी", 7, 1260), ("उतराई", 95, "बोरी", 6, 570), ("सिलाई", 180, "बोरी", 2, 360)],
     "totals": {"total": 2190, "advance": 500, "balance": 1690}, "hide": ["राजू वर्मा", "५५५०६ ८२६१४"],
     "text": """नर्मदा हमाल समूह

बिल नं. ४५        दिनांक २१/१२/२०२६
नाम: राजू वर्मा
मोबाइल: ५५५०६ ८२६१४

भराई     १८० बोरी x ७     १२६०
उतराई     ९५ बोरी x ६      ५७०
सिलाई    १८० बोरी x २      ३६०

कुल      २१९०
अग्रिम     ५००
बाकी     १६९०"""},
]


def check(b: dict) -> None:
    """Every line, total and balance holds, except the one mistake written down as such; and the text to copy shows every value."""
    t, right = b["totals"], b.get("sums_give", {})
    for name, qty, _, rate, amount in b["items"]:
        assert rate is None or qty * rate == amount, (b["id"], name)
    lines = sum(i[4] for i in b["items"])
    total = right.get("total", t["total"])
    assert lines == t.get("subtotal", total) and t.get("subtotal", lines) - t.get("discount", 0) == total, b["id"]
    assert "balance" not in t or total - t["advance"] == t["balance"], b["id"]
    text = b["text"].translate(str.maketrans("०१२३४५६७८९", "0123456789")).replace(",", "").replace("11.50", "11.5")
    for v in [x for i in b["items"] for x in (i[1], i[3], i[4])] + list(t.values()):
        assert v is None or re.search(rf"(?<![\d.]){v:g}(?![\d.])", text), (b["id"], v)
    assert all(h in b["text"] for h in b["hide"]) and b["seller"] in b["text"], b["id"]


INTRO = """# Six handwritten bills to copy

Our handwriting test so far has only mandi slips. These six are other bills a grain trader pays: hardware, a lorry, a repair, sacks, groceries, labour. Four are in English, two in Hindi.
**Every name, number and shop is made up.** Please do not swap in a real name, phone number or UPI ID.

## Before you start

1. **Two or three people** should write, if you can find them: different hands make a better test. Note who wrote which bill (A, B, C).
2. Write only what is **inside the box**. The rest is a note for you. Spacing does not matter.
3. Write the way you normally would. Do not practise, and do not rewrite a bill because it looks bad.
4. **If you slip, leave it.** Cross it out as you would in a shop, and tell me. The answer key has to say what is on the paper, not what was planned.
5. **Photo:** one per bill, with the phone's normal camera, the whole paper in view, no scan app, no filter, no cropping.
6. Name them `bill_1.jpg` to `bill_6.jpg` and put them in `data/handwritten/`. That folder is not published. Copy the files over a cable or a drive, because WhatsApp shrinks pictures.
"""
OUTRO = """
## What happens with them

- **One reading, one score.** The rules are frozen first, then Patram reads each bill once, and the result is published whether it is good or bad.
- **Six bills are examples, not a score to generalise from.** We report them as "x of y values" beside the 17 mandi slips, never added to the big table.
- **Location data** in the photos is removed before any picture is published.
- The answer key is [key.json](key.json). It was written before any photo existed, and changes only if a bill was written differently; the change is noted there.

| Bill | What must be hidden in a shared copy | What must stay |
|---|---|---|
"""


def main() -> None:
    parts = [INTRO]
    for n, b in enumerate(BILLS, 1):
        check(b)
        parts.append(f"\n## Bill {n}: {b['title']} ({b['language']}, digits {b['digits']})\n\n**How:** {b['how']}\n\n**What it tests:** {b['tests']}.\n\n```text\n{b['text']}\n```\n")
    rows = [f"| {n} | {', '.join(b['hide'])} | shop, bill number, date, every item and every number |\n" for n, b in enumerate(BILLS, 1)]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "README.md").write_text("".join(parts) + OUTRO + "".join(rows), encoding="utf-8", newline="\n")
    keys = ("name", "quantity", "unit", "rate", "amount")
    key = [{k: v for k, v in b.items() if k not in ("how", "tests", "text", "title")} | {"items": [dict(zip(keys, i)) for i in b["items"]], "writer": None, "note": ""} for b in BILLS]
    (OUT / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(BILLS)} bills, all sums as planned -> {OUT}")


if __name__ == "__main__":
    main()
