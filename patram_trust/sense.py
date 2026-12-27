"""Does this document make sense? A warning beside the decisions; it changes none of them.

The other checks ask whether Patram read the page rightly and whether its numbers agree. A cricket table that adds up passes them, and so does a bill
from the year 2099. This one asks two more questions: is it a bill at all, and can what it says be true?

Every rule is a fact that can be looked up: the calendar, the day GST began, the HSN chapters, the letters a PAN can have, CGST Rule 46. Names
and prices are not judged: there is no rule that tells a strange name from a made-up one. More questions of the same kind, taken from a pool of 242
(docs/anomalies), are in anomalies.py: who pays whom, goods past their expiry, tax without a GSTIN, a changed bank account.

What it cannot do: say that a document is genuine. A careful fake with sensible values gives no warning, whoever or whatever made it. So the
report never says more than "nothing odd found". Whether a seller exists only the GST portal can tell.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from . import anomalies, hindi
from .anomalies import TOTALS
from .anomalies import spells as _spells
from .bill import number
from .gst import GSTIN_RE, PAN_ENTITY_TYPES, is_valid_gstin

GST_BEGAN = date(2017, 7, 1)
OLD = 20                    # years; nobody enters or pays such a receipt
RATES = {0, 0.1, 0.25, 1, 1.5, 3, 5, 6, 7.5, 12, 18, 28, 40}
RATES |= {r / 2 for r in RATES}          # CGST and SGST are printed as halves
SERVICES = {9954, *range(9961, 9970), *range(9971, 9974), *range(9981, 9990), *range(9991, 10000)}      # headings of chapter 99
EXAMPLE_PANS = ("AAAAA0000A", "ABCDE1234F", "ABCDE1234A", "AAAAA1111A", "XXXXX0000X", "AAACA1111A")
MUST_SHOW = {"seller_name": "seller name", "seller_gstin": "seller GSTIN", "invoice_number": "invoice number", "invoice_date": "invoice date"}

# Four things every bill talks about, in the languages of our test sets. A page needs two of them.
BILL_WORDS = [re.compile(x, re.I) for x in (
    r"\b(tax )?(invoice|bill|receipt|memo|voucher|challan|credit note|debit note|struk|nota|faktur|resit)\b|बिल|बीजक|चालान|रसीद|नोट|इनवॉ?इस",
    r"₹|[$€£]|/-|\b(rs|inr|rp|rm|idr|myr|usd|rupees?|amount|amt|price|rate|mrp|harga|jumlah)\b|राशि|मूल्य|रुपये|रुपए|दर\b|भाव",
    r"\b((sub|grand)?[ -]?total|payable|balance due|amount due|rounding|round off)\b|कुल|देय",
    r"\b(qty|quantity|pcs|cash|tunai|changed?|kembali(an)?|paid|bayar|card|visa|debit|e-?money|go-?pay|ovo|discount|disc|tax|gst|gstin|hsn|sac|vat|ppn|cashier|kasir|batch|pack|edc|qris|debet|service|pb[1i])\b|मात्रा|जीएसटी|भुगतान|नकद|छूट")]
_OTHER = re.compile(
    r"(?i)\W*((pro[- ]?forma|performa)( invoice| bill)?|(rough |cost |price )?estimate|(price )?quotation|price list|(purchase|sales|work) order|delivery (challan|note)|packing list|"
    r"(bank |account )statement|statement of accounts?|(salary|pay) ?slip|mark ?-?sheet|report card|curriculum vitae|resume|menu|question paper|"
    r"(registration |experience |birth |degree )?certificate( of [a-z ]{3,30})?|(specimen|sample|dummy|draft)( tax)?( invoice| bill| receipt| copy)?|"
    r"प्रो ?फ़?फ?़?ॉ?र्मा( बीजक| बिल| इनवॉ?इस)?|कोटेशन|अनुमान पत्र|नमूना( बिल| बीजक)?)\W*")
_ADMITS = re.compile(
    r"(?i)lorem ipsum|(this is )?not an? (valid |real |genuine |actual )?(tax )?(invoice|bill|receipt)\b|\b(your|insert) (company|business|shop) name\b|\bcompany name here\b|"
    r"\bfor (demonstration|training|illustration|illustrative|testing|demo) purposes?\b|\bthis is an? (sample|specimen|dummy|fake|test) [a-z]+")


def _date(v, gst: bool, today: date) -> str | None:
    text = str(v).translate(hindi.DIGITS).strip()
    found = _spells(text)
    if any(not days for days in found) or not found and re.fullmatch(r"\d{1,4}\s?[-/.]\s?\d{1,2}\s?[-/.]\s?(\d{4}|\d{2})", text):
        return f"there is no such day: {v}"
    if len(found) != 1:
        return None
    days = found[0]
    if not re.search(r"\d{4}", text) and min(days).year > today.year + 1:          # '99 is not 2099
        days = [date(d.year - 100, d.month, min(d.day, 28)) for d in days]
    if days[0].year - today.year in (56, 57):          # Vikram Samvat, still written on slips
        return None
    if min(days) > today + timedelta(days=1):          # a day of grace for time zones and wrong clocks
        return f"the date {v} is in the future"
    if gst and max(days) < GST_BEGAN:
        return f"the date {v} is before GST began (1 July 2017)"
    if today.year - max(days).year > OLD:
        return f"the date {v} is more than {OLD} years ago"
    return None


def _code(v) -> str | None:
    code = re.sub(r"\D", "", str(v).translate(hindi.DIGITS))
    if len(code) not in (4, 6, 8):          # the reading checks ask about these
        return None
    if code[:2] in ("00", "77"):
        return f"HSN code {code} does not exist: there is no chapter {code[:2]}"
    if code[:2] == "99" and (int(code[:4]) not in SERVICES or len(code) == 8):
        return f"service code {code} does not exist"
    return None


def _gstin(v) -> str | None:
    g = re.sub(r"\W", "", str(v)).upper()
    if g[2:12] in EXAMPLE_PANS:
        return f"GSTIN {g} is an example number, not a real one"
    if GSTIN_RE.match(g) and is_valid_gstin(g) and g[5] not in PAN_ENTITY_TYPES:
        return f"GSTIN {g} cannot exist: no PAN has {g[5]} as its fourth letter"
    return None


def _page(page: str) -> list[str]:
    """What the page says about itself."""
    bare = re.sub(r"<[^>]+>|[*`#_\\]", " ", page)
    out = []
    for line in bare.splitlines():
        if "|" not in line and (m := _OTHER.fullmatch(line)):
            out.append(f'the page calls itself "{" ".join(m[1].split())}", not a bill')
    if m := _ADMITS.search(bare):
        out.append(f'the page says "{" ".join(m[0].split())}"')
    return list(dict.fromkeys(out))


def like_a_bill(page: str) -> bool | None:
    """Does the page use at least two of the four kinds of words every bill has? None if there is too little text, the reading broke off in a loop, or the page is in a script we have no words for."""
    letters = re.findall(r"[^\W\d_]", re.sub(r"<[^>]+>|No extractable content|markdown", " ", page))
    if len(letters) < 40 or re.search(r"(\|\s*){40}|(\w)\2{39}", page) or sum(not (c < "\u0250" or "\u0900" <= c <= "\u097f") for c in letters) > len(letters) / 4:
        return None
    return sum(bool(rx.search(page)) for rx in BILL_WORDS) >= 2


def odd(kind: str, rows: list[dict], page: str | None, today: date | None = None) -> list[dict]:
    """[{"level": stop | contradiction | unusual, "text": what does not make sense, "keys": the values it is about, "id": its number in the pool, if it is from there}]; the most serious first. Empty if nothing odd was found, which proves nothing.
    `rows` as document.judge or finish.settle give them. A value still in doubt may be a misreading: it counts only if the page text shows it too."""
    today, out = today or date.today(), {}
    say = lambda text, *keys, level="contradiction": out.setdefault(text, (level, []))[1].extend(keys) if text else None  # noqa: E731
    v = {r["key"]: r["read"] if r["value"] is None and r.get("by") is None else r["value"] for r in rows}
    v = {k: x for k, x in v.items() if x not in (None, "")}
    gst, page = kind == "gst", (page or "").translate(hindi.DIGITS)
    text, open_ = re.sub(r"<[^>]+>|[*`\\\s]", "", page).upper(), {r["key"] for r in rows if r["decision"] != "accept" and r.get("by") is None}
    shown = lambda k, x: k not in open_ or re.sub(r"\s", "", str(x)).upper().translate(hindi.DIGITS) in text  # noqa: E731

    articles = [k for k in v if k.startswith(("items.", "cell."))]
    if page.strip():
        if kind != "slip" and like_a_bill(page) is False:
            say("this does not read like a bill", level="stop")
        elif rows and not articles and not any(k in v for k in TOTALS):
            say("no article and no total was found: this may not be a bill", level="stop")
        for what in _page(page):
            say(what, level="stop")
    if gst and articles:
        for k, name in MUST_SHOW.items():
            if k not in v:
                say(f"a GST invoice must show this, and it was not found: {name}", k, level="unusual")

    for k, x in v.items():
        if not shown(k, f"{number(x) or 0:g}%" if k.endswith("gst_rate") else x):
            continue
        name, column = k.split(".")[-1], next((r["field"] for r in rows if r["key"] == k), "") if k.startswith("cell.") else ""
        if name in ("date", "invoice_date"):
            say(_date(x, gst, today), k)
        elif name.endswith("gstin"):
            say(_gstin(x), k)
        elif name == "hsn" or re.search(r"(?i)\bhsn\b", column):
            say(_code(x), k)
        elif name == "gst_rate" and (rate := number(x)) is not None and round(rate, 3) not in RATES:
            say(f"{rate:g}% is not a GST rate", k)
        elif k in TOTALS and number(x) == 0:
            say("the total is zero", k, level="unusual")
    plain = lambda k: re.sub(r"\W", "", str(v.get(k) or "")).upper()  # noqa: E731
    same = plain("seller_gstin")
    if same and same == plain("buyer_gstin") and (not open_ & {"seller_gstin", "buyer_gstin"} or text.count(same) > 1):
        say("seller and buyer have the same GSTIN", "seller_gstin", "buyer_gstin")
    if gst and len(n := re.sub(r"\s", "", str(v.get("invoice_number") or ""))) > 16:
        say(f"the invoice number has {len(n)} characters; GST allows 16", "invoice_number", level="unusual")
    found = [{"level": level, "text": text, "keys": keys} for text, (level, keys) in out.items()]
    if page.strip():
        found += anomalies.find(kind, {k: x for k, x in v.items() if shown(k, x)}, {r["key"]: r["field"] for r in rows}, page, today)
    return sorted(found, key=lambda x: anomalies.LEVELS.index(x["level"]))
