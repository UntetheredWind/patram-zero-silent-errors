"""GST domain helpers: state codes, PAN/GSTIN generation and validation, Indian number formatting.

These are used twice: by the synthetic generator (to make valid invoices) and by the
rule checks (to catch values Patram mis-read). Keep them dependency-free.
"""
from __future__ import annotations

import random
import re
from decimal import ROUND_HALF_UP, Decimal

# GST state / UT codes (first two digits of a GSTIN).
STATE_CODES: dict[str, str] = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
    "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
}
STATE_NAME_TO_CODE = {v.lower(): k for k, v in STATE_CODES.items()}

# Rates a checker should accept as plausible. Includes pre- and post-Sept-2025 slabs, since an
# invoice may predate the rate rationalisation. Kept as a config value, not a legal reference.
VALID_GST_RATES = {0.0, 0.25, 3.0, 5.0, 12.0, 18.0, 28.0, 40.0}

_B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
PAN_ENTITY_TYPES = "PCHFATBLJG"  # 4th char of PAN: P individual, C company, F firm, ...


def gstin_check_char(first14: str) -> str:
    """Mod-36 Luhn-style check character for the first 14 characters of a GSTIN."""
    total = 0
    for i, ch in enumerate(first14):
        prod = _B36.index(ch) * (1 if i % 2 == 0 else 2)
        total += prod // 36 + prod % 36
    return _B36[(36 - total % 36) % 36]


def is_valid_gstin(gstin: str) -> bool:
    g = re.sub(r"\s+", "", gstin or "").upper()  # Patram sometimes inserts a space; the scorer ignores it too
    if not GSTIN_RE.match(g) or g[:2] not in STATE_CODES:
        return False
    return gstin_check_char(g[:14]) == g[14]


def make_pan(rng: random.Random, entity: str, name_initial: str) -> str:
    """PAN: AAA + entity type + initial of name + 4 digits + check letter (letter is not verifiable)."""
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return (
        "".join(rng.choice(letters) for _ in range(3))
        + entity
        + name_initial.upper()
        + f"{rng.randint(0, 9999):04d}"
        + rng.choice(letters)
    )


def make_gstin(rng: random.Random, state_code: str, pan: str) -> str:
    entity_no = rng.choice("1111112223")  # most businesses hold registration no. 1
    first14 = f"{state_code}{pan}{entity_no}Z"
    return first14 + gstin_check_char(first14)


def name_initial(name: str) -> str:
    """Letter a PAN's 5th character should carry for a company/firm name."""
    words = [w for w in re.split(r"[^A-Za-z]+", name) if w]
    for w in words:
        if w.lower() not in {"m", "s", "ms", "the"}:
            return w[0].upper()
    return "X"


# ---------------------------------------------------------------- money

def r2(x: Decimal | float | int | str) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_inr(x: Decimal | float, indian: bool = True) -> str:
    """1234567.5 -> '12,34,567.50' (Indian grouping) or '1,234,567.50'."""
    d = r2(x)
    neg = d < 0
    s = f"{abs(d):.2f}"
    whole, frac = s.split(".")
    if indian and len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    elif not indian:
        whole = f"{int(whole):,}"
    return ("-" if neg else "") + whole + "." + frac


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
         "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen",
         "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _below_100(n: int) -> str:
    return _ONES[n] if n < 20 else (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else ""))


def _below_1000(n: int) -> str:
    h, rest = divmod(n, 100)
    parts = []
    if h:
        parts.append(_ONES[h] + " Hundred")
    if rest:
        parts.append(_below_100(rest))
    return " ".join(parts)


def int_to_words_indian(n: int) -> str:
    if n == 0:
        return "Zero"
    parts = []
    for div, label in ((10**7, "Crore"), (10**5, "Lakh"), (10**3, "Thousand")):
        q, n = divmod(n, div)
        if q:
            parts.append((int_to_words_indian(q) if q >= 1000 else _below_1000(q)) + " " + label)
    if n:
        parts.append(_below_1000(n))
    return " ".join(parts)


def amount_in_words(x: Decimal | float) -> str:
    """Decimal('123456.70') -> 'Rupees One Lakh Twenty Three Thousand Four Hundred Fifty Six and Seventy Paise Only'."""
    d = r2(x)
    rupees = int(d)
    paise = int((d - rupees) * 100)
    s = "Rupees " + int_to_words_indian(rupees)
    if paise:
        s += " and " + _below_100(paise) + " Paise"
    return s + " Only"
