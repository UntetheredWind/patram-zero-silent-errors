"""Mandi sale slips: the prompt for Patram, and the rules.

Units: everything is worked out in kg and rupees per quintal. A slip may give weights in quintals or tonnes, or a rate per kg or per 20 kg. Patram often misreads
the word after a number (it wrote "per kg" for "per quintal" on 6 of our 17 slips), so a unit is never trusted by itself: a converted value is accepted only
if the page text shows the unit and net weight x rate = amount works with it.
"""
from __future__ import annotations

import json

SLIP_SCHEMA = {
    "trader_name": "string", "slip_number": "string", "date": "string, as written", "farmer_name": "string",
    "crop": "string", "gross_weight_kg": "number", "bag_weight_kg": "number or null", "net_weight_kg": "number",
    "rate_per_quintal": "number", "amount": "number before deductions",
    "deductions": [{"name": "string", "amount": "number"}],
    "amount_paid": "number", "amount_in_words": "string or null",
}
SLIP_PROMPT = (
    "This is a sale slip from an Indian grain market, often handwritten in Hindi. Return only a JSON object with exactly "
    "these keys:\n" + json.dumps(SLIP_SCHEMA, indent=1) + "\n"
    "Rules: copy names in the script they are written in. Copy every number exactly as written on the slip, even if the "
    "sums look wrong; do not calculate anything. Ignore anything crossed out. Use null for a field that is not on the "
    "slip; if you cannot read a value reliably, use null."
)
# The same, but the numbers stay in the digits of the paper, so that converting them is not the model's job.
SLIP_COPY_PROMPT = SLIP_PROMPT.replace("number before", "before").replace(
    '"before deductions"', '"text, digits as written, before deductions"').replace('"number', '"text, digits as written').replace(
    "Copy every number exactly as written on the slip,",
    "Copy every number as text in the same digits as on the slip (Hindi digits ०१२३४५६७८९ stay Hindi digits),")
assert SLIP_COPY_PROMPT.count("digits as written") == 7


# ------------------------------------------------------------------ rules

import re  # noqa: E402
from difflib import SequenceMatcher  # noqa: E402
from itertools import product  # noqa: E402

from . import hindi  # noqa: E402
from .extract import parse_json_answer  # noqa: E402

NUMBERS = ["gross_weight_kg", "bag_weight_kg", "net_weight_kg", "rate_per_quintal", "amount", "deductions_total", "amount_paid"]
CODES = ["slip_number", "date"]
NAMES = ["trader_name", "farmer_name", "crop"]
BAGS = ["bag_count", "kg_per_bag"]          # only on some slips, and read from the page text only
WEIGHTS = ["gross_weight_kg", "bag_weight_kg", "net_weight_kg"]
_LABELS = {"gross_weight_kg": ["कुल वजन", "gross weight"], "bag_weight_kg": ["बोरी वजन", "bag weight"],
           "net_weight_kg": ["शुद्ध वजन", "net weight"], "rate_per_quintal": ["भाव", "rate"], "amount": ["रकम", "amount"],
           "amount_paid": ["भुगतान", "paid"],
           "bag_count": ["बोरी", "बोरी संख्या", "कुल बोरी", "कट्टे", "नग", "bags", "no of bags", "number of bags"],
           "deduction": ["तुलाई", "मजदूरी", "आढ़त", "धर्मादा", "हम्माली", "मंडी शुल्क", "weighing", "labour", "commission"]}
_LABELS = {k: [hindi.plain(x) for x in v] for k, v in _LABELS.items()}
SUMS = {   # name: (fields, does it hold, what the first field should be)
    "total weight - bags = net weight": (("net_weight_kg", "gross_weight_kg", "bag_weight_kg"), lambda n, g, b: abs(g - b - n) < 0.01),
    "net weight x rate = amount": (("amount", "net_weight_kg", "rate_per_quintal"), lambda a, n, r: abs(n * r / 100 - a) <= 1.0),
    "amount - deductions = paid": (("amount_paid", "amount", "deductions_total"), lambda p, a, d: abs(a - d - p) <= 1.0),
}


_KG, _QUINTAL, _TONNE = ("किलो", "किलोग्राम", "किग्रा", "kg", "kgs", "kilo"), ("क्विंटल", "कुंतल", "कुन्तल", "quintal", "quintals", "qtl"), ("टन", "tonne", "tonnes", "ton", "mt")
_UNITS = {hindi.plain(w): f for ws, f in ((_KG, 1), (_QUINTAL, 100), (_TONNE, 1000)) for w in ws}
_PER = re.compile(hindi.plain(r"^[^\n\d]{0,12}?(?:प्रति|per|/)\s*(20\s*)?([^\s\d,.;|]+)"))
_TIMES = re.compile(hindi.plain(r"(?<![\d/.])(\d{1,4})\s*(?:बोरी|बोरे|कट्टे|नग|bags?)?\s*[x×*]\s*(\d{1,3}(?:\.\d+)?)\s*(?:किलो|किग्रा|kgs?)(?![^\W\d_])"))


def unit(word: str) -> int | None:
    """How many kg the unit has: "क्विंटल" 100. Misspelled words are matched loosely; None if it is no unit."""
    word = re.sub(r"[^a-z\u0900-\u097f]", "", hindi.plain(word).lower())
    if word in _UNITS:
        return _UNITS[word]
    best, factor = max((SequenceMatcher(None, word, w).ratio(), f) for w, f in _UNITS.items() if len(w) > 3)
    return factor if len(word) > 3 and best >= 0.7 else None


def number(v) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    s = re.sub(r"[^\d.]", "", str(v).translate(hindi.DIGITS)).strip(".")
    try:
        return float(s)
    except ValueError:
        return None


def from_json(answer: dict | None) -> dict:
    a = answer if isinstance(answer, dict) else {}
    out = {k: number(a.get(k)) for k in NUMBERS}
    ded = [d for d in a.get("deductions") or [] if isinstance(d, dict) and number(d.get("amount")) is not None]
    out["deductions"] = [(str(d.get("name") or ""), number(d["amount"])) for d in ded]
    out["deductions_total"] = sum(v for _, v in out["deductions"]) if ded else None
    return out | {k: a.get(k) for k in CODES + NAMES}


def from_text(page: str | None) -> dict:
    """The numbers of the plain page reading, found by the word written before them (misspelled words are matched loosely).
    "units": {field: factor to kg, or to rupees per quintal} where the page names another unit than the usual one; the numbers stay as printed,
    except 18 quintal 60 kg, which becomes 18.6."""
    raw = hindi.plain(re.sub(r"<[^>]*>|[*`#]", " ", page or "")).lower()
    text = raw.translate(hindi.DIGITS)      # same length, so a match in one is at the same place in the other
    out: dict = {k: None for k in NUMBERS} | {"deductions": [], "hindi_digits": False, "units": {}} | dict.fromkeys(BAGS)
    if m := _TIMES.search(text):               # 37 bags x 50 kg
        out["bag_count"], out["kg_per_bag"] = float(m.group(1)), float(m.group(2))
        text = text[:m.start()] + re.sub(r"\d", " ", m.group()) + text[m.end():]
    for m in re.finditer(r"([^\d\n]{2,40}?)[\s:|=\-.]*((?<![\d/.])\d[\d,]*(?:\.\d+)?)(?!\d|/\d)", text):
        label, value = re.sub(r"[^a-z\u0900-\u097f ]", " ", m.group(1)).strip(), number(m.group(2))
        label = re.sub(r"^\S*(?:किल|kg|रु|rs|विंटल|quintal|qtl)\S*\s+", "", label)
        after = text[m.end():m.end() + 40]
        follows = re.match(r"[\s|]*([^\W\d_][^\s\d,.;|]*)", after)
        factor = unit(follows.group(1)) if follows else None
        best, key = max((SequenceMatcher(None, label, x).ratio(), k) for k, xs in _LABELS.items() for x in xs)
        if best < 0.6 or value is None:
            continue
        out["hindi_digits"] |= hindi.hindi_digits(raw[m.start(2):m.end(2)]) > 0
        if key == "bag_count" and (factor or value != int(value)):
            key = "bag_weight_kg"              # "bags 40 kg" is their weight, not their number
        if key == "deduction":
            out["deductions"].append((label, value))
        elif out[key] is None:
            out[key] = value
            if key in WEIGHTS and factor and factor > 1:
                out["units"][key] = factor
                rest = re.match(r"\s*\S+\s*(\d{1,2}(?:\.\d+)?)\s*(\S+)", after)
                if rest and unit(rest.group(2)) == 1:
                    out[key] = round(value + float(rest.group(1)) / factor, 6)
            elif key == "rate_per_quintal" and (per := _PER.match(after)) and unit(per.group(2)) == 1:
                out["units"][key] = 5 if per.group(1) else 100
    if out["deductions"]:
        out["deductions_total"] = sum(v for _, v in out["deductions"])
    return out


def _check(v: dict) -> dict[str, bool]:
    return {name: holds(*(v[k] for k in ks)) for name, (ks, holds) in SUMS.items() if all(v.get(k) is not None for k in ks)}


def limits(v: dict) -> dict[str, str]:
    """{field: what is odd about it}. Wide on purpose: they stop a number of the wrong size that happens to fit its sums, and say nothing on an ordinary slip."""
    g, b, n, rate, amount, cut, paid = (v.get(k) for k in NUMBERS)
    count, each, out = v.get("bag_count"), v.get("kg_per_bag"), {}
    if None not in (g, n) and n > g:
        out["net_weight_kg"] = "the net weight is more than the total weight"
    if b and g and b > 0.1 * g:
        out["bag_weight_kg"] = "the bags weigh more than a tenth of the total"
    if b and count and not 0.05 <= b / count <= 3:
        out["bag_count"] = f"that makes {b / count:.3g} kg for one empty bag"
    if g and count and not 5 <= g / count <= 150:
        out["bag_count"] = f"that makes {g / count:.4g} kg in one bag"
    if each is not None and not 5 <= each <= 150:
        out["kg_per_bag"] = "one bag holds 5 to 150 kg"
    if rate is not None and not 100 <= rate <= 500_000:
        out["rate_per_quintal"] = f"{rate:g} rupees per quintal is not a usual rate"
    if None not in (amount, cut) and cut > 0.3 * amount:
        out["deductions_total"] = "more than 30% of the amount is taken off"
    if None not in (amount, paid) and paid > amount + 1:
        out["amount_paid"] = "more is paid than the amount"
    return out


def in_kg(read: dict, seen: dict) -> dict:
    """A JSON answer with the weights in kg. Told to copy, Patram gives 18.6 where the slip says 18.6 quintals; if it gives 1860, it has converted already."""
    out = dict(read)
    for k, factor in seen["units"].items():
        if k in WEIGHTS and read.get(k) is not None and read[k] == seen[k]:
            out[k] = round(read[k] * factor, 3)
    return out


def decide_slip(answers: dict[str, str], page: str | None) -> dict:
    """`answers`: {"slip": text, "slip_copy": text}. The digit-keeping answer comes first when the page has Hindi digits.

    Every number is taken from a reading Patram made. If the first reading breaks a sum, the other readings are tried; a
    change is made only when exactly one smallest change makes every sum work. If a sum fails and all readings agree on
    its numbers, the paper itself is wrong, and that is what the user is told.
    """
    seen = from_text(page)
    in_hindi = seen["hindi_digits"]      # in the amounts; Patram often turns the date alone into Hindi digits
    order = ("slip_copy", "slip") if in_hindi else ("slip", "slip_copy")
    reads = [from_json(parse_json_answer(answers.get(p) or "")) for p in order] + [seen]
    first, units = reads[0], seen["units"]
    reads = [in_kg(r, seen) for r in reads]
    seen, start = reads[2], reads[0]
    if not any(first[k] is not None for k in NUMBERS):
        return {"page": "abstain", "why": "no usable reading", "fields": {}, "deductions": []}
    options = {k: list(dict.fromkeys(r[k] for r in reads if r.get(k) is not None)) or [None] for k in NUMBERS}
    if "rate_per_quintal" in units:            # tried only if the rate as it stands breaks a sum: the word "per kg" is often a misread "per quintal"
        options["rate_per_quintal"] += [x * units["rate_per_quintal"] for x in options["rate_per_quintal"] if x is not None]
    now, sums = {k: start[k] if start[k] is not None else options[k][0] for k in NUMBERS}, None
    sums = _check(now)
    changed: dict[str, float] = {}
    if not all(sums.values()):
        found = []
        for pick in product(*(options[k] for k in NUMBERS)):
            v = dict(zip(NUMBERS, pick))
            s = _check(v)
            if len(s) >= len(sums) and all(s.values()):
                found.append({k: v[k] for k in NUMBERS if v[k] != now[k]})
        found.sort(key=len)
        if found and (len(found) == 1 or len(found[0]) < len(found[1])):
            changed = found[0]
            now |= changed
            sums = _check(now)
    words = hindi.words_match(now["amount_paid"], page)
    solid = len(sums) == 3 and all(sums.values()) and words is not False
    votes = {k: [r[k] for r in reads if r.get(k) is not None] for k in NUMBERS}
    fields, odd = {}, limits(now | {k: seen[k] for k in BAGS})
    priced = sums.get("net weight x rate = amount")          # the only sum that a wrong unit breaks
    fits = [f for f in (100, 5) if None not in (now["amount"], now["net_weight_kg"], now["rate_per_quintal"]) and priced is False
            and abs(now["net_weight_kg"] * now["rate_per_quintal"] / 100 * f - now["amount"]) <= 1]
    for k in NUMBERS:
        v, mine = now[k], [n for n, (ks, _) in SUMS.items() if k in ks and n in sums]
        agree = len(votes[k]) >= 2 and all(x == v for x in votes[k])
        bad = [n for n in mine if not sums[n]]
        # A sum vouches for a value only if none of its other numbers is in trouble elsewhere: with bags and net weight
        # swapped, 1325 - 1300 = 25 still works out.
        doubtful = {x for n, (ks, _) in SUMS.items() if n in sums and not sums[n] for x in ks}
        vouched = any(not doubtful & set(SUMS[n][0]) for n in mine) or (agree and seen.get(k) == v)
        if v is None:
            row = ("abstain", "not on the slip, or not read")
            if k == "bag_weight_kg" and now["gross_weight_kg"] and now["net_weight_kg"]:
                row = ("abstain", f"not on the slip; the other weights imply {now['gross_weight_kg'] - now['net_weight_kg']:g} kg")
        elif bad:
            paper = all(len(set(votes[x])) == 1 and len(votes[x]) >= 2 for x in SUMS[bad[0]][0])
            row = ("review", ("the paper does not add up: " if paper and not fits else "does not add up: ") + "; ".join(bad))
            if fits and "net weight x rate = amount" in bad:
                row = ("review", row[1] + (". It works if the weights are in quintals or the rate is per kg" if fits[0] == 100 else ". It works if the rate is per 20 kg"))
        elif fits and k in WEIGHTS:            # 18.6 - 0.6 = 18 holds in any unit
            row = ("review", "the unit is in doubt: the amount fits another one")
        elif k == "amount_paid" and words is False:
            row = ("review", "differs from the amount in words")
        elif in_hindi and not solid:
            row = ("review", "Hindi digits, and not every sum on the slip confirms them")
        elif not mine or not vouched:
            row = ("review", "no sum confirms it" if not mine else "the sum works, but with another number that is in doubt")
        elif k in ("amount", "deductions_total", "amount_paid") and any(0 < abs(x - v) <= 1 for x in votes[k]):
            row = ("review", "the readings differ")            # by a rupee or less: the sums allow for rounding, so they cannot say which is right
        elif k in odd:
            row = ("review", odd[k])
        elif k in WEIGHTS and k in units and not priced:
            row = ("review", "converted to kg, but no sum confirms the unit")
        elif k in WEIGHTS and k in units and v == round((first[k] or 0) * units[k], 3):
            row = ("accept", "converted to kg: the slip gives another unit, and the sums work with it")
        elif k == "rate_per_quintal" and k in units and k in changed and any(r[k] is not None and v == r[k] * units[k] for r in reads):
            row = ("accept", "converted to rupees per quintal: the slip gives another unit, and the sums work with it")
        else:
            row = ("accept", "corrected: the only reading that makes every sum work" if k in changed else "")
        fields[k] = {"decision": row[0], "value": v, "read": first[k], "why": row[1], "agree": agree}
    count, each = (seen[k] for k in BAGS)
    whole = [k for k in ("gross_weight_kg", "net_weight_kg") if None not in (count, each, now[k]) and abs(count * each - now[k]) < 0.5]
    for k in BAGS:
        if seen[k] is not None:
            sure = k not in odd and not in_hindi and any(fields[x]["decision"] == "accept" for x in whole)
            fields[k] = {"decision": "accept" if sure else "review", "value": seen[k], "read": seen[k], "agree": False,
                         "why": "" if sure else odd.get(k) or ("bags x weight of one bag is not the weight on the slip" if each is not None and not whole else "no sum confirms it")}
    folded = lambda s: re.sub(r"[\s.,]", "", str(s).translate(hindi.DIGITS)).lower()  # noqa: E731
    text = folded(hindi.plain(page or ""))
    for k in CODES:
        v = first[k]
        same = v and all(folded(r[k]) == folded(v) for r in reads[:2]) and folded(v) in text
        fields[k] = {"decision": "abstain" if not v else "accept" if same and not in_hindi else "review", "value": v, "read": v,
                     "why": "" if same and not in_hindi else "not read" if not v else "no sum covers it" if same else "the readings differ"}
    for k in NAMES:
        fields[k] = {"decision": "review" if first[k] else "abstain", "value": first[k], "read": first[k],
                     "why": "a name: nothing on the slip can confirm it" if first[k] else "not read"}
    source = next((r for r in reads if r["deductions_total"] == now["deductions_total"]), first)
    doubt = [k for k in fields if k not in NAMES and fields[k]["decision"] != "accept"]
    paper = sorted({f["why"] for f in fields.values() if f["why"].startswith("the paper")})
    return {"page": "abstain" if len([k for k in doubt if k in NUMBERS]) >= 6 else "review" if doubt else "accept",
            "why": "; ".join(paper) or (f"{len(doubt)} values need a look" if doubt else ""), "fields": fields,
            "deductions": source["deductions"], "sums": sums, "words": words}
