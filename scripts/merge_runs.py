"""Join the outputs of split runs into one folder, one line per page, in page order.

    python scripts/merge_runs.py outputs/day2/job_a outputs/day2/job_b --out outputs/day2
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from patram_trust.batch import PROMPTS, read_jsonl  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    for prompt in PROMPTS:
        recs = {r["id"]: r for run in a.runs for r in read_jsonl(Path(run) / f"{prompt}_raw.jsonl")}
        with open(Path(a.out) / f"{prompt}_raw.jsonl", "w", encoding="utf-8") as fh:
            for k in sorted(recs):
                fh.write(json.dumps(recs[k], ensure_ascii=False) + "\n")
        print(prompt, len(recs), "pages")
    again = {(r["id"], r["strip"]): r for run in a.runs for r in read_jsonl(Path(run) / "reread_raw.jsonl")}
    if again:
        (Path(a.out) / "reread_raw.jsonl").write_text("".join(json.dumps(again[k], ensure_ascii=False) + "\n" for k in sorted(again)), encoding="utf-8")
        print("reread", len(again), "readings")
