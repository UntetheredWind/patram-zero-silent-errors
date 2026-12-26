"""Patram's saved answers and the answer keys, so that every score can be computed again without a GPU.

    python scripts/saved.py            # unpack results/saved_answers.zip into outputs/ and data/ (evaluate.py does this by itself)
    python scripts/saved.py --pack     # write the archive again from outputs/ and data/

The answers are packed exactly as Patram gave them. Files that are already there are never overwritten.
"""
from __future__ import annotations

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
    "data/reading_test/labels.jsonl", "data/fresh_hindi/labels.jsonl", "data/slips/set/labels.jsonl",
    "data/cord/validation.jsonl", "data/cord/test.jsonl", "data/sroie/train.jsonl", "data/sroie/test.jsonl",
]
# The real pharmacy bills (outputs/day5/bills_*, data/pharmacy) name real businesses. They are never packed; only their scores are published.
NEVER = ("bills", "pharmacy")


def pack() -> None:
    names = [f for pattern in FILES for f in sorted(ROOT.glob(pattern))]
    for pattern in FILES:
        assert list(ROOT.glob(pattern)), f"nothing found for {pattern}"
    assert not [f for f in names if any(w in f.as_posix().lower() for w in NEVER)]
    ARCHIVE.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(ARCHIVE, "w", zipfile.ZIP_LZMA) as z:
        for f in names:
            z.writestr(zipfile.ZipInfo(f.relative_to(ROOT).as_posix(), (2026, 12, 25, 0, 0, 0)), f.read_bytes(), zipfile.ZIP_LZMA)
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
