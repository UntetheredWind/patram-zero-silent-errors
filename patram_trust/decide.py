"""Accept, review or abstain, for every field and for the page.

    accept    there is positive evidence for the value: a sum it takes part in works out, or a check character and its
              place on the page agree, or both readings of the page give the same code
    review    a check failed, an enlarged second look did not show the value, or nothing on the page can confirm the value; the reason is always given
    abstain   there is no value to offer: Patram left it blank, or the page as a whole is unreliable

No failed check is not enough to accept. Values in Devanagari digits and names in Hindi are what Patram reads worst (measured
on 11 invoices), so they need more: digits need every sum on the page and the amount in words, Hindi names need a person.
"""
from __future__ import annotations

from . import hindi
from .checks import check_page
from .locate import page_numbers
from .look import row_of, shows
from .paper import in_total, paper_errors
from .score import normalise
from .signals import Equation, agreement_flags, equations, fields_of, token_probs, words_flag

MUST_HAVE = ("invoice_number", "invoice_date", "seller_name", "seller_gstin", "taxable_value", "grand_total")
MANY_HINDI_DIGITS = 10     # below this a few stray ones may be a list number or a stamp
HESITANT = 0.7             # names and codes take part in no sum; below this token probability a person looks
LOOKED = ("invoice_number", "invoice_date", "hsn", "description")     # no sum contains these: if an enlarged look was taken, it has to show them too
UNRELIABLE = 0.6           # share of doubtful fields at which the page is handed back instead of listing them one by one


def _a_paisa_away(value: float, numbers: set[float]) -> float | None:
    """Sums allow for rounding, so a last digit off by one still "works". If the second reading does not show the value but
    shows a number one or two paise from it, that number is returned: one of the two readings is wrong."""
    v = round(abs(value), 3)
    if v in numbers:
        return None
    close = sorted(n for n in numbers if 0 < abs(n - v) <= 0.0201)
    return close[0] if close else None


def decide(rec: dict, markdown: str | None = None, rereads: list[dict] = (), look: list[dict] | None = None) -> dict:
    """{"page": accept | review | abstain, "why": str, "fields": {name: {"decision", "value", "read", "why"}}, "paper": what is
    wrong on the paper itself, in plain words}"""
    paper = [e["why"] for e in paper_errors(rec, markdown, rereads, look) if e["sure"]]
    probs = token_probs(rec) if rec.get("tokens") else {}
    checked = check_page(rec, markdown, rereads, look)
    f = fields_of(rec.get("pred"))
    hindi_numbers = hindi.hindi_digits(markdown) >= MANY_HINDI_DIGITS
    now = f | {k: c["value"] for k, c in checked.items() if c["status"] == "repaired"}
    eqs, vals = equations(now), Equation.values(now)
    works = {k for eq in eqs if eq.holds(vals) for k in eq.fields}
    fails = {k for eq in eqs if not eq.holds(vals) for k in eq.fields}
    words = words_flag(now, markdown).get("grand_total") if markdown else None
    solid = bool(eqs) and not fails and words is False
    differs = agreement_flags(rec.get("pred"), markdown) if markdown else {}
    numbers = page_numbers((markdown or "").translate(hindi.DIGITS))

    texts = [r.get("text") or "" for r in look or () if r["question"] == "lines"]

    out = {}
    for k, v in f.items():
        c, kind = checked.get(k), k.split(".")[-1]
        if c is None:
            if k in MUST_HAVE:
                out[k] = {"decision": "abstain", "value": None, "read": None, "why": "not read"}
            continue
        row = {"decision": "accept", "value": c["value"], "read": c["read"], "why": c["why"]}
        out[k] = row
        if c["status"] == "suspect":
            row["decision"] = "review"
        elif c["status"] == "repaired":
            row["why"] = "corrected: " + c["why"]
        elif k in vals:
            line = ".".join(k.split(".")[:2]) + ".taxable_value"
            if kind in ("cgst", "sgst", "igst", "round_off") and not vals[k]:
                row["decision"] = "accept" if "grand_total" in works else "review"
                row["why"] = "" if "grand_total" in works else "no sum confirms it"
            elif hindi_numbers and not solid:
                row |= {"decision": "review", "why": "Hindi digits; not every sum and the amount in words confirm it"}
            elif k not in works:
                row |= {"decision": "review", "why": "no sum confirms it"}
            elif kind in ("quantity", "unit_price") and checked.get(line, {}).get("status") == "suspect":
                row |= {"decision": "review", "why": "its line amount is in doubt"}
            elif kind in ("quantity", "unit_price", "taxable_value") and line in fails and markdown and \
                    round(abs(normalise(kind, v) or 0), 3) not in numbers:
                row |= {"decision": "review", "why": "the second reading does not show it"}
            elif k == "grand_total" and markdown and in_total(k, c["value"], markdown) is False:
                row |= {"decision": "review", "why": "the second reading shows no such total; it may have been worked out, not read"}
            if row["decision"] == "accept" and c["status"] == "ok" and vals[k] and (near := _a_paisa_away(vals[k], numbers)) is not None:
                row |= {"decision": "review", "why": f"the second reading shows {near:,.2f}, a paisa away; a sum cannot tell these apart"}
        elif hindi.is_hindi(v) and kind != "place_of_supply":
            row |= {"decision": "review", "why": "Hindi name or description: nothing on the page can confirm it"}
        elif kind in ("invoice_number", "invoice_date", "hsn"):
            if hindi_numbers and kind != "hsn":
                row |= {"decision": "review", "why": "Hindi digits; no check covers this field"}
            elif differs.get(k, True):
                row |= {"decision": "review", "why": "the second reading does not show it"}
        elif kind in ("seller_name", "buyer_name", "description") and differs.get(k, True):
            row |= {"decision": "review", "why": "the second reading does not show it"}
        if row["decision"] == "accept" and c["status"] == "ok" and kind in ("seller_name", "buyer_name", "description", "invoice_number", "hsn") \
                and probs.get(k, {}).get("min", 1.0) < HESITANT:
            row |= {"decision": "review", "why": f"Patram hesitated here (probability {probs[k]['min']:.2f}), and no sum can confirm it"}
        article, others = row_of(f, k)
        if row["decision"] == "accept" and look is not None and kind in LOOKED and not shows(kind, row["value"], article, texts, others):
            row |= {"decision": "review", "why": "an enlarged second look does not show it, and no sum can confirm it"}
    doubt = [k for k, r in out.items() if r["decision"] != "accept"]
    if not rec.get("pred"):
        return {"page": "abstain", "why": "Patram gave no usable answer", "fields": out, "paper": paper}
    if out.get("grand_total", {}).get("decision") != "accept" and len(doubt) >= UNRELIABLE * len(out):
        return {"page": "abstain", "why": f"{len(doubt)} of {len(out)} values cannot be confirmed, the total among them", "fields": out, "paper": paper}
    return {"page": "review" if doubt else "accept", "why": "; ".join(paper) or (f"{len(doubt)} of {len(out)} values need a look" if doubt else ""),
            "fields": out, "paper": paper}
