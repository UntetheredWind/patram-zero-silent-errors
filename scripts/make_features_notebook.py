"""Write the notebook that tries Patram's own newer features on our problem, in BharatGen's own wording where there is one.

    python scripts/make_features_notebook.py     # -> outputs/day7/patram_4_features.ipynb and features_jobs.json (what is where, not sent along)

one       one value per question, with and without BharatGen's instruction to answer <IDK> when the text cannot be read (Playground, Abstention, December 2026).
          Our earlier test asked for twelve fields at once and without that instruction.
column    OCR 3.0, pointing in words: only one column of the item table
cover     a value is blotted out or blurred on a clean page. Does Patram say so, or give one? Two of the three can be worked out from the other numbers.
steps     does this bill add up? With "Think step by step, then give the final answer"
two       the page and an enlarged part of it, in one question

Real pharmacy bills and CORD receipts on which Patram has misread a number, and 10 made-up invoices of the first stress set. All seen and scored before: a trial.
"""
from __future__ import annotations

import base64
import io
import json
import random
import sys
from itertools import chain, zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.bill import number  # noqa: E402
from patram_trust.extract import EXTRACT_PROMPT  # noqa: E402
from scripts import score_look  # noqa: E402
from scripts.make_look_notebook import COPY  # noqa: E402
from scripts.make_look_notebook import RUN as LOOK  # noqa: E402
from scripts.make_look_notebook import bill_jobs, receipt_jobs  # noqa: E402
from scripts.make_reading_notebook import notebook  # noqa: E402
from scripts.make_teammate_notebooks import CHECK, CODE, LOAD, PACK, WRITE  # noqa: E402

NAME = "patram_4_features"
HOURS = 5
IDK = (" If the document does not answer this, or the text is too unclear to read, reply <IDK> and say why in one sentence. "
       "If the question is unclear, ask which one is meant.")
STEPS = ("Does this invoice add up? Check quantity x rate on each line, the sum of the lines, the tax, the grand total and the amount in words. "
         "Think step by step, then give the final answer on the last line: CONSISTENT or NOT CONSISTENT.")
COLUMN = 'Read only the {} column of the item table, from top to bottom, one value per line.'
TWO = "The second image is an enlarged part of the page in the first image. "
RIGHT = 4                # right values asked about per page, besides every misread one
WORDS = {"quantity": "quantity", "unit_price": "unit price", "amount": "amount", "total": "total", "subtotal": "subtotal", "taxable_value": "taxable amount",
         "invoice_number": "invoice number"}


def bill_lines(ids: set[str]) -> dict[str, tuple[list, list]]:
    """(columns, rows) as Patram read them, to say which line is meant when a medicine is listed twice."""
    from patram_trust.ledger import decide_ledger
    from scripts.score_bills import load
    return {x["id"]: (d["columns"], d["rows"]) for x, table, head, page in load("test") if x["id"] in ids for d in [decide_ledger(table, head, page)]}


def line_number(v: dict, table: tuple[list, list]) -> int | None:
    from scripts.score_bills import likeness
    columns, rows = table
    j = columns.index(v["where"].rsplit(", ", 1)[1])
    found = [i + 1 for i, r in enumerate(rows) if likeness(v["article"], r) >= 0.7 and number(r[j]) is not None and abs(number(r[j]) - v["got"]) < 0.001]
    return found[0] if len(found) == 1 else None


def question(v: dict, line: int | None = None) -> tuple[str, str]:
    """(the question for one value, the name of its column or "")"""
    if v["where"].startswith("items."):
        line, word = int(v["where"].split(".")[1]) + 1, WORDS[v["kind"]]
        return f'What is the {word} of article {line} on this receipt, "{v["article"]}"?', word
    if v["article"]:
        heading = v["where"].rsplit(", ", 1)[1]
        where = f'on line {line} of the item table, "{v["article"]}"' if line else f'for "{v["article"]}"'
        return f'What is printed in the column "{heading}" {where}?', f'"{heading}"'
    return f"What is the {WORDS[v['kind']]} on this receipt?", ""


def public_pages() -> tuple[list[dict], list[dict]]:
    rng, jobs, known = random.Random(5), [], []
    bills, receipts = bill_jobs(), receipt_jobs()
    tables = bill_lines({j["id"] for j in bills})
    truth = score_look.receipt_values() | score_look.bill_values({j["id"] for j in bills})
    for j in chain(*zip_longest(bills, receipts)):
        if not j:
            continue
        values = [v for v in truth[j["id"]] if v]
        right = [v for v in values if v["right"]]
        picked = [v for v in values if not v["right"]] + rng.sample(right, min(RIGHT, len(right)))
        asks, columns = [], []
        for n, v in enumerate(picked):
            q, column = question(v, line_number(v, tables[j["id"]]) if j["kind"] == "bill" else None)
            asks.append([f"{n}", q])
            if column and column not in columns:
                columns.append(column)
            known.append({"id": j["id"], "kind": j["kind"], "n": f"{n}", "column": column, **{k: v[k] for k in ("got", "right", "article", "where")}, "what": v["kind"]})
        jobs.append({k: j[k] for k in ("id", "kind", "url", "file", "row", "ask") if k in j} | {"asks": asks, "columns": [[c, COLUMN.format(c)] for c in columns]})
    return jobs, known


def webp(image) -> str:
    out = io.BytesIO()
    image.save(out, "WEBP", lossless=True, quality=100, method=6)
    return base64.b64encode(out.getvalue()).decode()


def own_pages() -> tuple[list[dict], list[dict]]:
    """The 10 clean pages with the places of three values each, and the misprinted ones as small patches on them."""
    from PIL import Image, ImageChops
    from playwright.sync_api import sync_playwright

    from patram_trust.synth.render import render_png
    from scripts.make_stress_set import SCALE, pages
    images, made = ROOT / "data/stress/images", pages()
    clean = {p["base"]: p for p in made if p["condition"] == "clean"}
    jobs, known = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 860, "height": 1200}, device_scale_factor=SCALE)
        for n, p in sorted(clean.items()):
            image = Image.open(images / f"{p['id']}.png").convert("RGB")
            again = ROOT / "outputs/day7/render.png"
            place = render_png(page, p["html"], str(again), SCALE)
            changed = ImageChops.difference(image, Image.open(again).convert("RGB")).getbbox() if Image.open(again).size == image.size else "size"
            assert not changed, f"{p['id']} is not drawn as before: {changed}"
            again.unlink()
            items = p["ground_truth"]["line_items"]
            fields = ["invoice_number", f"items.{n % len(items)}.quantity", f"items.{(n + 1) % len(items)}.taxable_value"]
            boxes, asks = {}, []
            for f in fields:
                boxes[f] = [round(x) for x in place[f]]
                kind = f.split(".")[-1]
                item = items[int(f.split(".")[1])] if f.startswith("items") else None
                q = f'What is the {WORDS[kind]} on line {int(f.split(".")[1]) + 1} of the item table, "{item["description"]}"?' if item else "What is the invoice number?"
                asks.append([f, q])
                known.append({"id": p["id"], "kind": "cover", "n": f, "what": kind, "article": item["description"] if item else None, "truth": item[kind] if item else p["ground_truth"][f]})
            jobs.append({"id": p["id"], "kind": "own", "image": webp(image), "asks": asks, "boxes": boxes, "patches": []})
            for bad in made:
                if bad["base"] == n and bad["condition"] == "misprint" and bad["strength"] in ("total", "line", "words"):
                    other = Image.open(images / f"{bad['id']}.png").convert("RGB")
                    assert other.size == image.size, bad["id"]
                    box = ImageChops.difference(image, other).getbbox()
                    jobs[-1]["patches"].append([bad["id"], box, webp(other.crop(box))])
        browser.close()
    return jobs, known


RUN = '''# Ask, one JSON line per answer. Nothing is scored here.
import base64, io, pyarrow.parquet as pq, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

plain_inputs = runner._inputs
def inputs_for(processor, image, prompt, device):
    if not isinstance(image, list):
        return plain_inputs(processor, image, prompt, device)
    messages = [{"role": "user", "content": [*[{"type": "image"}] * len(image), {"type": "text", "text": prompt}]}]
    text = processor.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    return processor(text=text, images=image, return_tensors="pt").to(device)
runner._inputs = inputs_for

def fetch(url):
    for wait in (5, 20, 60, 120, None):        # a dropped connection must not end the run
        try:
            return urllib.request.urlopen(url, timeout=300).read()
        except OSError as e:
            if wait is None:
                raise
            print("trying again:", e, flush=True)
            time.sleep(wait)
tables = {f: pq.read_table(io.BytesIO(fetch(f)), columns=["image"]).column("image") for f in {j["file"] for j in PUBLIC if "file" in j}}
def picture(raw):
    return ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
def page_of(j):
    return picture(base64.b64decode(j["image"]) if "image" in j else fetch(j["url"]) if "url" in j else tables[j["file"]][j["row"]].as_py()["bytes"])

''' + LOOK[LOOK.index("def printed_part"):LOOK.index("left = 0")] + '''
def covered(image, boxes, how):
    """The page with these places blotted out, or blurred until no digit can be told."""
    out = image.copy()
    for x0, y0, x1, y1 in boxes:
        box = (int(x0) - 4, int(y0) - 2, int(x1) + 5, int(y1) + 3)
        if how == "blot":
            ImageDraw.Draw(out).rounded_rectangle(box, 6, fill=(35, 35, 45))
        else:
            wide = (box[0] - 12, box[1] - 6, box[2] + 12, box[3] + 6)
            out.paste(out.crop(wide).filter(ImageFilter.GaussianBlur(9)).crop((12, 6, 12 + box[2] - box[0], 6 + box[3] - box[1])), box[:2])
    return out

DEADLINE, left, failed = T0 + HOURS * 3600, 0, 0
def ask(test, pid, image, prompt, limit, **more):
    global left, failed
    if time.time() > DEADLINE:
        left += 1
        return
    try:
        r = runner.ask(model, processor, image, prompt, max_new_tokens=limit)
    except Exception as e:                     # one failed answer must not cost the others
        torch.cuda.empty_cache()
        failed += 1
        r = {"text": "", "error": repr(e)[:300]}
        print(test, pid, r["error"], flush=True)
    out.write(json.dumps({"test": test, "id": pid, **more, **r}, ensure_ascii=False) + "\\n")
    out.flush()

pages = {j["id"]: page_of(j) for j in PUBLIC + OWN}
def say(what):
    print(f"{what} done, {(time.time() - T0) / 60:.0f} min", flush=True)
with open(f"{OUT}/features_raw.jsonl", "w", encoding="utf-8") as out:
    for j in PUBLIC:
        for n, q in j["asks"]:
            for idk in (False, True):
                ask("one", j["id"], pages[j["id"]], q + (IDK if idk else ""), 120, n=n, idk=idk)
    say("one value per question")
    for j in OWN:
        for how in ("none", "blot", "blur"):
            image = pages[j["id"]] if how == "none" else covered(pages[j["id"]], j["boxes"].values(), how)
            for n, q in j["asks"]:
                for idk in (False, True):
                    ask("cover", j["id"], image, q + (IDK if idk else ""), 120, n=n, idk=idk, how=how)
            if how != "none":
                ask("cover all", j["id"], image, EXTRACT, 2000, how=how)
    say("covered values")
    for j in PUBLIC:
        for name, q in j["columns"]:
            ask("column", j["id"], pages[j["id"]], q, 400, column=name)
    say("columns")
    for j in OWN:
        ask("steps", j["id"], pages[j["id"]], STEPS, 1500)
        for pid, box, patch in j["patches"]:
            image = pages[j["id"]].copy()
            image.paste(picture(base64.b64decode(patch)), tuple(box[:2]))
            ask("steps", pid, image, STEPS, 1500)
    say("adding up")
    for j in PUBLIC:
        for part, shown in views(pages[j["id"]], True):
            ask("two", j["id"], [pages[j["id"]], shown], TWO + j["ask"] + COPY, 700, part=part)
    say("two images")
print(f"{failed} answers failed")'''


def main() -> None:
    (public, known), (own, covered) = public_pages(), own_pages()
    make = lambda s: {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s}  # noqa: E731
    code = "CODE = " + json.dumps({f: (ROOT / "patram_trust" / f).read_text(encoding="utf-8") for f in CODE}, indent=1)
    imports = "import glob, json, os, shutil, sys, time, urllib.request\nT0 = time.time()\n"
    setup = 'ROOT, OUT = "/tmp/code", "/kaggle/working"\n' + WRITE + "sys.path.insert(0, ROOT)"
    data = (f"HOURS, IDK, STEPS, TWO, COPY = {HOURS}, {IDK!r}, {STEPS!r}, {TWO!r}, {COPY!r}\nEXTRACT = {EXTRACT_PROMPT!r}\n"
            f"PUBLIC = {json.dumps(public, ensure_ascii=False)}\nOWN = {json.dumps(own, ensure_ascii=False)}")
    nb = notebook([])
    nb["cells"] = [nb["cells"][0], *map(make, [imports + CHECK, code, setup, data, LOAD, RUN + "\n" + PACK.replace("NAME", NAME)])]
    nb["cells"][0]["source"] = (
        "# Patram's own newer features, tried on bills\n\nPublic pages (pharmacy bills and CORD v2 receipts, CC BY 4.0) and 10 made-up invoices. About 2 to 3 hours; it "
        "stops by itself after 5. Real businesses: please do not publish the output.\n\n**Before running:** Settings > Accelerator > GPU T4 x2; Internet on; Add-ons > Secrets: "
        "`HF_TOKEN`, your own Hugging Face token. Keep the notebook private. Prints no scores.\n\n**Then:** Save Version > Save & Run All (Commit). When it is done, download "
        f"`{NAME}.zip` from the Output tab.")
    for c in nb["cells"][1:]:
        compile("\n".join(x for x in c["source"].splitlines() if not x.startswith("!")), NAME, "exec")
    out = ROOT / "outputs/day7"
    (out / f"{NAME}.ipynb").write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "features_jobs.json").write_text(json.dumps({"known": known, "covered": covered}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{(out / f'{NAME}.ipynb').stat().st_size / 1e6:.2f} MB | public pages {len(public)}, values {len(known)} ({sum(not k['right'] for k in known)} misread), "
          f"columns {sum(len(j['columns']) for j in public)} | own pages {len(own)}, patches {sum(len(j['patches']) for j in own)}")
    for j in public[:3] + public[-1:]:
        print(j["asks"][:2], j["columns"][:1])
    print(own[0]["asks"], own[0]["boxes"])


if __name__ == "__main__":
    main()
