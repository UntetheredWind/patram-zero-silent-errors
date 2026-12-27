"""Bills of a kind we have no rules for: one prompt and one set of checks, with no country, tax system or layout in them.

Numbers are confirmed by sums that are looked for on the bill itself. Names, addresses and dates take part in no sum: for them
both readings of the page must show the same, and Patram must not have hesitated, because it can misread a word the same way twice.
"""
from __future__ import annotations

import json

NUMBER = "text, exactly as printed"
BILL_SCHEMA = {
    "seller_name": "text, without its registration number", "seller_address": "text, on one line, without phone numbers",
    "date": "text, exactly as printed, without the time",
    "line_items": [{"name": "string", "quantity": NUMBER, "unit_price": NUMBER, "amount": NUMBER}],
    "subtotal": NUMBER, "discount": NUMBER, "service_charge": NUMBER, "tax": NUMBER, "rounding": NUMBER, "total": NUMBER,
    "cash_paid": NUMBER, "card_paid": NUMBER, "change": NUMBER,
}
BILL_PROMPT = (
    "Extract the following fields from this bill or receipt. Return only a JSON object with exactly these keys:\n"
    + json.dumps(BILL_SCHEMA, indent=1) + "\n"
    "Rules: list every item once, in the order printed. Copy every number as text exactly as printed, with its dots and "
    "commas, even if the sums look wrong; do not calculate anything. "
    "total is the final amount to pay, after tax and rounding; subtotal is the sum before them. Use null for a field that is not printed; if you cannot "
    "read a value reliably, use null."
)


# ------------------------------------------------------------------ the shared core: numbers and sums, no rules for a kind of bill

import re  # noqa: E402
from itertools import combinations  # noqa: E402

from .repair import edits  # noqa: E402

HEAD = ["seller_name", "seller_address", "date"]
TOTALS = ["subtotal", "discount", "service_charge", "tax", "rounding", "total", "cash_paid", "card_paid", "change"]
ITEM = ["name", "quantity", "unit_price", "amount"]
EXTRAS = {"tax": 1, "service_charge": 1, "rounding": 1, "discount": -1}


def number(v) -> float | None:
    """'16,500', 'Rp 23.000', '@6500', '1.00' and '1,234.50' as numbers: a separator before exactly three digits groups thousands."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"\d[\d.,]*", re.sub(r"(?<=\d) (?=\d{3}\b)", "", str(v)))
    if not m:
        return None
    s = m.group().rstrip(".,")
    last = re.search(r"[.,](\d+)$", s)
    if last and len(last.group(1)) != 3:
        s = re.sub(r"[.,]", "", s[:last.start()]) + "." + last.group(1)
    else:
        s = re.sub(r"[.,]", "", s)
    return -float(s) if re.match(r"\s*[-(−]", str(v)) else float(s)


def flat(answer: dict | None) -> dict[str, object]:
    """{"total": ..., "items.0.amount": ...}: every field of an answer, blank ones as None."""
    a = answer if isinstance(answer, dict) else {}
    out = {k: a.get(k) for k in HEAD + TOTALS}
    for i, it in enumerate(x for x in a.get("line_items") or [] if isinstance(x, dict)):
        out |= {f"items.{i}.{k}": it.get(k) for k in ITEM}
    return {k: None if v in ("", "null", "-") else v for k, v in out.items()}


_SIGNS = "\u0900-\u0963\u0970-\u0dff"          # to Python, vowel signs are no letters: without this, two different Hindi words can look the same
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_DATE = re.compile(r"(?<![\d.])(\d{1,4})\s?[-/.' ]\s?(\d{1,2}|[A-Za-z]{3,9})\.?,?\s?[-/.' ]\s?(\d{4}|\d{2})(?!\d)|([A-Za-z]{3,9})\.? (\d{1,2}),? (\d{4})")


def dates(v) -> list[tuple]:
    """Every date in a text, as (year, the other two in the order printed). 03/04/18 is not guessed to be March or April."""
    out = []
    for m in _DATE.finditer(str(v or "")):
        a, b, c = m.groups()[:3] if m.group(1) else (m.group(5), m.group(4), m.group(6))
        if not b.isdigit():
            if b[:3].lower() not in MONTHS:
                continue
            b = str(MONTHS.index(b[:3].lower()) + 1)
        a, b, c = int(a), int(b), int(c)
        year, x, y = (a, b, c) if a > 31 else (c, a, b)
        if 1 <= x <= 31 and 1 <= y <= 31:
            out.append((year + 2000 if year < 100 else year, x, y))
    return out


def plain(s) -> str:
    """Letters and digits only: line breaks, commas and 'SDN.BHD.' for 'SDN BHD' make no difference. Vowel signs of Indian scripts count as letters."""
    return re.sub(rf"[^\w{_SIGNS}]+|_", "", re.sub(r"<[^>]+>", " ", str(s or "")).lower())


def page_numbers(page: str | None) -> list[float]:
    bare = re.sub(r"<[^>]+>|[*`|\\]", " ", page or "")
    return [abs(n) for n in map(number, re.findall(r"\d[\d.,]*", bare)) if n is not None]


def sums(f: dict[str, object]) -> list[dict]:
    """Every sum this bill should satisfy, whatever its layout: {"name", "fields", "holds"}.

    Bills differ: tax may be inside the prices or added, the subtotal before or after a discount. Each sum is tried in every
    such form; "fields" are those of the simplest form that works, or all that could take part when none does.
    """
    v = {k: number(x) if k.endswith("amount") or k == "rounding" else abs(number(x)) for k, x in f.items()  # both may be below zero
         if not k.endswith("name") and k not in HEAD and number(x) is not None}
    if v.get("rounding") and v.get("total") and abs(v["rounding"]) > 0.02 * v["total"]:
        del v["rounding"]              # that is no rounding: with cash paid taken for the total and the change for the rounding, the sum would work
    n = len({k.split(".")[1] for k in f if k.startswith("items.")})
    unit = 1.0 if all(x == int(x) for x in v.values()) else 0.01       # smallest step on this bill: tax is rounded to it
    near = lambda a, b, slack=0.0: abs(a - b) <= 0.001 + slack  # noqa: E731
    out = []
    for i in range(n):
        q, u, a = (f"items.{i}.{k}" for k in ("quantity", "unit_price", "amount"))
        if all(k in v for k in (q, u, a)):
            out.append({"name": f"line {i + 1}: quantity x price", "fields": [q, u, a], "holds": near(v[q] * v[u], v[a], unit / 2)})
    amounts = [f"items.{i}.amount" for i in range(n)]
    lines = [k for k in amounts if k in v]
    whole = bool(lines) and len(lines) == len(amounts)
    extras = [k for k in EXTRAS if v.get(k)]

    def with_extras(base: float, goal: float, inside: bool) -> tuple[list[str] | None, bool]:
        """(the extras that make the sum work, does it work to the last digit?)"""
        close = None
        for size in range(len(extras) + 1):
            for ks in combinations(extras, size):
                add_on = sum(EXTRAS[k] * v[k] for k in ks)
                slack = unit if set(ks) & {"tax", "service_charge"} else 0.0
                for x in [base + add_on] + [base - add_on] * (inside and ks == ("tax",)):
                    if near(x, goal):
                        return list(ks), True
                    if close is None and near(x, goal, slack):
                        close = list(ks)
        return close, False

    def add(name, base_fields, goal):
        if goal in v and all(k in v for k in base_fields) and base_fields:
            ks, exact = with_extras(sum(v[k] for k in base_fields), v[goal], goal == "subtotal")     # prices with tax, subtotal without
            out.append({"name": name, "fields": [*base_fields, *(extras if ks is None else ks), goal], 
                        "holds": ks is not None and (exact or not v.get("rounding"))})     # a bill that prints its rounding is exact

    if whole:
        add("lines add up to the subtotal", lines, "subtotal")
        add("lines add up to the total", lines, "total")
    add("subtotal and extras make the total", ["subtotal"] if "subtotal" in v else [], "total")
    paid = [k for k in ("cash_paid", "card_paid") if v.get(k)]
    if paid and "total" in v:
        change = ["change"] if "change" in v else []
        fits = near(sum(v[k] for k in paid) - v.get("change", 0.0), v["total"])
        if fits or change:       # without a printed change nothing says the payment was exact
            out.append({"name": "paid minus change is the total", "fields": [*paid, *change, "total"], "holds": fits})
    return out


# ------------------------------------------------------------------ accept, review or abstain

HESITANT = {"name": 0.7, "seller_name": 0.7, "date": 0.7, "seller_address": 0.8, "quantity": 0.9}
# Lowest token probability that is still trusted where no sum can confirm the value. 0.7 is the limit already used for invoices;
# an address is long, and a quantity short, so theirs were set on the 120 design receipts.
TEXT, TEXT_SURE = ("name", *HEAD), 0.72
# No sum contains a name, an address or a date. Asking the second reading to agree held back mostly right ones, because Patram repeats its own misreadings;
# so there its token probability decides alone. The one cut-off was chosen on the 120 design receipts: the lowest that lets through no larger share of
# wrong text there than the old rule did. Changed on 25 December, after the first scores of CORD and SROIE; numbers are decided as before.
UNRELIABLE = 0.6           # as for invoices: share of doubtful values at which the page is handed back


def _text(s) -> str:
    return re.sub(rf"[^\w{_SIGNS}]+", " ", re.sub(r"<[^>]+>", " ", str(s)).lower()).strip()


def _own(f: dict) -> str:
    """The answer itself written as lines. It stands in for the second reading where none was taken, and so confirms nothing by itself."""
    lines: dict[str, list[str]] = {}
    for k, v in f.items():
        if v is not None:
            lines.setdefault(k.rsplit(".", 1)[0], []).append(str(v))
    return "\n".join(" ".join(x) for x in lines.values())


def _vouched(f: dict, page: str | None) -> set[str]:
    """Fields a working sum speaks for. "One item, so item = total" is no sum but the same number printed twice: the page
    text must then show it twice, or the answer may just have copied it."""
    counts, out = page_numbers(page), set()
    for s in sums(f):
        if not s["holds"]:
            continue
        big = [abs(number(f[k])) for k in s["fields"] if number(f[k])]
        twice = len(big) - (1.0 in big and s["name"].startswith("line ")) == 2 and max(big) == sorted(big)[-2]
        if not big or s["name"].startswith("line ") and not number(f[s["fields"][2]]):
            continue                          # nothing times a price of zero is no evidence for the quantity
        if not twice or counts.count(max(big)) >= 2:
            # Tax is rounded, so a last digit off by one still "works": then the page text has to show the number too.
            loose = {"tax", "service_charge"} & set(s["fields"])
            out |= {k for k in s["fields"] if not loose or abs(number(f[k])) in counts}
    return out


def _misread(a: float, b: float) -> bool:
    """Could one be the other with a digit or two misread, dropped or doubled?"""
    x, y = f"{a:.2f}", f"{b:.2f}"
    return abs(len(x) - len(y)) <= 1 and edits(x, y) <= 2


def _repair(f: dict, page: str | None) -> dict[str, float]:
    """One number replaced by one the page text shows, if it looks like a misreading of it, makes every sum it takes part in
    work, and is the only such change."""
    seen = page_numbers(page)
    now = sums(f)
    failing = [s for s in now if not s["holds"]]
    found = {}
    for k in dict.fromkeys(k for s in failing for k in s["fields"]):
        if abs(number(f[k])) in seen:
            continue
        for n in dict.fromkeys(seen):
            after = sums(f | {k: n})
            if n and _misread(abs(number(f[k])), n) and len(after) >= len(now) and all(s["holds"] for s in after if k in s["fields"]) and any(k in s["fields"] for s in after):
                found[k, n] = True
    return {k: n for k, n in found} if len(found) == 1 else {}


def decide_bill(answer: dict | None, page: str | None, probs: dict[str, dict] | None = None, items_only: bool = False) -> dict:
    """{"page": accept | review | abstain, "why": str, "fields": {name: {"decision", "value", "read", "why"}}}
    `items_only`: this page text is an enlarged look, which shows articles and sums but no names, addresses or dates.
    `page` None: no second reading was taken. Sums and token probability then decide alone; on 120 design receipts that let through no more misreads."""
    f, once = flat(answer), page is None
    page = _own(f) if once else page
    fixed = _repair(f, page)
    now = f | fixed
    good = _vouched(now, page)
    failing = [s for s in sums(now) if not s["holds"]]
    seen, rows = page_numbers(page), [_text(line) for line in (page or "").splitlines()]
    raw = [set(page_numbers(line)) for line in (page or "").splitlines()]
    text = " " + _text(page or "") + " "
    out = {}
    for k, v in now.items():
        kind = k.split(".")[-1]
        if v is None:
            if k == "total":
                out[k] = {"decision": "abstain", "value": None, "read": None, "why": "not read"}
            continue
        row = {"decision": "accept", "value": v, "read": f[k], "why": "corrected: the only number on the page that makes the sums work" if k in fixed else ""}
        out[k] = row
        sure = (probs or {}).get(k, {}).get("min")
        if kind in TEXT and once and sure is None:
            row |= {"decision": "review", "why": "read only once, and no sum can confirm it"}
            continue
        if kind in TEXT and sure is not None:
            if sure < TEXT_SURE:
                row |= {"decision": "review", "why": f"Patram hesitated here (probability {sure:.2f}), and no sum can confirm it"}
            elif page and not (items_only and k in HEAD) and any(f" {x} " not in text for x in re.findall(r"\w*\d\w*", _text(v))):
                row |= {"decision": "review", "why": "it has a number in it that the second reading does not show"}     # numbers are what it misreads
            continue
        if k in HEAD:                          # without token probabilities, the second reading has to do
            same = set(dates(v)) & set(dates(page)) if k == "date" else plain(v) and plain(v) in plain(page)
            if not same:
                row |= {"decision": "review", "why": "the second reading does not show it"}
            elif k == "date" and len({frozenset((d[0], *d[1:])) for d in dates(page)}) > 1:
                row |= {"decision": "review", "why": "the page shows more than one date"}
        elif kind == "name":
            if not _text(v) or f" {_text(v)} " not in text:
                row |= {"decision": "review", "why": "the second reading does not show it"}
        elif number(v) is None:
            row |= {"decision": "review", "why": "not a number"}
        elif k in good and not (k == "total" and any(k in s["fields"] for s in failing)
                                and sum(k in s["fields"] and s["holds"] for s in sums(now)) < 2):
            pass                               # a total one sum confirms and another denies needs a second to speak for it
        elif kind == "quantity":
            name = _text(now.get(k.replace("quantity", "name")) or "")
            if once and (sure is None or any(k in s["fields"] for s in failing)):
                row |= {"decision": "review", "why": "read only once, and no sum confirms it"}
            elif not number(v) or not name or not any(name in r and number(v) in n for r, n in zip(rows, raw)):
                row |= {"decision": "review", "why": "the second reading does not show it on this line"}
        elif bad := [s for s in failing if k in s["fields"]]:
            both = not once and all(abs(number(now[x])) in seen for x in bad[0]["fields"])
            row |= {"decision": "review", "why": ("both readings agree, but the bill does not add up: " if both else "does not add up: ") + bad[0]["name"]}
        else:
            row |= {"decision": "review", "why": "no sum confirms it"}
        low = (probs or {}).get(k, {}).get("min", 1.0)
        if row["decision"] == "accept" and k not in good and low < HESITANT.get(kind, 0.0):
            row |= {"decision": "review", "why": f"Patram hesitated here (probability {low:.2f}), and no sum can confirm it"}
    doubt = [k for k, r in out.items() if r["decision"] != "accept"]
    if not isinstance(answer, dict):
        return {"page": "abstain", "why": "Patram gave no usable answer", "fields": out}
    if out["total"]["decision"] != "accept" and len(doubt) >= UNRELIABLE * len(out):
        return {"page": "abstain", "why": f"{len(doubt)} of {len(out)} values cannot be confirmed, the total among them", "fields": out}
    return {"page": "review" if doubt else "accept", "why": f"{len(doubt)} of {len(out)} values need a look" if doubt else "", "fields": out}
