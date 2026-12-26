"""Is this computer ready to check a judge's own bill? New bills, drawn at this moment, go through the real command.

    python scripts/smoke_test.py            # no GPU, no key: a stand-in reads. Tests everything around Patram, not Patram
    python scripts/smoke_test.py --api      # Patram reads them through BharatGen's API: 5 pages, about 40 questions, 3 minutes
    python scripts/smoke_test.py --gpu      # Patram reads them on this machine
    python scripts/smoke_test.py --seed 7   # the same bills again

The bills are not in results/ and nobody has seen them: a GST invoice, a PDF of two invoices, a very long till receipt and a mandi slip in quintals. Beside them lie files
that should fail politely: a damaged picture, a locked PDF. Two files have the same name. We know what is printed, so every accepted value is compared with it.

The stand-in gives the printed values back with one digit wrong in each JSON answer, and without token probabilities, like an API that does not send them. So its scores say
nothing about Patram; they show that no page stops the command and that a planted misread is not accepted.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from patram_trust import document  # noqa: E402
from patram_trust.api import UNSURE  # noqa: E402
from patram_trust.bill import BILL_PROMPT, number, plain  # noqa: E402
from patram_trust.extract import EXTRACT_PROMPT, MARKDOWN_PROMPT  # noqa: E402
from patram_trust.look import INVOICE, TOTALS  # noqa: E402
from patram_trust.planted import equal, one_digit  # noqa: E402
from patram_trust.score import judge as judge_value  # noqa: E402
from patram_trust.slip import SLIP_COPY_PROMPT, SLIP_PROMPT  # noqa: E402
from patram_trust.synth.invoice_data import sample_invoice  # noqa: E402
from scripts import check_document  # noqa: E402


def sheet(lines: list, width: int, size: int, margin: int = 40) -> Image.Image:
    """Lines of text on white paper; a list is a row of cells, spread over the width."""
    font, step = ImageFont.load_default(size), int(size * 1.7)
    page = Image.new("RGB", (width, 2 * margin + step * len(lines)), "white")
    draw = ImageDraw.Draw(page)
    for n, line in enumerate(lines):
        y = margin + n * step
        if isinstance(line, str):
            draw.text((margin, y), line, "black", font)
            continue
        edges = [margin + (width - 2 * margin) * sum(w for _, w in line[:i]) / sum(w for _, w in line) for i in range(len(line))]
        for (text, _), x in zip(line, edges):
            draw.text((x, y), text, "black", font)
    return page


def money(x: float) -> str:
    return f"{x:,.2f}"


def invoice(rng: random.Random) -> dict:
    t = sample_invoice(rng, rng.randrange(10**6)).ground_truth()
    heads, widths = ["No", "Description", "HSN", "Qty", "Rate", "GST %", "Amount"], [1, 6, 2, 1.5, 2.5, 1.5, 3]
    rows = [[str(i), it["description"], it["hsn"], f"{it['quantity']:g}", money(it["unit_price"]), f"{it['gst_rate']:g}%", money(it["taxable_value"])] for i, it in enumerate(t["line_items"], 1)]
    top = [f"# {t['seller_name']}", f"GSTIN: {t['seller_gstin']}", "", "TAX INVOICE", f"Invoice No: {t['invoice_number']}", f"Date: {t['invoice_date']}", "", f"Bill To: {t['buyer_name']}",
           f"GSTIN: {t['buyer_gstin']}", f"Place of Supply: {t['place_of_supply']}", ""]
    end = ["", f"Taxable Value: {money(t['taxable_value'])}"] + [f"{k.upper()}: {money(t[k])}" for k in ("cgst", "sgst", "igst") if t[k]]
    end += ([f"Round Off: {money(t['round_off'])}"] if t["round_off"] else []) + [f"Grand Total: {money(t['grand_total'])}", t["amount_in_words"]]
    table = ["| " + " | ".join(r) + " |" for r in (heads, ["---"] * 7, *rows)]
    lines = [x.removeprefix("# ") for x in top] + [list(zip(r, widths)) for r in (heads, *rows)] + end
    truth = {k: v for k, v in t.items() if k not in ("line_items", "amount_in_words")} | {f"items.{i}.{k}": v for i, it in enumerate(t["line_items"]) for k, v in it.items() if k != "unit"}
    look = "\n".join([f"invoice number | {t['invoice_number']}", f"invoice date | {t['invoice_date']}"] + [" | ".join(r[i] for i in (1, 2, 3, 4, 6)) for r in rows])
    return {"kind": "gst", "image": sheet(lines, 1200, 22), "truth": truth, "json": t, "page": "\n".join(top + table + end), "look": look}


def receipt(rng: random.Random) -> dict:
    goods = rng.sample(["Tea", "Sugar", "Rice", "Soap", "Bread", "Milk", "Butter", "Salt", "Biscuits", "Coffee", "Oil", "Flour"], 8)
    items = [{"name": g, "quantity": (q := rng.randint(1, 6)), "unit_price": (u := rng.randrange(12, 400)), "amount": q * u} for g in goods]
    total = sum(x["amount"] for x in items)
    cash = (total // 500 + 1) * 500
    t = {"seller_name": "CORNER SHOP", "date": "14/11/2026", "line_items": items, "subtotal": total, "total": total, "cash_paid": cash, "change": cash - total}
    rows = [[x["name"], str(x["quantity"]), money(x["unit_price"]), money(x["amount"])] for x in items]
    end = [["Subtotal", "", "", money(total)], ["Total", "", "", money(total)], ["Cash", "", "", money(cash)], ["Change", "", "", money(cash - total)]]
    lines = ["CORNER SHOP", "14/11/2026", ""] + [list(zip(r, (4, 1, 3, 3))) for r in rows] + [list(zip(r, (4, 1, 3, 3))) for r in end] + ["", "Thank you"] + [""] * 180 + ["Please come again"]      # a metre of paper
    truth = {k: v for k, v in t.items() if k != "line_items"} | {f"items.{i}.{k}": v for i, it in enumerate(items) for k, v in it.items()}
    page = "\n".join(["CORNER SHOP", "14/11/2026", *("| " + " | ".join(r) + " |" for r in rows + end)])
    return {"kind": "receipt", "image": sheet(lines, 420, 18, 20), "truth": truth, "json": t, "page": page, "look": ""}


def slip(rng: random.Random) -> dict:
    count = rng.randint(12, 60)
    gross, tare, rate = count * 50, count, rng.randrange(2000, 8000, 50)
    amount = (gross - tare) * rate / 100
    amount, cut = round(amount), {"Weighing": rng.randint(50, 150), "Labour": rng.randint(50, 150)}
    truth = {"gross_weight_kg": gross, "bag_weight_kg": tare, "net_weight_kg": gross - tare, "rate_per_quintal": rate, "amount": amount, "deductions_total": sum(cut.values()),
             "amount_paid": amount - sum(cut.values()), "slip_number": str(rng.randint(100, 900)), "date": "16/11/2026", "trader_name": "Test Mandi Traders", "farmer_name": "Example Farmer", "crop": "Wheat",
             "bag_count": count, "kg_per_bag": 50}
    lines = ["Test Mandi Traders", f"Slip No. {truth['slip_number']}", "Date 16/11/2026", "Farmer: Example Farmer", "Crop: Wheat", f"{count} bags x 50 kg", f"Gross weight: {gross / 100:g} quintal", f"Bag weight: {tare / 100:g} quintal",
             f"Net weight: {(gross - tare) / 100:g} quintal", f"Rate: {rate} per quintal", f"Amount: {amount}", *(f"{k}: {v}" for k, v in cut.items()), f"Amount paid: {truth['amount_paid']}"]
    asked = truth | {k: truth[k] / 100 for k in ("gross_weight_kg", "bag_weight_kg", "net_weight_kg")} | {"deductions": [{"name": k, "amount": v} for k, v in cut.items()]}
    return {"kind": "slip", "image": sheet(lines, 900, 30), "truth": truth, "json": {k: v for k, v in asked.items() if k not in ("deductions_total", "bag_count", "kg_per_bag")}, "page": "\n".join(lines), "look": ""}


def stand_in(bills: dict[str, dict], rng: random.Random):
    """ask(image, prompt, budget) from the printed values, with one digit wrong in every JSON answer. It knows which page it is by the order of the first questions."""
    order, now, planted = iter(bills.items()), {}, {}

    def ask(image, prompt: str, budget: int) -> dict:
        assert min(image.size) >= 1
        text = "<IDK> The value cannot be read."
        if prompt == MARKDOWN_PROMPT:
            now["name"], now["bill"] = next(order)
            text = now["bill"]["page"]
        elif prompt in (EXTRACT_PROMPT, BILL_PROMPT, SLIP_PROMPT, SLIP_COPY_PROMPT):
            if now["name"] not in planted:
                answer = json.loads(json.dumps(now["bill"]["json"]))
                spots = [(answer, k) for k in ("grand_total", "taxable_value", "seller_gstin", "total", "amount", "net_weight_kg") if answer.get(k)]
                spots += [(it, k) for it in answer.get("line_items", []) for k in ("quantity", "unit_price", "taxable_value", "amount") if it.get(k)]
                where, k = rng.choice(spots)
                new = one_digit(where[k], rng)
                where[k] = new if isinstance(where[k], str) else float(new)
                planted[now["name"]] = json.dumps(answer)
            text = planted[now["name"]]
        elif prompt == INVOICE:
            text = now["bill"]["look"]
        elif prompt == TOTALS:
            text = now["bill"]["page"]
        elif "GSTIN" in prompt and "What is" not in prompt:
            text = "\n".join(x for x in now["bill"]["page"].splitlines() if "GSTIN" in x)
        return {"text": text, "tokens": [text], "logprobs": [UNSURE], "alternatives": {}}
    return ask


def right(kind: str, key: str, value, truth) -> bool:
    name = key.split(".")[-1]
    if kind == "gst":
        return judge_value(name, value, truth) == "correct"
    if isinstance(truth, (int, float)):
        return number(value) is not None and abs(number(value) - truth) < 0.01
    return equal(value, truth) or plain(value) == plain(truth)


def run(folder: Path, seed: int, extra: list[str], load=None, show: bool = False) -> dict:
    """Draws the bills into `folder`, runs the command on it, compares. {"pages", "values", "accepted", "wrong": [...], "refused", "problems": [...]}"""
    rng = random.Random(seed)
    bills = {"two-page1": invoice(rng), "two-page2": invoice(rng), "bill": invoice(rng), "receipt": receipt(rng), "slip": slip(rng)}
    inbox, out = folder / "inbox", folder / "reports"
    inbox.mkdir()
    bills["bill"]["image"].save(inbox / "bill.png")
    bills["receipt"]["image"].save(inbox / "receipt.jpg", quality=90)
    bills["slip"]["image"].convert("L").save(inbox / "slip.png")
    bills["two-page1"]["image"].save(inbox / "two.pdf", save_all=True, append_images=[bills["two-page2"]["image"]], resolution=110)
    (inbox / "damaged.png").write_bytes((inbox / "bill.png").read_bytes()[:3000])
    (inbox / "not-a-pdf.pdf").write_bytes(b"this is not a PDF")
    order = ["bill", "receipt", "slip", "two-page1", "two-page2"]              # the command takes the files of a folder by name
    said, refused, start = io.StringIO(), "", time.time()
    with contextlib.redirect_stdout(sys.stdout if show else said):
        try:
            check_document.main([str(inbox), "--out", str(out), *extra], load=load or (lambda _: stand_in({k: bills[k] for k in order}, rng)))
        except SystemExit as e:
            refused = str(e)
    result = {"pages": 0, "values": 0, "accepted": 0, "wrong": [], "refused": refused, "problems": [], "seconds": time.time() - start}
    for name in order:
        file = out / f"{name}.json"
        if not file.exists() or not (out / f"{name}.html").exists():
            result["problems"].append(f"no report for {name}")
            continue
        d, bill = json.loads(file.read_text(encoding="utf-8"))["result"], bills[name]
        result["pages"] += 1
        if d["kind"] != bill["kind"]:
            result["problems"].append(f"{name}: taken for {document.KINDS[d['kind']]}")
        rows = {r["key"]: r for r in d["rows"]}
        for k, truth in bill["truth"].items():
            r = rows.get(k)
            result["values"] += truth not in (None, 0, 0.0)
            if r and r["decision"] == "accept" and d["page"] != "abstain":
                result["accepted"] += truth not in (None, 0, 0.0)
                if not (truth in (None, 0, 0.0) and r["value"] in (None, 0, 0.0)) and not right(bill["kind"], k, r["value"], truth):
                    result["wrong"].append(f"{name}, {r['field']}: printed {truth}, accepted {r['value']}")
    for broken in ("damaged.png", "not-a-pdf.pdf"):
        if broken not in refused:
            result["problems"].append(f"{broken} was not named as unreadable")
    return result


def main(argv: list[str] | None = None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", action="store_true")
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--keep", type=Path, help="keep the bills and the reports in this new folder")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    seed, real = a.seed if a.seed is not None else random.SystemRandom().randrange(10**6), a.api or a.gpu
    with tempfile.TemporaryDirectory() as tmp:
        folder = a.keep or Path(tmp)
        folder.mkdir(parents=True, exist_ok=True)
        r = run(folder, seed, ["--api"] if a.api else [], load=check_document.patram if a.gpu else None, show=real)
    print(f"\nReader: {'Patram' if real else 'a stand-in with one planted misread per page, no token probabilities'}. New bills, seed {seed}.")
    print(f"{r['pages']} of 5 pages read and reported, 2 broken files named and skipped, {r['seconds']:.0f} seconds")
    print(f"{r['accepted']} of {r['values']} printed values accepted, {len(r['wrong'])} of them wrong")
    for x in r["wrong"]:
        print("  accepted but wrong:", x)
    for x in r["problems"]:
        print("  PROBLEM:", x)
    print("not ready" if r["problems"] else "ready" + ("" if real else " (everything except Patram itself: add --api or --gpu for that)"))
    return r


if __name__ == "__main__":
    sys.exit(bool(main()["problems"]))
