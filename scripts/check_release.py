"""Before the repository goes public: is there a key, an identity number or a private bill in it?

    python scripts/check_release.py        # every tracked file, inside the archives as well, and every earlier commit

Stops (exit code 1) on what must never be published. Lists, without showing them, what the public receipts contain about real shops.
"""
from __future__ import annotations

import io
import re
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.api import key  # noqa: E402
from scripts.saved import ACCOUNT  # noqa: E402

SECRET = re.compile(r"hf_[A-Za-z0-9]{20,}|\bsk-[A-Za-z0-9_-]{20,}|AIza[\w-]{30,}|\bgh[pousr]_\w{30,}|KGAT_\w{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|eyJ[\w-]{20,}\.[\w-]*\.|PATRAM_API_KEY=[ \t]*[\w-]{8,}")
AADHAAR = re.compile(r"(?i)(?:aadhaar|aadhar|आधार)[^\d\n]{0,25}(\d{4}[ -]?\d{4}[ -]?\d{4})(?!\d)")
PAN = re.compile(r"(?i)\bPAN\b[^\w\n]{0,6}(?:no\.?|number)?[^\w\n]{0,4}([A-Z]{5}\d{4}[A-Z])(?![A-Z0-9])")
SHOPS = {"e-mail addresses": re.compile(r"[\w.+-]+@[\w-]+\.(?!example)[A-Za-z]{2,}"), "cashiers' names": re.compile(r"(?i)cashier\W{0,4}[A-Z][a-z]+")}
PRIVATE = ("pharmacy", "bills_test", "bills_dev")          # folders with real pharmacy bills or what Patram read on them
PLAIN = (".jpg", ".png", ".pdf")


def git(*a: str) -> bytes:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, check=True).stdout


def parts(name: str, data: bytes):
    """(name, text) of a file, and of every file inside an archive."""
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                yield from parts(f"{name}/{n}", z.read(n))
    elif not name.endswith(PLAIN):
        yield name, data.decode("utf-8", "replace")


def objects() -> dict[str, str]:
    """{blob: path} of every file in every commit."""
    lines = git("rev-list", "--objects", "--all").decode("utf-8").splitlines()
    return {x[:40]: x[41:] for x in lines if len(x) > 41}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    secret, bad, shops, seen = key(), [], Counter(), 0
    tracked = [f for f in git("ls-files", "-z").decode("utf-8").split("\0") if f]
    new = [f for f in git("ls-files", "-z", "--others", "--exclude-standard").decode("utf-8").split("\0") if f]
    todo = [(f, (ROOT / f).read_bytes()) for f in tracked + new if (ROOT / f).exists()]
    now = len(todo)
    done = {git("hash-object", "--", f).decode().strip() for f in tracked if f.endswith(".zip") and (ROOT / f).exists()}         # the large ones need not be read twice
    todo += [(f"earlier commit: {path}", git("cat-file", "blob", blob)) for blob, path in objects().items() if blob not in done and git("cat-file", "-t", blob).strip() == b"blob"]
    for i, (name, data) in enumerate(todo):
        if re.search(r"(^|[ /])\.env$", name):
            bad.append(f"{name}: the file with the key is in git")
        for n, text in parts(name, data):
            seen += 1
            inside = n.split(".zip/")[-1].lower() if ".zip/" in n else ""
            if any(w in inside or f"data/{w}" in n or f"outputs/day5/{w}" in n for w in PRIVATE):
                bad.append(f"{n}: a private bill")
            if SECRET.search(text) or secret and secret in text:
                bad.append(f"{n}: a key")
            if AADHAAR.search(text):
                bad.append(f"{n}: an Aadhaar number")
            if PAN.search(text):
                bad.append(f"{n}: a PAN")
            if ("sroie" in n or "cord" in n) and ACCOUNT.search(re.sub(r"\\n|\", \"", "\n", text)):
                bad.append(f"{n}: a bank account or card number")
            if i < now:
                shops.update({k: len(set(rx.findall(text))) for k, rx in SHOPS.items() if ("sroie" in n or "cord" in n) and rx.search(text)})
    print(f"{seen} files looked through: {now} in the working folder with their archives, the rest in earlier commits")
    print("Keys, Aadhaar numbers, PANs, bank account and card numbers, private bills: " + ("none" if not bad else f"{len(bad)} FOUND"))
    for x in bad:
        print("  STOP:", x)
    if shops:
        print("On the public receipts (SROIE, CORD), as in the data sets themselves: " + ", ".join(f"{v} {k}" for k, v in shops.items()))
    print("Licence of this code: " + ("LICENSE is there" if (ROOT / "LICENSE").exists() else "no LICENSE file yet"))
    print("Written into every commit: " + ", ".join(sorted({x.rsplit("@", 1)[-1] for x in git("log", "--all", "--format=%ae").decode().split()})) + " addresses")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
