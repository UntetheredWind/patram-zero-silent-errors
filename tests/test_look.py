"""The enlarged second look: spaced-out numbers, what it may object to, and that it never approves anything. No GPU.

    python tests/test_look.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from patram_trust import document, look  # noqa: E402
from patram_trust.decide import LOOKED, decide  # noqa: E402
from patram_trust.look import lines_of, shows  # noqa: E402
from patram_trust.paper import paper_errors  # noqa: E402
from patram_trust.signals import fields_of  # noqa: E402
from scripts.score_stress import DATA, RUN, load  # noqa: E402


def spaced(v) -> str:
    return " ".join(str(v))


def perfect(pred: dict, change: dict | None = None) -> list[dict]:
    """What the look answers when it reads what `pred` says, apart from `change` = {field: other value}."""
    f = fields_of(pred) | (change or {})
    rows = [f"invoice number | {spaced(f['invoice_number'])}", f"invoice date | {spaced(f['invoice_date'])}"]
    for i in range(len(pred.get("line_items") or [])):
        rows.append(" | ".join([str(pred["line_items"][i]["description"]), *(spaced(f[f"items.{i}.{k}"]) for k in ("hsn", "quantity", "unit_price", "taxable_value"))]))
    sums = [f"{n} | {spaced(f[k] or 0)}" for n, k in (("taxable value", "taxable_value"), ("CGST", "cgst"), ("SGST", "sgst"), ("IGST", "igst"), ("round off", "round_off"), ("grand total", "grand_total"))]
    return [{"question": "lines", "text": "\n".join(rows)}, {"question": "totals", "text": "\n".join(sums)}]


def main() -> None:
    assert lines_of("Cotton Saree | 5 2 0 8 | 4 0 9 , 9 2 0 . 0 0\ndate | 0 8 - N o v - 2 5\nSDN BHD 5kg | 6 500") == ["Cotton Saree | 5208 | 409,920.00", "date | 08-Nov-25", "SDN BHD 5kg | 6500"]
    answer = ["invoice number | T 1 - 0 0 3 0 3 7\nLED Bulb 9W | 8 5 3 9 | 2 6 1\nCeiling Fan 1200 mm | 8 4 1 4 | 2"]
    assert shows("invoice_number", "T1-003037", None, answer) and not shows("invoice_number", "T1003037x", None, answer)
    assert shows("hsn", "8539", "LED Bulb 9W", answer) and not shows("hsn", "8414", "LED Bulb 9W", answer), "the code has to stand on the line of its article"
    twice = ["Fan | 8 4 1 4 | 2 | 1 9 5 0\nFan | 9 4 1 4 | 4 5 | 1 5 7 0"]
    assert shows("hsn", "9414", "Fan", twice, [45, 1570]) and not shows("hsn", "8414", "Fan", twice, [45, 1570]), "the same article twice: the other numbers tell the lines apart"
    assert not shows("quantity", 2, "Water Pump", answer) and not shows("hsn", "", "LED Bulb 9W", answer) and not shows("hsn", "8539", "LED Bulb 9W", [])

    n = objected = named = kept = 0
    for i, (rec, text, again, lab) in enumerate(load(ROOT / RUN, ROOT / DATA)):
        if not rec["pred"] or i % 3 and lab["condition"] != "misprint":
            continue
        old = decide(rec, text, again)
        same = decide(rec, text, again, perfect(rec["pred"]))
        order = {"accept": 2, "review": 1, "abstain": 0}
        for k, f in old["fields"].items():                # agreement proves nothing: nothing becomes acceptable through it
            assert order[same["fields"][k]["decision"]] <= order[f["decision"]], (rec["id"], k)
        blind = decide(rec, text, again, [])
        assert not [k for k, f in blind["fields"].items() if f["decision"] == "accept" and k.split(".")[-1] in LOOKED], "a look that shows nothing confirms nothing"
        for k, f in same["fields"].items():
            if f["decision"] == "accept" and k.split(".")[-1] in ("hsn", "invoice_number") and f["value"] == f["read"]:
                other = re.sub(r"\d", lambda m: str((int(m.group()) + 1) % 10), str(f["value"]), count=1)
                d = decide(rec, text, again, perfect(rec["pred"], {k: other}))["fields"][k]
                n, objected = n + 1, objected + (d["decision"] == "review")
        said = [e for e in paper_errors(rec, text, again) if e["what"] == "sum"]
        if said:
            named += all(e["sure"] for e in paper_errors(rec, text, again, perfect(rec["pred"])) if e["what"] == "sum")
            k = next(k for k in said[0]["fields"] if fields_of(rec["pred"])[k])
            doubt = [e for e in paper_errors(rec, text, again, perfect(rec["pred"], {k: 7})) if e["what"] == "sum"]
            kept += not any(e["sure"] for e in doubt) and not decide(rec, text, again, perfect(rec["pred"], {k: 7}))["page"] == "accept"
            n_paper = named
    print(f"codes the look shows differently: {objected} of {n} go to a person; bills said to be wrong: {named} confirmed by an equal look, {kept} taken back by a different one")
    assert n > 100 and objected >= 0.99 * n and named == kept == n_paper > 0

    # The reader asks for the look on invoices, and for the totals only when the paper is about to be blamed.
    jobs = {j[0]["id"]: j for j in load(ROOT / RUN, ROOT / DATA)}
    for i, totals in (("clean-01", 0), ("misprint-line-01", 2)):
        rec, text, again, _ = jobs[i]
        asked = []

        def ask(image, prompt, budget):
            asked.append((prompt, image.size))
            return {"text": text if prompt == document.MARKDOWN_PROMPT else "none"} if prompt != document.EXTRACT_PROMPT else rec
        r = document.read(ask, Image.new("RGB", (1191, 1353), "white"))          # the answers are given, so any page of that size will do
        assert sum(p == look.INVOICE for p, _ in asked) == 2 and sum(p == look.TOTALS for p, _ in asked) == totals and len(r["look"]) == 2 + totals, i
        assert all(size[0] >= 2000 for p, size in asked if p in (look.INVOICE, look.TOTALS)), "enlarged"
        document.judge(r)
    print("ok")


if __name__ == "__main__":
    main()
