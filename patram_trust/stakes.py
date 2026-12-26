"""What a wrong value would cost: money or tax first, wording second.

This changes no decision. A name that nothing confirms still goes to a person, but after the values that change what is paid, claimed or filed.

    amount   quantities, prices, taxes, weights and totals
    code     numbers a payment or tax return is matched by: GSTIN, invoice number, date, HSN code, place of supply (it decides the kind of tax)
    text     names, descriptions, addresses
"""
from __future__ import annotations

import re

_TEXT = re.compile(r"(^|_)(name|description|address|crop)$")
_CODE = re.compile(r"gstin|hsn|(^|_)number$|date$|place_of_supply")
# Trade bills name their own columns. What is not clearly wording counts as money: the careful side.
_COLUMN_CODE = re.compile(r"(?i)\bhsn|\bsac\b|\bbatch|\bexp|expiry|\bcode\b")
_COLUMN_TEXT = re.compile(r"(?i)product|particular|description|\bitems?\b|\bname\b|\bmfg|\bmfr|manufacturer|\bcomp(any)?\b|\bpack(ing)?\b|goods|\blocn\b|\brack\b")


def stakes(key: str, column: str = "") -> str:
    """`column`: the heading of this cell, on trade bills only."""
    if key.startswith("cell."):
        return "code" if _COLUMN_CODE.search(column) else "text" if _COLUMN_TEXT.search(column) else "amount"
    kind = key.split(".")[-1]
    return "text" if _TEXT.search(kind) else "code" if _CODE.search(kind) else "amount"


def split(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """The values a person has to look at: (those that decide money or tax, names and descriptions)."""
    look = [r for r in rows if r["decision"] != "accept"]
    return [r for r in look if r["stakes"] != "text"], [r for r in look if r["stakes"] == "text"]
