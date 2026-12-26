"""Hindi helpers: digits, state names, and amounts written in words.

Reading the words: Patram misspells Hindi number words now and then (चौवन, 54, comes back as चौकन), and many of the words
for 1 to 99 differ by one letter. So an amount in words can agree, differ, or stay undecided, and it never repairs a value.
"""
from __future__ import annotations

import re
import unicodedata

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DEVANAGARI = re.compile(r"[\u0900-\u097f]")

_WORDS = """शून्य|एक|दो|तीन|चार|पांच,पाँच|छह,छः,छ,छै|सात|आठ|नौ
दस|ग्यारह|बारह|तेरह|चौदह|पंद्रह,पन्द्रह|सोलह|सत्रह,सतरह|अठारह,अट्ठारह|उन्नीस
बीस|इक्कीस|बाईस,बाइस|तेईस,तेइस|चौबीस|पच्चीस|छब्बीस|सत्ताईस,सत्ताइस|अट्ठाईस,अठ्ठाईस,अट्ठाइस,अठाईस|उनतीस,उन्तीस
तीस|इकतीस,इकत्तीस|बत्तीस|तैंतीस,तेंतीस|चौंतीस,चौतीस|पैंतीस|छत्तीस|सैंतीस|अड़तीस|उनतालीस,उन्तालीस
चालीस|इकतालीस|बयालीस,बयालिस|तैंतालीस,तेंतालीस|चौवालीस,चवालीस,चौंवालीस|पैंतालीस|छियालीस,छयालीस|सैंतालीस|अड़तालीस|उनचास,उन्चास
पचास|इक्यावन|बावन|तिरपन,तिरेपन|चौवन,चौअन|पचपन|छप्पन|सत्तावन|अट्ठावन,अठावन,अठ्ठावन|उनसठ
साठ|इकसठ|बासठ|तिरसठ,तिरेसठ|चौंसठ,चौसठ|पैंसठ|छियासठ,छयासठ|सड़सठ|अड़सठ|उनहत्तर,उनसत्तर
सत्तर|इकहत्तर,इकत्तर|बहत्तर|तिहत्तर|चौहत्तर|पचहत्तर|छिहत्तर|सतहत्तर|अठहत्तर|उन्यासी,उनासी
अस्सी|इक्यासी|बयासी|तिरासी|चौरासी|पचासी|छियासी|सत्तासी,सतासी|अट्ठासी,अठासी,अठ्ठासी|नवासी
नब्बे|इक्यानवे,इक्यानबे|बानवे,बानबे|तिरानवे,तिरानबे|चौरानवे,चौरानबे|पचानवे,पंचानवे,पचानबे,पंचानबे|छियानवे,छियानबे|सत्तानवे,सत्तानबे|अट्ठानवे,अठानवे,अट्ठानबे|निन्यानवे,निन्यानबे""".replace("\n", "|").split("|")
_SCALE = {"करोड़": 10**7, "लाख": 10**5, "हजार": 10**3, "सौ": 100}
_RUPEE = re.compile(r"^(?:रु|रू|हप|रप)")   # रुपये and its usual misreadings

# GST state codes. Names as commonly written in Hindi.
STATES = {"जम्मू": "01", "हिमाचल": "02", "पंजाब": "03", "चंडीगढ़": "04", "उत्तराखंड": "05", "उत्तराखण्ड": "05", "हरियाणा": "06",
          "दिल्ली": "07", "राजस्थान": "08", "उत्तर प्रदेश": "09", "बिहार": "10", "सिक्किम": "11", "अरुणाचल": "12", "नागालैंड": "13",
          "मणिपुर": "14", "मिजोरम": "15", "त्रिपुरा": "16", "मेघालय": "17", "असम": "18", "पश्चिम बंगाल": "19", "झारखंड": "20",
          "ओडिशा": "21", "छत्तीसगढ़": "22", "मध्य प्रदेश": "23", "गुजरात": "24", "महाराष्ट्र": "27", "कर्नाटक": "29", "गोवा": "30",
          "केरल": "32", "तमिलनाडु": "33", "पुडुचेरी": "34", "तेलंगाना": "36", "आंध्र प्रदेश": "37", "लद्दाख": "38"}


def plain(s: str) -> str:
    """One spelling for the same word: no nukta dot, one nasal sign, no invisible joiners."""
    s = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", str(s)))
    return re.sub("[\u093c\u200c\u200d]", "", s).replace("\u0901", "\u0902")


_NUMBER = {plain(w): n for n, ws in enumerate(_WORDS) for w in ws.split(",")}
_SCALES = {plain(w): v for w, v in _SCALE.items()}
_STATES = {plain(k): v for k, v in STATES.items()}
assert len(_WORDS) == 100 and len(_NUMBER) == sum(len({plain(w) for w in ws.split(",")}) for ws in _WORDS)  # no clashes


def is_hindi(s) -> bool:
    return bool(DEVANAGARI.search(str(s or "")))


def hindi_digits(text: str | None) -> int:
    return len(re.findall("[०-९]", text or ""))


def state_code(s) -> str | None:
    """'हरियाणा (06)' -> '06'. The number in brackets must agree with the name."""
    t = plain(s or "").translate(DIGITS)
    codes = {c for name, c in _STATES.items() if name in t}
    printed = re.search(r"\b(\d{2})\b", t)
    if len(codes) != 1 or printed and printed.group(1) not in codes:
        return None
    return codes.pop()


def _gap(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def _spell(n: int) -> list[tuple[str, int]]:
    """203 -> [('n', 2), ('s', 100), ('n', 3)]"""
    out = []
    for v in (10**7, 10**5, 10**3, 100):
        q, n = divmod(n, v)
        if q:
            out += (_spell(q) if q > 99 else [("n", q)]) + [("s", v)]
    return out + ([("n", n)] if n else [])


def words_in(text: str | None) -> list[str] | None:
    """The words of the amount, from the line that spells it out: at least one of सौ, हजार, लाख, करोड़ and no digits."""
    for line in re.split(r"[\n|]|<[^>]*>", plain(text or "")):
        tail = re.split(r"[:：]", line)[-1]
        words = re.findall(r"[\u0900-\u097f]+", tail)
        if sum(w in _SCALES for w in words) == 0 or re.search(r"\d|[०-९]", tail):
            continue
        out = []
        for w in words:
            if _RUPEE.match(w) and out:
                break
            out.append(w)
        # words before the amount ("कुल राशि ...") are skipped: start at the first number word
        while out and out[0] not in _NUMBER and out[0] not in _SCALES and min(_gap(out[0], k) for k in _NUMBER) > 2:
            out.pop(0)
        if len(out) >= 2:
            return out
    return None


def _shape(words):
    return [_SCALES.get(w) for w in words]


def words_say(text: str | None) -> tuple[int, bool] | None:
    """(amount, every word was spelled correctly). The nearest reading, to show to a person; None if it makes no sense."""
    words = words_in(text)
    if not words:
        return None
    total, part, exact = 0, None, True
    for w in words:
        if w in _SCALES:
            if part is None:
                return None
            if _SCALES[w] == 100:
                part *= 100
            else:
                total, part = total + part * _SCALES[w], None
            continue
        best = min(_NUMBER, key=lambda k: _gap(w, k))
        d = _gap(w, best)
        near = {_NUMBER[k] for k in _NUMBER if _gap(w, k) == d}
        if d > 2 or len(near) > 1 or d and min(_gap(w, k) for k in _SCALES) <= d:
            return None         # unclear, or just as close to सौ, हजार, लाख
        exact &= d == 0
        if part is not None and part % 100:
            return None         # two numbers in a row, as in "छह मौ पचास": the word between them was misread
        part = (part or 0) + _NUMBER[best]
    return total + (part or 0), exact


def words_match(amount, text: str | None) -> bool | None:
    """Do the words on the page say this amount (whole rupees)? True, False, or None when they are missing or unclear."""
    words = words_in(text)
    if not words or amount is None:
        return None
    want = _spell(int(amount))
    if [v if t == "s" else None for t, v in want] != _shape(words):
        # An extra लाख cannot be a spelling slip. A missing one can, so then the words must be readable as a whole.
        extra = {v for v in _shape(words) if v} - {v for t, v in want if t == "s"}
        return False if extra or words_say(text) else None
    sure = True
    for w, (t, n) in zip(words, want):
        if t == "s":
            continue
        mine = min(_gap(w, k) for k, v in _NUMBER.items() if v == n)
        rival = min(_gap(w, k) for k, v in _NUMBER.items() if v != n)
        if rival == 0 or rival <= 1 and mine - rival >= 2:
            return False
        sure &= mine <= 1 and mine < rival
    return True if sure else None
