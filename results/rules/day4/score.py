"""Field-level scoring of an extraction against ground truth.

Each field is judged correct/wrong/missing after normalisation (dates to ISO, money to paise,
GSTINs uppercased, names case- and punctuation-folded). A field the model leaves null counts as
"missing", never as correct, except tax heads that are legitimately absent (e.g. IGST on an
intra-state invoice), where null and 0 are both right.
"""
from __future__ import annotations

import re
from datetime import datetime

from .extract import HEADER_FIELDS, ITEM_FIELDS
from .gst import STATE_CODES, STATE_NAME_TO_CODE

MONEY_FIELDS = {"taxable_value", "cgst", "sgst", "igst", "round_off", "grand_total"}
OPTIONAL_ZERO = {"cgst", "sgst", "igst", "round_off"}
DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d-%b-%Y", "%d %B %Y", "%d-%b-%y",
                "%d %b %Y", "%d/%m/%y", "%d-%m-%y", "%B %d, %Y", "%d-%B-%Y"]


def norm_money(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = re.sub(r"(?i)rs\.?|inr|₹|,|\s", "", str(v))
    if s in {"", "-", "null", "None"}:
        return None
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def norm_date(v):
    if not v:
        return None
    s = str(v).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return s  # unparseable: compared verbatim, will almost surely be wrong


def norm_text(v):
    if v is None:
        return None
    s = re.sub(r"[^a-z0-9& ]+", " ", str(v).lower())
    s = re.sub(r"\bm s\b|\bms\b", " ", s)
    return re.sub(r"\s+", " ", s).strip() or None


def norm_id(v):
    if v is None:
        return None
    return re.sub(r"\s+", "", str(v)).upper() or None


def norm_state(v):
    if v is None:
        return None
    s = str(v)
    m = re.search(r"\b(\d{2})\b", s)
    for name, code in STATE_NAME_TO_CODE.items():
        if name in s.lower():
            return STATE_CODES[code]
    if m and m.group(1) in STATE_CODES:
        return STATE_CODES[m.group(1)]
    return s.strip()


def norm_number(v):
    if v is None:
        return None
    try:
        return round(float(re.sub(r"[%,\s]", "", str(v))), 3)
    except ValueError:
        return None


NORMALISERS = {
    "invoice_number": norm_id, "invoice_date": norm_date, "seller_name": norm_text,
    "seller_gstin": norm_id, "buyer_name": norm_text, "buyer_gstin": norm_id,
    "place_of_supply": norm_state, "description": norm_text, "hsn": norm_id,
    "quantity": norm_number, "unit_price": norm_money, "gst_rate": norm_number,
}


def normalise(field: str, v):
    if field in MONEY_FIELDS:
        return norm_money(v)
    return NORMALISERS.get(field, lambda x: x)(v)


def judge(field: str, pred, gold) -> str:
    """'correct' | 'wrong' | 'missing'."""
    p, g = normalise(field, pred), normalise(field, gold)
    if field in OPTIONAL_ZERO and (g in (None, 0.0)):
        return "correct" if p in (None, 0.0) else "wrong"
    if p is None:
        return "missing"
    if isinstance(g, float) and isinstance(p, float):
        return "correct" if abs(p - g) < 0.005 else "wrong"
    return "correct" if p == g else "wrong"


def score_invoice(pred: dict | None, gold: dict) -> list[dict]:
    """One row per field: {field, pred, gold, verdict}. Line items are matched by position."""
    pred = pred or {}
    rows = []
    for k in HEADER_FIELDS:
        rows.append({"field": k, "pred": pred.get(k), "gold": gold.get(k), "verdict": judge(k, pred.get(k), gold.get(k))})
    p_items = pred.get("line_items") or []
    for i, gi in enumerate(gold.get("line_items", [])):
        pi = p_items[i] if i < len(p_items) and isinstance(p_items[i], dict) else {}
        for k in ITEM_FIELDS:
            rows.append({"field": f"items.{i}.{k}", "pred": pi.get(k), "gold": gi.get(k), "verdict": judge(k, pi.get(k), gi.get(k))})
    return rows
