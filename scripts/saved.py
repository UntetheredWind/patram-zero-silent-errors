"""Patram's saved answers and the answer keys, so that every score can be computed again without a GPU.

    python scripts/saved.py            # unpack results/saved_answers.zip into outputs/ and data/ (evaluate.py does this by itself)
    python scripts/saved.py --pack     # write the archive again from outputs/ and data/

The answers are packed as Patram gave them, with one exception: on the public receipts (SROIE, CORD) every full bank account, loyalty card and
membership number is replaced by X's of the same length, in the text, in the tokens and in the answer keys. No score uses them. Files that are already
there are never overwritten.
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results/saved_answers.zip"
FILES = [
    "outputs/day2/*_raw.jsonl", "outputs/day3/design/reread_raw.jsonl", "outputs/day3/holdout/*_raw.jsonl",
    "outputs/day4/fresh_english/*_raw.jsonl", "outputs/day4/fresh_hindi/*_raw.jsonl", "outputs/day4/run/*_raw.jsonl", "outputs/day4/slips/*_raw.jsonl",
    "outputs/day5/stress/*_raw.jsonl", "outputs/day5/stress_fresh/*_raw.jsonl", "outputs/day5/doubt/*_raw.jsonl",
    "outputs/day7/design_raw.jsonl", "outputs/day7/look_design_jobs.json", "outputs/day7/features_own_raw.jsonl", "outputs/day7/features_own_jobs.json",
    "outputs/day7/unread_invoices.jsonl", "data/unread_invoices/labels/*.json", "outputs/day7/unread/look_raw.jsonl", "outputs/day7/unread/*_unread/*_raw.jsonl", "outputs/day8/api/*.json", "data/cord/unread.jsonl", "data/sroie/unread.jsonl",
    "outputs/day5/cord_validation/*_raw.jsonl", "outputs/day5/cord_test/*_raw.jsonl", "outputs/day5/sroie_train/*_raw.jsonl", "outputs/day5/sroie_test/*_raw.jsonl",
    "data/synth_clean/labels/*.json", "data/synth_holdout/labels/*.json", "data/synth_fresh/labels/*.json",
    "data/stress/labels/*.json", "data/stress/manifest.jsonl", "data/stress_fresh/labels/*.json", "data/stress_fresh/manifest.jsonl",
    "outputs/day9/outside_invoices.jsonl", "data/outside_invoices/labels/*.json", "outputs/day11/*_raw.jsonl",
    "data/reading_test/labels.jsonl", "data/fresh_hindi/labels.jsonl", "data/slips/set/labels.jsonl", "data/mark_sheets/labels.jsonl",
    "data/cord/validation.jsonl", "data/cord/test.jsonl", "data/sroie/train.jsonl", "data/sroie/test.jsonl",
]
# The real pharmacy bills (outputs/day5/bills_*, data/pharmacy) name real businesses. They are never packed; only their scores are published.
NEVER = ("bills", "pharmacy")


RECEIPTS = ("sroie", "cord")
# A label, then a number of 11 digits or more, on the same line or the next one; in the answer keys the next word of a list.
ACCOUNT = re.compile(r"(?i)(?:bank acc\w*|\bacc(?:ount)? ?no\b|maybank|(?:loyalty|member(?:ship)?|credit|debit) (?:card|number|no)\b|loyalty programme today)(?:(?!X{3})[^\d\n]){0,24}\n?[^\w\n]{0,8}((?:\d[ -]?){10,}\d)")


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, (list, dict)):
        for v in x.values() if isinstance(x, dict) else x:
            yield from _strings(v)


def accounts(files: dict[str, bytes]) -> set[str]:
    """The digits of every full account, card or membership number on the public receipts."""
    out = set()
    for name, data in files.items():
        if any(w in name for w in RECEIPTS):
            for line in data.decode("utf-8").splitlines():
                r = json.loads(line)
                out |= {re.sub(r"\D", "", m[1]) for m in ACCOUNT.finditer("\n".join(s for k, v in r.items() if k not in ("tokens", "alternatives") for s in _strings(v)))}
    return out


def _hide(x, rx: re.Pattern):
    if isinstance(x, str):
        return rx.sub(lambda m: re.sub(r"\d", "X", m[0]), x)
    if isinstance(x, dict):
        return {k: _hide(v, rx) for k, v in x.items()}
    return [_hide(v, rx) for v in x] if isinstance(x, list) else x


def masked(files: dict[str, bytes]) -> dict[str, bytes]:
    """The same files without those numbers. A line that has none stays as it is, byte for byte."""
    found = sorted(accounts(files), key=len, reverse=True)
    if not found:
        return files
    rx, out = re.compile("|".join(r"[ -]?".join(d) for d in found)), dict(files)
    for name, data in files.items():
        if not any(w in name for w in RECEIPTS):
            continue
        lines = data.decode("utf-8").split("\n")
        for i, line in enumerate(lines):
            if not line.strip():
                continue
            r = json.loads(line)
            new = {k: v if k in ("tokens", "alternatives") else _hide(v, rx) for k, v in r.items()}
            if r.get("tokens"):          # a number is spread over several tokens
                whole, tokens, at = _hide("".join(r["tokens"]), rx), [], 0
                for n, token in enumerate(r["tokens"]):
                    tokens.append(whole[at:at + len(token)])
                    at += len(token)
                    if tokens[-1] != token and str(n) in (new.get("alternatives") or {}):
                        new["alternatives"] = new["alternatives"] | {str(n): [[re.sub(r"\d", "X", a), p] for a, p in new["alternatives"][str(n)]]}
                new["tokens"] = tokens
            if new != r:
                lines[i] = json.dumps(new, ensure_ascii=False) + "\r" * line.endswith("\r")
        out[name] = "\n".join(lines).encode("utf-8")
    return out


def pack() -> None:
    names = [f for pattern in FILES for f in sorted(ROOT.glob(pattern))]
    for pattern in FILES:
        assert list(ROOT.glob(pattern)), f"nothing found for {pattern}"
    assert not [f for f in names if any(w in f.as_posix().lower() for w in NEVER)]
    ARCHIVE.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(ARCHIVE, "w", zipfile.ZIP_LZMA) as z:
        for name, data in masked({f.relative_to(ROOT).as_posix(): f.read_bytes() for f in names}).items():
            z.writestr(zipfile.ZipInfo(name, (2026, 12, 25, 0, 0, 0)), data, zipfile.ZIP_LZMA)
    print(f"{len(names)} files, {sum(f.stat().st_size for f in names) / 1e6:.0f} MB -> {ARCHIVE.relative_to(ROOT)}, {ARCHIVE.stat().st_size / 1e6:.1f} MB")


def unpack() -> int:
    """Put back what is missing. Returns how many files were written."""
    if not ARCHIVE.exists():
        return 0
    new = 0
    with zipfile.ZipFile(ARCHIVE) as z:
        for name in z.namelist():
            f = (ROOT / name).resolve()
            assert f.is_relative_to(ROOT), name
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(z.read(name))
                new += 1
    return new


if __name__ == "__main__":
    pack() if "--pack" in sys.argv else print(f"{unpack()} files unpacked")
