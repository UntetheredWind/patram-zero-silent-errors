"""Run plain Patram 1.5 over a synthetic set (needs a GPU; see README for hardware).

    python scripts/run_patram.py --model <local folder or hub id> --data data/synth_clean --out outputs/day2
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from patram_trust import batch, runner  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=runner.MODEL_ID)
    ap.add_argument("--data", default="data/synth_clean")
    ap.add_argument("--out", default="outputs/day2")
    ap.add_argument("--prompts", default="extract,markdown")
    ap.add_argument("--quant", default="auto", choices=["auto", "none", "4bit"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--max-hours", type=float)
    a = ap.parse_args()
    model, processor = runner.load(a.model, token=os.environ.get("HF_TOKEN"), quant=a.quant)
    deadline = time.time() + a.max_hours * 3600 if a.max_hours else None
    left = sum(batch.run(model, processor, a.data, a.out, p, a.limit, deadline) for p in a.prompts.split(","))
    print("complete" if not left else f"{left} pages left; run again to resume")
