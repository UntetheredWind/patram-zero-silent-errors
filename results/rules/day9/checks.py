"""All checks on one page, combined per field: ok, suspect or repaired, with the reason.

This is evidence, not yet the accept / review / abstain decision (day 5). A repaired value is always marked as such and
keeps the original answer next to it.
"""
from __future__ import annotations

import re

from . import hindi
from .locate import locate, page_numbers
from .names import check_name
from .paper import in_cell, page_rows, paper_errors
from .repair import MAX_EDITS, check_gstin, clean, edits, fold, plausible
from .score import normalise
from .signals import fields_of, rule_flags, words_flag


# The heading above the buyer's block, in English and Hindi.
_BUYER = re.compile(r"(?i)bill(?:ed)?[ -]*to|buyer|customer|recipient|consignee|ship(?:ped)?[ -]*to|प्राप्तकर्ता|क्रेता|खरीद|ग्राहक|"
                    r"माल भेजने")
_GSTIN = re.compile(r"(?<![0-9A-Za-z])(?=[0-9A-Za-z]*\d[0-9A-Za-z]*\d)[0-9A-Za-z]{13,17}(?![0-9A-Za-z])")


def gstins_by_place(markdown: str | None) -> tuple[list[str], list[str]]:
    """GSTIN-like strings printed (before, after) the buyer's heading: the seller's come first."""
    text = markdown or ""
    m = _BUYER.search(text)
    near = [(g.start(), g.group()) for g in _GSTIN.finditer(text)
            if re.search(r"(?i)gst|जीएस|जी\.?\s?एस", text[max(0, g.start() - 25):g.start()])]
    if not m:       # the heading was misread: the seller's GSTIN still comes first
        first = near[:1]
        return [g for _, g in first], [g for _, g in near[1:] if first and edits(g.upper(), first[0][1].upper()) > MAX_EDITS]
    return [g for i, g in near if i < m.start()], [g for i, g in near if i >= m.start()]


_COLUMNS = {"quantity": re.compile(r"(?i)\bqty|quantity|मात्रा"), "unit_price": re.compile(r"(?i)\brate|price|(?<![\u0900-\u097f])दर(?![\u0900-\u097f])")}
_OTHER_KIND = re.compile(r"(?i)credit\s*note|debit\s*note|क्रेडिट\s*नोट|डेबिट\s*नोट")


def other_document(markdown: str | None) -> str | None:
    """'credit note' if the page is one: it prints the number and date of the original invoice next to its own."""
    m = _OTHER_KIND.search(markdown or "")
    return ("debit note" if re.search("(?i)debit|डेबिट", m.group()) else "credit note") if m else None


def swapped_columns(pred: dict, markdown: str | None) -> list[int]:
    """Lines whose quantity and price changed places against the table in the page text. Their product is the same."""
    num = lambda x: normalise("unit_price", str(x).translate(hindi.DIGITS)) if x is not None else None  # noqa: E731
    pairs, where = set(), {}
    for line in (markdown or "").splitlines():
        cells = [c.strip() for c in line.split("|")]
        heads = {k: i for k, rx in _COLUMNS.items() for i, c in enumerate(cells) if rx.search(c) and not re.search(r"%|gst|जीएस", c, re.I)}
        if len(heads) == 2:
            where = heads
        elif where and len(cells) > max(where.values()):
            pairs.add((num(cells[where["quantity"]]), num(cells[where["unit_price"]])))
    out = []
    for i, it in enumerate(pred.get("line_items") or []):
        q, p = (num(it.get(k)) if isinstance(it, dict) else None for k in ("quantity", "unit_price"))
        if None not in (q, p) and q != p and (q, p) not in pairs and (p, q) in pairs:
            out.append(i)
    return out


def check_page(rec: dict, markdown: str | None = None, rereads: list[dict] = (), look: list[dict] | None = None) -> dict[str, dict]:
    """{field: {"status", "value", "read", "check", "why"}} for every field that is not blank."""
    pred = rec.get("pred") or {}
    f = fields_of(pred)
    out = {k: {"status": "ok", "value": v, "read": v, "check": "", "why": ""} for k, v in f.items() if v is not None}

    def note(k, check, status, value=None, why=""):
        if k in out and (out[k]["status"] == "ok" or status == "suspect"):
            out[k] |= {"status": status, "check": check, "why": why,
                       "value": out[k]["read"] if value is None or status == "suspect" else value}

    fixed = dict(pred)
    for k in ("seller_gstin", "buyer_gstin"):
        r = check_gstin(rec, k, markdown, rereads)
        if r and r["status"] != "ok":
            note(k, "gstin", r["status"], r["value"], f"{r['why']} [{r['source']}]")
        if r:
            fixed[k] = r["value"]
    # Whose GSTIN is it? The JSON answer sometimes gives the buyer's number to the seller, and a valid check character
    # says nothing about that. The page text shows which one stands above the buyer's heading.
    before, after = gstins_by_place(markdown)
    same = lambda g, places: any(edits(clean(g).upper(), p.upper()) <= MAX_EDITS for p in places)  # noqa: E731
    seller, buyer = fixed.get("seller_gstin"), fixed.get("buyer_gstin")
    if seller and same(seller, after) and before and not same(seller, before):
        real = {fold(g) for g in before}
        g = real.pop() if len(real) == 1 else ""
        why = "this is the buyer's GSTIN; another one stands above the buyer's heading"
        out["seller_gstin"] = {"status": "suspect", "value": out["seller_gstin"]["read"], "read": out["seller_gstin"]["read"],
                               "check": "whose", "why": why + (f": {g}" if plausible(g) else "")}
        fixed["seller_gstin"] = None
    elif seller and buyer and clean(seller).upper() == clean(buyer).upper():
        for k in ("seller_gstin", "buyer_gstin"):
            out[k] = {"status": "suspect", "value": out[k]["read"], "read": out[k]["read"], "check": "whose",
                      "why": "the same GSTIN was read for seller and buyer"}
            fixed[k] = None
    elif seller and not buyer and not (markdown and same(seller, before)):
        note("seller_gstin", "whose", "suspect", None, "the only GSTIN read; it may be the buyer's")
    for who in ("seller", "buyer"):
        r = check_name(pred.get(f"{who}_name"), fixed.get(f"{who}_gstin"))
        if r and r["status"] != "ok":
            note(f"{who}_name", "name", r["status"], r["value"], r["why"])

    count, cells = page_rows(pred, markdown)
    printed = lambda k: k.startswith("items.") and in_cell(k.split(".")[-1], f[k], cells[int(k.split(".")[1])] or {}) is True  # noqa: E731
    where = locate(rec, markdown)
    if where:
        numbers = page_numbers(markdown)
        for k, implied in where["suspects"].items():
            half = k.endswith("gst_rate") and implied is not None and implied == 2 * (normalise("gst_rate", f[k]) or 0)
            # The implied value must also have been read by Patram, and not just be some other number on the page: either
            # the second reading lacks the old value, or the new one mends several equations at once.
            seen = implied is not None and round(abs(implied), 3) in numbers and (
                round(abs(normalise(k.split(".")[-1], f[k]) or 0), 3) not in numbers or where["mends"][k] > 1)
            why = "does not fit: " + "; ".join(where["failing"])
            if printed(k) and not half:         # both readings show it in this very cell: nothing was misread, so nothing is repaired
                note(k, "totals", "suspect", None, why + (f". The totals imply {implied:g}, but both readings show {f[k]}" if implied is not None else ""))
            elif where["explained"] and half:
                note(k, "totals", "repaired", implied, why + ". CGST/SGST half rate; the full rate fits every total")
            elif where["explained"] and seen:
                note(k, "totals", "repaired", implied, why + f". {implied:g} fits every total and is in the second reading")
            else:
                note(k, "totals", "suspect", None, why + (f". The totals imply {implied:g}" if implied is not None else ""))
    if markdown and words_flag(pred, markdown).get("grand_total"):
        note("grand_total", "words", "suspect", None, "differs from the amount in words")
    # Asked for JSON, Patram sometimes writes what would fit instead of what is printed, or mixes two lines up.
    for i, row in enumerate(cells):
        for k in ("description", "hsn", "quantity", "unit_price", "taxable_value"):
            field = f"items.{i}.{k}"
            if count and row is None and field in out:
                note(field, "lines", "suspect", None, "the page text shows no such line")
            if row and field in out and in_cell(k, out[field]["value"], row) is False:
                note(field, "cell", "suspect", None, f"the page text shows {row[k]!r} in this place")
    if count and count > len(cells):
        for k in out:
            if k.startswith("items."):
                note(k, "lines", "suspect", None, f"the page text shows {count} lines, this answer has {len(cells)}: a line is missing")
    for i in swapped_columns(pred, markdown):
        for k in ("quantity", "unit_price"):
            note(f"items.{i}.{k}", "columns", "suspect", None, "quantity and price changed places against the table on the page")
    kind = other_document(markdown)
    if kind:
        for k in ("invoice_number", "invoice_date"):
            note(k, "document", "suspect", None, f"this is a {kind}: it also prints the original invoice's number and date")
    for k in f:
        if k.endswith(".hsn") and k in out and not re.fullmatch(r"\d{4}(\d\d){0,2}", re.sub(r"\s", "", str(f[k]))):
            note(k, "hsn", "suspect", None, "an HSN or SAC code has 4, 6 or 8 digits")
    for k, bad in rule_flags(fixed).get("state_vs_tax", {}).items():
        if bad:
            note(k, "state", "suspect", None, "states of seller and buyer do not match the tax type or place of supply")
    for e in paper_errors(rec, markdown, rereads, look):
        for k in e["fields"]:
            if k in out:        # what is printed stays as it is, whatever would fit better
                out[k] = {"status": "suspect", "value": out[k]["read"], "read": out[k]["read"], "check": "paper" if e["sure"] else e["what"],
                          "why": ("the paper is wrong: " if e["sure"] else "") + e["why"]}
    return out
