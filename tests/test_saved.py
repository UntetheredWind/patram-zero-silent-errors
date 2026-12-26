"""The published answers hold no full account or card number, and masking changes nothing else.

    python tests/test_saved.py
"""
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.saved import ARCHIVE, accounts, masked  # noqa: E402


def main() -> None:
    line = json.dumps({"id": "x", "text": "BANK ACC MBB 1234 5678 9012\nTEL 012345678901\nTotal 56.78", "tokens": ["BANK ACC MBB 12", "34 56", "78 9012\n", "TEL 012345678901\nTotal 56.78"],
                       "alternatives": {"1": [["34 56", -0.1], ["84 56", -2.0]], "3": [["TEL 0", -0.1]]}, "words": ["Shell Loyalty Card", "7000000000000001", "Total"]})
    files = {"outputs/sroie_x/raw.jsonl": (line + "\r\n").encode(), "outputs/day2/raw.jsonl": line.encode()}
    new = masked(files)
    r = json.loads(new["outputs/sroie_x/raw.jsonl"])
    assert r["text"] == "BANK ACC MBB XXXX XXXX XXXX\nTEL 012345678901\nTotal 56.78" and "".join(r["tokens"]) == r["text"], "a phone number and an amount stay"
    assert r["alternatives"] == {"1": [["XX XX", -0.1], ["XX XX", -2.0]], "3": [["TEL 0", -0.1]]} and r["words"][1] == "X" * 16
    assert new["outputs/sroie_x/raw.jsonl"].endswith(b"\r\n") and new["outputs/day2/raw.jsonl"] == files["outputs/day2/raw.jsonl"], "only the public receipts"
    assert accounts(new) == set() and masked(new) == new
    with zipfile.ZipFile(ARCHIVE) as z:
        found = accounts({n: z.read(n) for n in z.namelist()})
    assert not found, f"{len(found)} account or card numbers in the archive"
    print("ok")


if __name__ == "__main__":
    main()
