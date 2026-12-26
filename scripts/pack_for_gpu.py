"""Bundle code + one dataset into zips small enough for a browser upload (each under --mb).

    python scripts/pack_for_gpu.py --data data/synth_clean --out outputs/day2/upload
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/synth_clean")
    ap.add_argument("--out", default="outputs/day2/upload")
    ap.add_argument("--mb", type=float, default=9.3)
    a = ap.parse_args()
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("patram_bundle_*.zip"):
        old.unlink()
    files = [p for d in ("patram_trust", "scripts") for p in sorted((ROOT / d).rglob("*.py"))]
    files += [p for p in [ROOT / "outputs/day1/day1_extract_raw.jsonl"] if p.exists()]
    files += [p for p in sorted((ROOT / a.data).rglob("*")) if p.is_file()]
    part, size, zf = 0, 1e18, None
    for p in files:
        n = p.stat().st_size
        if size + n > a.mb * 1e6:
            if zf:
                zf.close()
            zf, size = zipfile.ZipFile(out / f"patram_bundle_{part}.zip", "w", zipfile.ZIP_DEFLATED), 0
            part += 1
        zf.write(p, p.relative_to(ROOT).as_posix())
        size += n
    zf.close()
    for p in sorted(out.glob("*.zip")):
        print(f"{p} {p.stat().st_size / 1e6:.1f} MB", file=sys.stdout)
