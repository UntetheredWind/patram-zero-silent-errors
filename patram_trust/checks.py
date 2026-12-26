"""All checks on one page, combined per field: ok, suspect or repaired, with the reason.

This is evidence, not yet the accept / review / abstain decision (day 5). A repaired value is always marked as such and
keeps the original answer next to it.
"""
from __future__ import annotations

from .locate import locate, page_numbers
from .names import check_name
from .repair import check_gstin
from .score import normalise
from .signals import fields_of, rule_flags, words_flag


def check_page(rec: dict, markdown: str | None = None, rereads: list[dict] = ()) -> dict[str, dict]:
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
    for who in ("seller", "buyer"):
        r = check_name(pred.get(f"{who}_name"), fixed.get(f"{who}_gstin"))
        if r and r["status"] != "ok":
            note(f"{who}_name", "name", r["status"], r["value"], r["why"])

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
            if where["explained"] and half:
                note(k, "totals", "repaired", implied, why + ". CGST/SGST half rate; the full rate fits every total")
            elif where["explained"] and seen:
                note(k, "totals", "repaired", implied, why + f". {implied:g} fits every total and is in the second reading")
            else:
                note(k, "totals", "suspect", None, why + (f". The totals imply {implied:g}" if implied is not None else ""))
    if markdown and words_flag(pred, markdown).get("grand_total"):
        note("grand_total", "words", "suspect", None, "differs from the amount in words")
    for k, bad in rule_flags(fixed).get("state_vs_tax", {}).items():
        if bad:
            note(k, "state", "suspect", None, "states of seller and buyer do not match the tax type or place of supply")
    return out
