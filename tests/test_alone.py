"""One doubtful value asked for alone: a refusal is recognised, and nothing becomes acceptable through it. No GPU.

    python tests/test_alone.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from patram_trust import document  # noqa: E402
from patram_trust.alone import IDK, MOST, question, refuses  # noqa: E402
from scripts.score_stress import DATA, RUN, load  # noqa: E402

REFUSED = ["<IDK> The amount for line 2 is obscured by a black redaction box.", "", 'The "Qty" cell on line 1 (Glimison M2) is blank — no quantity is printed there.',
           "The invoice number isn't readable on this page — the value next to \"Invoice No.\" has been covered. The page does show the date as 03 December 2026.",
           'The "Amount" cell is too faint and smudged to read with confidence, so I\'m replying <IDK>.', "The quantity on line 4 is partly obscured, so the leading digits cannot be read."]
GIVEN = ["TI-003037", "The quantity on line 3 is **5 Pcs**.", 'The "Amount" column reads **151.26**. The figure is clear, though there\'s a small mark after it that I can\'t make out.', "The total on this receipt is **24,500**."]


def main() -> None:
    assert [refuses(x) for x in REFUSED + GIVEN] == [True] * len(REFUSED) + [False] * len(GIVEN)
    assert question("items.2.quantity", "Wireless Mouse", "invoice") == 'What is the quantity on line 3 of the item table, "Wireless Mouse"?'
    assert question("items.0.amount", "BAKSO", "receipt") == 'What is the amount of article 1 on this receipt, "BAKSO"?' and question("invoice_number", None, "invoice") == "What is the invoice number on this invoice?"

    pages = asked = 0
    for rec, text, again, lab in load(ROOT / RUN, ROOT / DATA)[::6]:
        for reply in ("<IDK> It is smudged.", "The value is **7**."):
            seen = []

            def ask(image, prompt, budget):
                if prompt.endswith(IDK):
                    seen.append(prompt)
                    return {"text": reply}
                return {"text": text} if prompt == document.MARKDOWN_PROMPT else rec if prompt == document.EXTRACT_PROMPT else {"text": "none"}
            r = document.read(ask, Image.new("RGB", (300, 400), "white"), "gst")
            before, after = document.judge({k: v for k, v in r.items() if k != "alone"}), document.judge(r)
            assert before["page"] == after["page"] and len(seen) <= MOST and len(seen) == len(r.get("alone", {}))
            for a, b in zip(before["rows"], after["rows"]):
                assert (a["decision"] == "accept") == (b["decision"] == "accept") and (a == b or b["key"] in r["alone"]), "only what goes to a person changes, and it still does"
                if b["key"] in r.get("alone", {}):
                    assert b["decision"] == ("abstain" if "<IDK>" in reply else "review") and (b["value"] is None) == ("<IDK>" in reply) and b["read"] == a["read"]
            pages, asked = pages + 1, asked + len(seen)
    print(f"{pages} readings, {asked} questions about single values")
    assert asked > 20
    print("ok")


if __name__ == "__main__":
    main()
