"""Amounts in Hindi words: every amount must match its own words, and never the words of another amount."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from patram_trust import hindi as H  # noqa: E402

FIRST = {}
for word, n in H._NUMBER.items():
    FIRST.setdefault(n, word)
SCALE = {v: k for k, v in H._SCALES.items()}


def spell(n):
    return "राशि (शब्दों में): " + " ".join(FIRST[v] if t == "n" else SCALE[v] for t, v in H._spell(n)) + " रुपये मात्र"


rng = random.Random(1)
for _ in range(3000):
    n = rng.randint(101, 99_999_999)
    s = spell(n)
    assert H.words_say(s) == (n, True) and H.words_match(n, s) is True, (n, s)
    m = int("".join(rng.choice("0123456789") if rng.random() < 0.3 else c for c in str(n)))
    assert m == n or m == 0 or H.words_match(m, s) is False, (n, m, s)
misspelled = "एक लाख अठवान हजार छह सौ चौकन रुपये मात्र"        # how Patram wrote 1,58,654
assert H.words_say(misspelled) == (158654, False)
assert H.words_match(97448, misspelled) is False
assert H.words_match(158654, misspelled) is not False
assert H.words_match(3206, "तिरानवे हजार दो सौ छह रुपये") is False
assert H.words_match(500, "no words here") is None
assert H.state_code("हरियाणा (06)") == "06" and H.state_code("हरियाणा (07)") is None and H.state_code("उत्तर प्रदेश") == "09"
print("ok: 3000 amounts in Hindi words")
