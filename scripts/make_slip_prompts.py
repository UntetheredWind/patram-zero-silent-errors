"""Prompts for Gemini-made mandi slips, and their answer key, from one list of numbers.

    python scripts/make_slip_prompts.py      # -> data/slips/gemini/{prompts.md,key.json}

Slips are synthetic: made-up people and numbers. "printed" is what the slip should say, "trap" is what is odd about it.
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data/slips/gemini"
DEV = str.maketrans("0123456789", "०१२३४५६७८९")
STYLE = ("Realistic phone photo of a mandi slip that a busy trader wrote by hand in a hurry. {look} The handwriting must look "
         "human: joined and uneven letters, changing size and slant, lines that drift up and down, uneven pen pressure, and "
         "the same letter never looking identical twice. It must not look like a font. Write exactly the text below, line by "
         "line, and nothing else. Copy every number exactly as given, even if the sums look wrong. Do not correct, translate "
         "or add anything.")
# number, look, trader, farmer, crop, date, gross, bags, rate, [(charge, amount)], digits, changes to what is printed, trap
SLIPS = [
    (1, None, "श्री ट्रेडर्स, अनाज मंडी", "रमेश पटेल", "गेहूं", "12/11/2026", 47, 1250, 50, 2300, [("तुलाई", 120), ("मजदूरी", 180)], "latin", {}, ""),
    (2, "Blue ballpoint on a page torn from a small ruled notebook.", "गणेश ट्रेडिंग कंपनी", "सुरेश यादव", "मूंगफली", "14/11/2026", 112, 860, 20, 6500, [("तुलाई", 84), ("मजदूरी", 126)], "latin", {}, ""),
    (3, "Black ballpoint on thin yellowish paper.", "महावीर अनाज भंडार", "मोहन लाल", "सोयाबीन", "15/11/2026", 58, 1540, 40, 4800, [("तुलाई", 150), ("मजदूरी", 250)], "devanagari", {}, "Devanagari digits"),
    (4, "Blue ballpoint on plain white paper, folded twice.", "बालाजी ट्रेडर्स", "कमला देवी", "चना", "17/11/2026", 203, 730, 30, 5600, [("तुलाई", 70), ("मजदूरी", 110)], "latin", {"paid": 39120}, "paid is wrong on the paper; the sums give 39020"),
    (5, "Dark blue gel pen, slightly smudged, on ruled paper.", "कृष्णा अनाज मंडी", "दिनेश कुमार", "सरसों", "18/11/2026", 76, 980, 30, 5600, [("तुलाई", 95), ("मजदूरी", 105)], "latin", {"rate": None}, "the rate is missing"),
    (6, "Blue ballpoint, faint in places, on a pink carbon-copy sheet.", "जय किसान ट्रेडर्स", "राम सिंह", "धान", "20/11/2026", 134, 2060, 60, 2300, [("तुलाई", 200), ("मजदूरी", 300)], "devanagari", {"net": 2100}, "Devanagari digits; net weight is wrong on the paper, the sums give 2000"),
    (7, "Black pen on the back of an old printed calendar page.", "नर्मदा ट्रेडिंग", "गोपाल शर्मा", "कपास", "21/11/2026", 91, 640, 16, 7000, [("तुलाई", 64), ("मजदूरी", 96), ("धर्मादा", 50)], "latin", {}, "an unusual deduction (dharmada, a charity charge)"),
    (8, "Blue ballpoint on a small white notepad sheet.", "Patel Traders, अनाज मंडी", "विजय पटेल", "मक्का", "23/11/2026", 165, 1120, 20, 2100, [("Weighing", 110), ("Labour", 140)], "latin", {}, "Hindi and English mixed"),
    (9, "Blue ballpoint on ruled paper, photographed at a slight angle in dim evening light with a hand's shadow across it.", "अन्नपूर्णा ट्रेडर्स", "सीता बाई", "बाजरा", "24/11/2026", 39, 450, 10, 2500, [("तुलाई", 44), ("मजदूरी", 66)], "latin", {}, "tilted and dim photo"),
]

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    md, key = ["# Gemini slip prompts\n\nMake each one in a new chat. Save as slip_02, slip_03, ... in this folder.\n"], []
    for n, look, trader, farmer, crop, date, no, gross, bags, rate, charges, digits, change, trap in SLIPS:
        net = gross - bags
        amount = net * rate / 100
        assert amount == int(amount)
        true = {"net": net, "rate": rate, "amount": int(amount), "paid": int(amount) - sum(c for _, c in charges)}
        shown = {**true, **change}
        lines = [trader, f"पर्ची नं. {no}, दिनांक {date}", f"किसान: {farmer}", f"फसल: {crop}", f"कुल वजन {gross} किलो",
                 f"बोरी वजन {bags} किलो", f"शुद्ध वजन {shown['net']} किलो"]
        if shown["rate"]:
            lines.append(f"भाव {shown['rate']} रु. प्रति क्विंटल")
        lines += [f"रकम {shown['amount']}", ", ".join(f"{k} {v}" for k, v in charges), f"भुगतान {shown['paid']}"]
        if digits == "devanagari":
            lines = [x.translate(DEV) for x in lines]
        key.append({"id": f"slip_{n:02d}", "source": "gemini", "digits": digits, "trap": trap, "lines": lines,
                    "printed": {"trader": trader, "slip_no": no, "date": date, "farmer": farmer, "crop": crop, "gross_kg": gross,
                                "bags_kg": bags, "net_kg": shown["net"], "rate_per_quintal": shown["rate"], "amount": shown["amount"],
                                "charges": dict(charges), "paid": shown["paid"]}, "sums_give": true})
        if look:
            md.append(f"## Slip {n}" + (f" ({trap})" if trap else "") + "\n\n```text\n" + STYLE.format(look=look) + "\n\n" + "\n".join(lines) + "\n```\n")
    (OUT / "prompts.md").write_text("\n".join(md), encoding="utf-8")
    (OUT / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    for k in key:
        print(k["id"], k["sums_give"], "| on paper:", k["printed"]["net_kg"], k["printed"]["rate_per_quintal"], k["printed"]["amount"], k["printed"]["paid"], "|", k["trap"])
