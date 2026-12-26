"""Run every test, several at a time. No GPU needed.

    python tests/run_all.py
"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.saved import unpack  # noqa: E402


def run(test: Path) -> tuple[str, int, float, str]:
    start = time.time()
    r = subprocess.run([sys.executable, str(test)], cwd=ROOT, env=os.environ | {"PYTHONUTF8": "1"}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8")
    return test.stem, r.returncode, time.time() - start, r.stdout


if __name__ == "__main__":
    unpack()
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(run, sorted((ROOT / "tests").glob("test_*.py"))))
    for name, code, seconds, out in results:
        print(f"{'ok  ' if code == 0 else 'FAIL'} {name} ({seconds:.0f} s)")
        if code:
            print(out[-2000:])
    sys.exit(any(code for _, code, _, _ in results))
