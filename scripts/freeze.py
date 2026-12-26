"""Record, or verify, the exact rule code used for a held-out test.

    python scripts/freeze.py --out outputs/day3/frozen.json     # before looking at the held-out answers
    python scripts/freeze.py --check outputs/day3/frozen.json   # when scoring them
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ["alone", "bill", "checks", "decide", "discover", "doubt", "document", "extract", "gst", "hindi", "ledger", "locate", "look", "names", "paper", "repair", "reread", "score",
         "signals", "straighten"]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--check")
    a = ap.parse_args()
    now = {f"patram_trust/{n}.py": hashlib.sha256((ROOT / f"patram_trust/{n}.py").read_bytes()).hexdigest() for n in RULES}
    if a.check:
        old = json.loads((ROOT / a.check).read_text(encoding="utf-8"))
        changed = [k for k, h in old["sha256"].items() if now.get(k) != h]
        print(f"rules frozen {old['frozen_at']}:", "unchanged" if not changed else f"CHANGED {changed}")
        sys.exit(bool(changed))
    (ROOT / a.out).write_text(json.dumps({"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S"), "sha256": now}, indent=1), encoding="utf-8")
    print("frozen", len(now), "files")
