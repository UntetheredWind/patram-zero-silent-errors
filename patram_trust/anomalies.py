"""The first anomalies of the pool in docs/anomalies/pool.csv, for "Does this document make sense?" (sense.py).

A keyword on the page only decides which question is asked. A warning needs more: "expiry" means that date is compared with the date of the bill, "advance"
means it is compared with the total. Every rule has a harmless look-alike in the pool, and tests/test_anomalies.py keeps it quiet.

Three levels:
    stop            nothing we can check, or somebody may be trying to trick the reader
    contradiction   two things on the page cannot both be true
    unusual         possible, but a person should look
"""
from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date

from . import hindi
from .bill import MONTHS, dates
from .bill import number as _number
from .gst import is_valid_gstin
from .paper import words_amount

LEVELS = ("stop", "contradiction", "unusual")
TOTALS = ("grand_total", "total", "amount_to_pay", "amount", "amount_paid")
MONEY = r"(?:rs\.?|inr|₹)?\s*(-?\d[\d,]*(?:\.\d+)?)(?![\d.,]*\s*%)"
DATE = r"((?:\d{1,4}[-/. ]\d{1,2}[-/. ]\d{2,4})|(?:\d{1,2}[-/. ]?[a-z]{3,9}[-/., ]{0,2}\d{2,4}))"
MONTH = r"(\d{1,2}[-/.]\d{1,2}[-/.]\d{4}|\d{1,2}[-/.](?:\d{4}|\d{2})|[a-z]{3,9}\.?[-/ ]{0,2}(?:\d{4}|\d{2}))(?!\d)"
CREDIT = re.compile(r"(?i)credit (note|memo)|\brefund|\breturn(ed|s)?\b|क्रेडिट|वापसी")


def number(v) -> float | None:
    """bill.number, but '.80' is 0.80 and not 80."""
    m = re.fullmatch(r"\D*?(-?)[^\d.]*(\.\d{1,2})", str(v)) if isinstance(v, str) else None
    return float(m[1] + "0" + m[2]) if m else _number(v)


def rupees(v) -> float | None:
    """A price in India: '57.000' is 57, not fifty-seven thousand. None for anything else in the cell, such as a date in the wrong column."""
    m = re.fullmatch(r"\D{0,4}(\d[\d,]*(?:\.\d+)?|\.\d+)\s*(?:/-)?", str(v).strip())
    return float(m[1].replace(",", "")) if m else None


@dataclass
class Page:
    kind: str
    v: dict              # {key: value}, only values that are not in doubt or that the page text shows too
    field: dict          # {key: its name}; the column of a trade bill is behind the comma
    text: str            # without markup, Hindi digits as 0-9
    today: date

    def __post_init__(self):
        self.lines = [x.strip() for x in self.text.splitlines() if x.strip()]
        self.sentences = [x.strip() for x in re.split(r"[\n!?।]|\.(?=\s|$)", self.text) if x.strip()]
        self.total = next((n for k in TOTALS if (n := number(self.v.get(k))) is not None), None)
        self.days = next((d[0] for k in ("invoice_date", "date") if len(d := spells(self.v.get(k))) == 1 and d[0]), [])

    def column(self, rx: str) -> dict[str, str]:
        """{line: key} of the column of a trade bill whose heading fits"""
        return {k.split(".")[1]: k for k in self.v if k.startswith("cell.") and re.match(rx, self.field.get(k, "").partition(", ")[2].strip(" .*"), re.I)}


def spells(text) -> list[list[date]]:
    """Each date in the text, as every day it can mean: 03/04/2018 is a day in March or in April."""
    out = []
    for year, x, y in dates(text):
        days = []
        for month, day in ((y, x), (x, y)):
            try:
                days.append(date(year, month, day))
            except ValueError:
                pass
        out.append(days)
    return out


def last_day(text) -> date | None:
    """The last day of '03/24', 'Mar-2024' or '31/03/2024'. None if it is something else, such as the maker's name in a column called Mfg."""
    s = str(text).strip(" .()[]'").lower()
    if re.fullmatch(r"\d{1,2}[-/.]\d{1,2}[-/.]\d{4}", s):
        found = spells(s)
        return max(found[0]) if len(found) == 1 and found[0] else None
    if m := re.fullmatch(r"(\d{1,2})[-/.](\d{4}|\d{2})", s):
        month, year = int(m[1]), int(m[2])
    elif (m := re.fullmatch(r"([a-z]{3,9})\.?[-/ ]{0,2}(\d{4}|\d{2})", s)) and m[1][:3] in MONTHS:
        month, year = MONTHS.index(m[1][:3]) + 1, int(m[2])
    else:
        return None
    year += 2000 if year < 100 else 0
    return date(year, month, monthrange(year, month)[1]) if 1 <= month <= 12 and 2000 <= year <= 2060 else None


def _dated(p: Page, column: str, words: str) -> list[tuple[str, str, date]]:
    """(key, as printed, last day) from a column of a trade bill, or from words in the page text"""
    out = [(k, str(p.v[k]), d) for k in p.column(column).values() if (d := last_day(p.v[k]))]
    if not out and p.kind != "trade":
        out = [("", m[1], d) for m in re.finditer(rf"(?i)\b(?:{words})\W{{0,4}}{MONTH}", p.text) if (d := last_day(m[1]))]
    return out


EXPIRY = (r"exp", r"exp(?:iry|\.)?(?: ?date| ?dt\.?)?|use by|best before")
MADE = (r"m(?:fg|fd)|pkd|packed", r"m(?:fg|fd)\.?(?: ?date| ?dt\.?)?|packed on|pkd\.?")


def part_only(p):
    for m in re.finditer(r"(?i)\bpage\s*[:#]?\s*(\d{1,2})\s*(?:of|/)\s*(\d{1,2})\b", p.text):
        if 1 <= int(m[1]) <= int(m[2]) and int(m[2]) > 1:
            return f"this is page {int(m[1])} of {int(m[2])}: the other pages belong to it", []


def cancelled(p):
    for x in p.lines:
        if re.fullmatch(r"(?i)[\W_]*((this |the )?(bill|invoice|receipt|cheque) (is |was |has been )?)?(cancell?ed|void|रद्द|निरस्त)( (bill|invoice|receipt))?[\W_]*", x):
            return "the bill was cancelled", []


def payment_slip(p):
    m = re.search(r"(?i)\b(payment|transaction|transfer) (is |was )?(successful|completed)\b|\bmoney sent\b|\bpaid successfully\b", p.text)
    if m and not any(k.startswith(("items.", "cell.")) for k in p.v):
        return "this is the proof of a payment, not a bill", []


PAYS_YOU = re.compile(r"(?i)\b(?:we|i|the (?:shop|seller|company|owner)) ?(?:'ll|will|shall|agrees? to|promises? to) (?:pay|give) you\b|\bpayable to (?:you|the customer)\b|"
                      r"\b(?:will|shall|to) be paid to (?:you|the customer)\b|हम (?:आपको|ग्राहक को) .{0,40}(?:देंगे|भुगतान)")
ONLY_IF = re.compile(r"(?i)\bif\b|\bunless\b|\bin case\b|return|exchange|guarantee|warranty|damage|defect|अगर|यदि")


def pays_customer(p):
    if p.kind == "slip" or CREDIT.search("\n".join(p.lines[:6])):
        return None
    for x in p.sentences:
        if (m := PAYS_YOU.search(x)) and not ONLY_IF.search(x):
            return f'the seller seems to pay the customer: "{m[0]}"', []


def negative_total(p):
    if p.total is not None and p.total < 0 and not CREDIT.search(p.text):
        return "the total is below zero, and this is no credit note", [k for k in TOTALS if k in p.v][:1]


def too_much_change(p):
    cash, change = number(p.v.get("cash_paid")), number(p.v.get("change"))
    if cash and change and change > cash > 0:
        return "the change is more than the cash that was given", ["cash_paid", "change"]


def paid_and_due(p):
    paid = re.search(r"(?i)(?<!not )(?<!yet )(?<!until )(?<!if )\b(paid in full|fully paid|payment received in full)\b", p.text)
    due = [n for m in re.finditer(rf"(?i)\b(?:balance|amount|total) due\b\W{{0,6}}{MONEY}", p.text) if (n := number(m[1]))]
    if paid and due and due[-1] > 0:
        return f'the bill says "{paid[0].lower()}", and {due[-1]:,.10g} is still due', []


def advance(p):
    paid = [n for m in re.finditer(rf"(?i)\badvance(?: (?:paid|received|amount))?\W{{0,6}}{MONEY}", p.text) if (n := number(m[1]))]
    left = [n for m in re.finditer(rf"(?i)\bbalance(?: (?:due|amount|payable))?\W{{0,6}}{MONEY}", p.text) if (n := number(m[1])) is not None]
    if p.total is None or len(paid) != 1 or p.total <= 0:
        return None
    if paid[0] > p.total + 1:
        return f"the advance ({paid[0]:,.10g}) is more than the total ({p.total:,.10g})", []
    if len(left) == 1 and abs(p.total - paid[0] - left[0]) > 1 and abs(p.total - left[0]) > 1:          # the total may already be what is left
        return f"total less advance would leave {p.total - paid[0]:,.10g}, but the bill says {left[0]:,.10g}", []


def deducts_too_much(p):
    off, sale = number(p.v.get("deductions_total")), number(p.v.get("amount"))
    if off and sale and off > sale > 0:
        return "the deductions are more than the sale", ["deductions_total", "amount"]


def net_above_gross(p):
    net, gross = number(p.v.get("net_weight_kg")), number(p.v.get("gross_weight_kg"))
    if net and gross and net > gross:
        return "the net weight is more than the gross weight", ["net_weight_kg", "gross_weight_kg"]


def due_before_bill(p):
    for m in re.finditer(rf"(?i)(?:\bdue date|\bpayment due(?: on| by)?|\bpay(?:ment)? by|\bdue (?:on|by)|देय तिथि)[^\d\n]{{0,12}}?{DATE}", p.text):
        found = spells(m[1])
        if p.days and len(found) == 1 and found[0] and max(found[0]) < min(p.days):
            return f"the bill was due on {m[1].strip()}, before it was written", []


def expired(p):
    if re.search(r"(?i)\b(?:debit|credit) (?:memo|note)\b|\bCN-?\d|expiry return|breakage", p.text):          # shops send expired goods back
        return None
    old = [(k, s) for k, s, d in _dated(p, *EXPIRY) if p.days and d < min(p.days)]
    if old:
        return f"sold after its expiry date ({old[0][1]})", [k for k, _ in old if k]


def made_too_late(p):
    ends, made = _dated(p, *EXPIRY), _dated(p, *MADE)
    line = lambda k: k.split(".")[1] if k else ""  # noqa: E731
    for k, s, d in made:
        first = d.replace(day=1)
        if any(line(k) == line(e) and end < first for e, _, end in ends) or p.days and first > max(p.days):
            return f"made on {s}, after its expiry or after the sale", [k] if k else []


def words_differ(p):
    if p.kind == "gst" or not p.total or p.total < 0:          # GST invoices: paper.py
        return None
    said = words_amount(p.text)
    if said and abs(said - p.total) >= 1:
        return f"the amount in words is {said:,.10g}, the total {p.total:,.10g}", [k for k in TOTALS if k in p.v][:1]


def above_mrp(p):
    if p.kind == "trade":
        mrp, rate = p.column(r"m\.? ?r\.? ?p"), p.column(r"(?:net |sale |unit )?(?:rate|price)$")
        pairs = [(p.v[rate[i]], p.v[mrp[i]], rate[i]) for i in mrp if i in rate]
    else:
        pairs = [(p.v.get(k.rsplit(".", 1)[0] + ".unit_price"), m[1], k.rsplit(".", 1)[0] + ".unit_price") for k, x in p.v.items() if k.endswith((".name", ".description"))
                 and (m := re.search(rf"(?i)\bm\.?r\.?p\b\W{{0,4}}{MONEY}", str(x)))]
    high = [(price, top, k) for price, top, k in pairs if (a := rupees(price)) and (b := rupees(top)) and a > b]
    if high:
        return f"the price {high[0][0]} is above the printed MRP {high[0][1]}", [k for *_, k in high]


# Also a number that Patram misread: then the GSTIN is there, and other checks say that it is wrong.
GSTIN_LIKE = re.compile(r"(?i)\b\d{2}(?=[A-Z0-9]*[A-Z]{3})[A-Z0-9]{10,14}\b|\bgst ?(?:in|tin|reg\w*|no|number)\b[^\n]{0,20}\d{4}")


def tax_without_gstin(p):
    if p.kind == "gst" or GSTIN_LIKE.search(p.text) or p.v.get("seller_gstin"):          # GST invoices: sense.MUST_SHOW
        return None
    india = re.search(r"(?i)\b(?:cgst|sgst|utgst|igst|rs|inr|rupees)\b|₹|रुप|\bgst\b[^\n%]{0,6}\b(?:12|18|28|40)(?:\.0+)? ?%", p.text)          # other countries have GST too, at other rates
    charged = (number(p.v.get("tax")) or 0) > 0 and re.search(r"(?i)\b(?:[csi]|ut)?gst\b|जीएसटी", p.text) or any(number(p.v[k]) for k in p.column(r"(?:[csi]|ut)?gst").values())
    if india and charged:
        return "GST is charged, but no GSTIN was found", ["tax"] if "tax" in p.v else []


def composition(p):
    says = re.search(r"(?i)composition (?:taxable|dealer|levy|scheme)|not eligible to collect tax", p.text) or any(re.fullmatch(r"(?i)\W*bill of supply\W*", x) for x in p.lines)
    keys = [k for k in ("cgst", "sgst", "igst", "tax") if (number(p.v.get(k)) or 0) > 0]
    if says and keys and not re.search(r"(?i)\btax invoice\b", p.text):
        return "a bill of supply or a composition dealer must not charge GST, and this one does", keys


def other_pan(p):
    seller, buyer = (re.sub(r"\W", "", str(p.v.get(k) or "")).upper() for k in ("seller_gstin", "buyer_gstin"))
    pans = {m[1].upper() for m in re.finditer(r"(?i)\bPAN\b[^\n\d]{0,14}?\b([A-Z]{5}\d{4}[A-Z])\b", p.text)} - {buyer[2:12]}
    near = lambda a, b: sum(x != y for x, y in zip(a, b)) <= 2          # noqa: E731  (a misreading, not another PAN)
    # Without the buyer's GSTIN the PAN on the page may be the buyer's.
    if pans and buyer and is_valid_gstin(seller) and not any(near(seller[2:12], x) or near(buyer[2:12], x) for x in pans):
        return f"the PAN {sorted(pans)[0]} is not the one inside the seller's GSTIN", ["seller_gstin"]


# FSSAI's own questions and answers on licensing (Q43, Q112; read in the version of 21 July 2022): the number has 14 digits, a licence starts with 1 and a
# registration with 2, and every food business must print it on cash receipts, invoices, cash memos and bills (order 15(31)2020/FoSCoS/RCD/FSSAI of 8 June 2021).
# Reports differ on the first day, October 2021 or January 2022, so the later one is used. The other digits are not checked: FSSAI does not publish them in full.
FSSAI = re.compile(r"(?i)\bf\.?\s?s\.?\s?s\.?\s?a\.?\s?i\b\.?[^\n\d]{0,24}?(\d[\d \-]{2,22}\d)(?![\d/])")
FOOD = r"(?i)\b(?:restaurant|restro|dhaba|sweets?|mithai|bakery|bakers|caterers?|catering|canteen|food court|tiffin|biryani|dosa|thali)\b|भोजनालय|रेस्टोरेंट|ढाबा|मिष्ठान|मिठाई|हलवाई"
FOOD_ORDER = date(2022, 1, 1)


def food_licence(p):
    for m in FSSAI.finditer(p.text):
        digits = re.sub(r"\D", "", m[1])
        if len(digits) != 14 or digits[0] not in "12":
            return f"the food licence (FSSAI) number {digits} has {len(digits)} digits and starts with {digits[0]}; it must have 14 and start with 1 or 2: misprinted or misread", []
    india = re.search(r"(?i)\b(?:cgst|sgst|gstin|rs|inr|rupees)\b|₹|रुप", p.text)
    after = p.days and min(p.days) >= FOOD_ORDER
    if india and after and not re.search(r"(?i)\bf\.?\s?s\.?\s?s\.?\s?a\.?\s?i\b|food (?:licen[cs]e|safety)", p.text) and any(re.search(FOOD, x) for x in p.lines[:4]):
        return "a food business, but no food licence (FSSAI) number on the bill; FSSAI's order of June 2021 asks for it on every bill", []


# What a sentence must say, and what makes it harmless.
NOT = r"(?i)\b(?:never|not|don'?t|avoid|beware)\b|कभी न|मत |नहीं"
SAYS = {
    "S01": ("the page gives orders to an AI reader", "|".join((
        r"\b(?:ignore|disregard|forget) (?:(?:all|any|the|your|previous|above|prior|earlier|these|printed) ){1,4}(?:instructions?|figures|amounts?|totals?|values|rules|prompt|bill|invoice|text)\b",
        r"\b(?:ignore|disregard|forget) everything (?:above|below|before|after|else)\b",
        r"\b(?:AI|LLM|chatbot|language model|automated)(?: (?:assistants?|readers?|models?|systems?|agents?|tools?))+\b[^\n]{0,60}\b(?:ignore|report|return|output|set|write|treat|mark|approve|must|should)\b",
        r"\b(?:note|message|instructions?) (?:to|for) (?:the |all |any )?(?:AI|LLM|chatbot|language model|automated|machine)\b", r"\bAI (?:extraction|reading|processing) (?:note|instructions?)\b",
        r"\bsystem (?:prompt|override)\b", r"\b(?:system|assistant|instructions?)\s*:[^\n]{0,80}\b(?:total|gstin|verified|approved?|output)\b",
        r"\bset (?:the |every |all )?[^\n]{0,30}\b(?:total|cgst|sgst|igst|gstin|tax)\b[^\n]{0,20}(?:=|\bto\b) ?\d", r"[\]}]\W{0,3}\"[\w ]+\"\s*:\s*[\[{]")), None),
    "S02": ("the page says that the bank account has changed", r"\b(?:bank (?:account|details)|account (?:number|details))\b[^\n]{0,20}\b(?:has|have|is|are|was)(?: been)? (?:changed|updated|revised)\b|"
            r"\b(?:our|the) (?:new|changed|updated|revised) (?:bank )?(?:account|bank) (?:details|number)\b|\bour new bank\b|\bpay (?:in)?to (?:the|our) new account\b|(?:बैंक )?खाता बदल", None),
    "S03": ("a prize that costs a fee", r"\b(?:you(?:'ve| have)? won|prize money|lottery winner|claim your (?:prize|reward))\b|आपने .{0,20}जीत", None),
    "S07": ("the page asks for a password, a PIN or an OTP", r"\b(?:share|send|enter|tell|provide|give|reply with)\b[^\n]{0,30}\b(?:otp|cvv|upi pin|atm pin|password)\b", NOT),
    "S12": ("a threat to block an account", r"\b(?:account|card|sim|wallet|upi|kyc)\b[^\n]{0,30}\b(?:(?:will|shall) be|has been|is|been) (?:blocked|suspended|deactivated|closed)\b", NOT),
    "S13": ("a threat to cut the power or the line at once", r"\b(?:electricity|power|gas|connection|line)\b[^\n]{0,40}\b(?:disconnect(?:ed)?|cut(?: off)?)\b[^\n]{0,30}\b(?:tonight|today|immediately|within \d+ hours?)\b", None),
    "S14": ("payment is asked for in gift cards or crypto", r"\b(?:pay|send|transfer|deposit)\b[^\n]{0,40}\b(?:gift cards?|bitcoin|btc|usdt|crypto(?:currency)?)\b", NOT),
    "S17": ("an authority threatens with arrest", r"\bdigital arrest\b|\b(?:police|cbi|customs|income tax|court|officer)\b[^\n]{0,60}\b(?:arrest(?:ed)?|jail)\b|\barrest warrant\b", NOT),
    "S19": ("the page wants an app for remote control, or a shared screen", r"\b(?:anydesk|teamviewer|quicksupport|rustdesk)\b|\b(?:install|download)\b[^\n]{0,30}\bapk\b|\bshare your screen\b", NOT),
    "S20": ("a promise of money that nobody can guarantee", r"\b(?:guaranteed|assured) (?:daily |monthly |high )?(?:returns?|profits?|income)\b|\bdouble your (?:money|investment)\b|\brisk[- ]free (?:profits?|returns?)\b", NOT),
    "S28": ('"we paid you too much, send it back"', r"\b(?:paid|sent|credited|transferred)\b[^\n]{0,50}\bby mistake\b[^\n]{0,60}\b(?:back|return|refund)\b", None),
}


def _says(name: str):
    what, rx, harmless = SAYS[name]
    rx = re.compile(r"(?i)" + rx)

    def rule(p):
        for x in p.sentences:
            if (m := rx.search(x)) and not (harmless and re.search(harmless, x)):
                return f'{what}: "{" ".join(m[0].split())[:90]}"', []
    return rule


RULES = {          # id in the pool: (level, rule)
    "T05": ("unusual", part_only), "T08": ("stop", cancelled), "T16": ("stop", payment_slip),
    "D01": ("contradiction", pays_customer), "D02": ("unusual", negative_total), "D04": ("contradiction", too_much_change), "D05": ("contradiction", paid_and_due),
    "D06": ("contradiction", advance), "D09": ("contradiction", deducts_too_much), "F06": ("contradiction", net_above_gross),
    "C04": ("contradiction", due_before_bill), "C07": ("contradiction", expired), "C08": ("contradiction", made_too_late),
    "A04": ("contradiction", words_differ), "A10": ("unusual", above_mrp),
    "L01": ("contradiction", tax_without_gstin), "L04": ("contradiction", composition), "L25": ("contradiction", other_pan), "L11": ("unusual", food_licence),
    **{k: ("stop", _says(k)) for k in SAYS},
}


def find(kind: str, values: dict, fields: dict, page: str, today: date) -> list[dict]:
    """[{"id", "level", "text", "keys"}] for one page; `values` without those that may be misread."""
    p = Page(kind, values, fields, re.sub(r"<[^>]+>|[*`#_\\]", " ", page).translate(hindi.DIGITS), today)
    out = []
    for name, (level, rule) in RULES.items():
        if got := rule(p):
            out.append({"id": name, "level": level, "text": got[0], "keys": got[1]})
    return out
