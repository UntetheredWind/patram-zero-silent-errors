"""Mandi sale slips: the prompt for Patram. The rules for slips live beside it once they are written."""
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
_LABELS = {"gross_weight_kg": ["कुल वजन", "gross weight"], "bag_weight_kg": ["बोरी वजन", "bag weight"],
           "net_weight_kg": ["शुद्ध वजन", "net weight"], "rate_per_quintal": ["भाव", "rate"], "amount": ["रकम", "amount"],
           "amount_paid": ["भुगतान", "paid"],
           "deduction": ["तुलाई", "मजदूरी", "आढ़त", "धर्मादा", "हम्माली", "मंडी शुल्क", "weighing", "labour", "commission"]}
_LABELS = {k: [hindi.plain(x) for x in v] for k, v in _LABELS.items()}
SUMS = {   # name: (fields, does it hold, what the first field should be)
    "total weight - bags = net weight": (("net_weight_kg", "gross_weight_kg", "bag_weight_kg"), lambda n, g, b: abs(g - b - n) < 0.01),
    "net weight x rate = amount": (("amount", "net_weight_kg", "rate_per_quintal"), lambda a, n, r: abs(n * r / 100 - a) <= 1.0),
    "amount - deductions = paid": (("amount_paid", "amount", "deductions_total"), lambda p, a, d: abs(a - d - p) <= 1.0),
}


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
    """The numbers of the plain page reading, found by the word written before them (misspelled words are matched loosely)."""
    raw = hindi.plain(re.sub(r"<[^>]*>|[*`#]", " ", page or "")).lower()
    text = raw.translate(hindi.DIGITS)      # same length, so a match in one is at the same place in the other
    out: dict = {k: None for k in NUMBERS} | {"deductions": [], "hindi_digits": False}
    for m in re.finditer(r"([^\d\n]{2,40}?)[\s:|=\-.]*((?<![\d/.])\d[\d,]*(?:\.\d+)?)(?![\d/])", text):
        label, value = re.sub(r"[^a-z\u0900-\u097f ]", " ", m.group(1)).strip(), number(m.group(2))
        label = re.sub(r"^\S*(?:किल|kg|रु|rs)\S*\s+", "", label)
        best, key = max((SequenceMatcher(None, label, x).ratio(), k) for k, xs in _LABELS.items() for x in xs)
        if best < 0.6 or value is None:
            continue
        out["hindi_digits"] |= hindi.hindi_digits(raw[m.start(2):m.end(2)]) > 0
        if key == "deduction":
            out["deductions"].append((label, value))
        elif out[key] is None:
            out[key] = value
    if out["deductions"]:
        out["deductions_total"] = sum(v for _, v in out["deductions"])
    return out


def _check(v: dict) -> dict[str, bool]:
    return {name: holds(*(v[k] for k in ks)) for name, (ks, holds) in SUMS.items() if all(v.get(k) is not None for k in ks)}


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
    first = reads[0]
    if not any(first[k] is not None for k in NUMBERS):
        return {"page": "abstain", "why": "no usable reading", "fields": {}, "deductions": []}
    options = {k: list(dict.fromkeys(r[k] for r in reads if r.get(k) is not None)) or [None] for k in NUMBERS}
    now, sums = {k: first[k] if first[k] is not None else options[k][0] for k in NUMBERS}, None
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
    fields = {}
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
            row = ("review", ("the paper does not add up: " if paper else "does not add up: ") + "; ".join(bad))
        elif k == "amount_paid" and words is False:
            row = ("review", "differs from the amount in words")
        elif in_hindi and not solid:
            row = ("review", "Hindi digits, and not every sum on the slip confirms them")
        elif not mine or not vouched:
            row = ("review", "no sum confirms it" if not mine else "the sum works, but with another number that is in doubt")
        else:
            row = ("accept", "corrected: the only reading that makes every sum work" if k in changed else "")
        fields[k] = {"decision": row[0], "value": v, "read": first[k], "why": row[1], "agree": agree}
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
