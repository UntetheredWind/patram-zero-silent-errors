"""Anyone's own document: read it, work out what kind of bill it is, and judge every value with the rules for that kind.

Reading needs the GPU, judging does not. The answers can be saved and judged again anywhere, and are then judged the same way.

    gst       GST invoice, English or Hindi        decide.py
    trade     trade bill with columns of its own   ledger.py
    slip      mandi sale slip                      slip.py
    receipt   any other bill or receipt            bill.py
"""
from __future__ import annotations

import re
from datetime import date

from . import alone, hindi, look, sense
from .bill import BILL_PROMPT, decide_bill
from .decide import decide
from .discover import table_of
from .extract import EXTRACT_PROMPT, MARKDOWN_PROMPT, parse_json_answer
from .ledger import PROMPTS as TRADE_PROMPTS
from .ledger import decide_ledger
from .paper import paper_errors
from .reread import GSTIN_PROMPT, STRIPS, cut
from .signals import token_probs
from .slip import NUMBERS, SLIP_COPY_PROMPT, SLIP_PROMPT, decide_slip, from_text
from .stakes import stakes

KINDS = {"gst": "GST invoice", "trade": "Trade bill with its own columns", "slip": "Mandi sale slip", "receipt": "Bill or receipt, no special rules"}
PROMPTS = {"gst": {"extract": (EXTRACT_PROMPT, 1500)}, "trade": TRADE_PROMPTS, "receipt": {"bill": (BILL_PROMPT, 1800)},
           "slip": {"slip": (SLIP_PROMPT, 900), "slip_copy": (SLIP_COPY_PROMPT, 900)}}
_GST = re.compile(r"(?i)\bgstin|\b[csi]gst\b|जीएसटी|\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b")
_STOCK = re.compile(r"(?i)\bbatch|\bexp\b|expiry|\bm\.?r\.?p\b|\bp\.?t\.?r\b")          # columns only a wholesaler prints
_TRADE = re.compile(r"(?i)\bdis(c|count)?\b|\bsch|\bfree\b")
_SLIP = re.compile(r"(?i)mandi|quintal|kisan|farmer|मंडी|मण्डी|क्विंटल|किसान|आढ़त|बोरी|तुलाई")


def kind_of(page: str | None) -> str:
    """The kind of bill, from its page text alone. A wrong guess costs acceptances, not safety: every kind needs its own evidence."""
    page = page or ""
    found = {k for k, v in from_text(page).items() if k in NUMBERS and v is not None}
    if not _GST.search(page) and len(found) >= 3 and (_SLIP.search(hindi.plain(page)) or {"net_weight_kg", "rate_per_quintal"} <= found):
        return "slip"
    heads = " | ".join(map(str, (table_of(page, pad=False) or ([], []))[0]))
    if _GST.search(page):
        return "trade" if _TRADE.search(heads) or _STOCK.search(heads) else "gst"
    return "trade" if _STOCK.search(heads) else "receipt"


def read(ask, image, kind: str | None = None) -> dict:
    """{"kind", "chosen", "answers": {prompt: answer}, "rereads": [...], "look": [...] for invoices, "alone": {field: answer}}. `ask(image, prompt, budget)` is one question to Patram."""
    page = ask(image, MARKDOWN_PROMPT, 2500) if kind != "receipt" else None          # receipts need it only to be recognised as such
    chosen = kind or kind_of(page["text"])
    out = {"kind": chosen, "chosen": "by you" if kind else "from the page text", "answers": {"markdown": page} if page else {}, "rereads": []}
    for name, (prompt, budget) in PROMPTS[chosen].items():
        out["answers"][name] = ask(image, prompt, budget)
    if chosen == "gst":
        out["rereads"] = [{"strip": s, **ask(cut(image, box), GSTIN_PROMPT, 200)} for s, box in STRIPS.items()]
        out["look"] = look.take(ask, image, look.INVOICE)
        if any(e["what"] == "sum" for e in paper_errors(_invoice(out), page["text"], out["rereads"])):
            out["look"] += look.take(ask, image, look.TOTALS)          # before the paper is blamed
    if chosen in ("gst", "receipt") and (d := judge(out))["page"] == "review":
        article = {r["key"]: str(r["value"]) for r in d["rows"] if r["key"].endswith((".description", ".name")) and r["value"]}
        near = {r["key"]: article.get(re.sub(r"\w+$", "description" if chosen == "gst" else "name", r["key"])) for r in d["rows"]}
        out["alone"] = alone.ask_again(ask, image, d["rows"], near, "invoice" if chosen == "gst" else "receipt")
    return out


def _invoice(reading: dict) -> dict:
    a = reading["answers"]["extract"]
    return {**a, "pred": parse_json_answer(a.get("text") or "")}


def _label(k: str) -> str:
    m = re.match(r"items\.(\d+)\.(.+)", k)
    words = (m.group(2) if m else k).replace("_", " ")
    words = re.sub(r"\b(gstin|hsn|cgst|sgst|igst|gst)\b", lambda x: x.group().upper(), words)
    return f"line {int(m.group(1)) + 1}, {words}" if m else words


def judge(reading: dict, today: date | None = None) -> dict:
    """{"kind", "page": accept | review | abstain, "why", "paper": [what is wrong on the paper], "odd": [what does not make sense, sense.py; it changes no decision], "rows": [{"key", "field", "stakes", "decision", "value", "read", "why"}]}"""
    a, kind = reading["answers"], reading["kind"]
    text = lambda k: (a.get(k) or {}).get("text") or ""  # noqa: E731
    page, names = text("markdown"), {}
    if kind == "gst":
        d = decide(_invoice(reading), page, reading["rereads"], reading.get("look"))
    elif kind == "receipt":
        d = decide_bill(parse_json_answer(text("bill")), page if "markdown" in a else None, token_probs(a["bill"]) if a["bill"].get("tokens") else None)
    elif kind == "slip":
        d = decide_slip({k: text(k) for k in ("slip", "slip_copy")}, page)
    else:
        d = decide_ledger(text("table"), text("head"), page)
        names = {f"cell.{i}.{j}": f"line {i + 1}, {d['columns'][j] or f'column {j + 1}'}" for i, j in d["cells"]}
        cells = {f"cell.{i}.{j}": x for (i, j), x in sorted(d["cells"].items())}
        d = d | {"fields": d["head"] | cells, "paper": []}         # "both readings agree" proves nothing about the paper on real scans
    paper = d.get("paper") or [f["why"] for f in d["fields"].values() if f["why"].startswith("the paper does not add up")]
    rows = [{"key": k, "field": names.get(k) or _label(k), "stakes": stakes(k, names.get(k, "").partition(", ")[2]), **{x: f[x] for x in ("decision", "value", "read", "why")}}
            for k, f in d["fields"].items()]
    rows = [alone.add(r, reading["alone"][r["key"]].get("text") or "") if r["key"] in reading.get("alone", {}) else r for r in rows]
    cut_off = [k for k, r in a.items() if r.get("truncated")]
    if cut_off and d["page"] == "accept":
        d = d | {"page": "review", "why": "Patram's answer was cut off, so something may be missing"}
    return {"kind": kind, "page": d["page"], "why": d["why"], "paper": list(dict.fromkeys(paper)), "odd": sense.odd(kind, rows, page, today), "rows": rows, "cut_off": cut_off}
