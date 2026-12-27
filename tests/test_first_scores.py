"""The published first scores come out again from the frozen rules, and a changed rule file is noticed.

    python tests/test_first_scores.py
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.first_scores import RULES, check_fingerprints  # noqa: E402


def main() -> None:
    r = subprocess.run([sys.executable, "scripts/first_scores.py"], cwd=ROOT, capture_output=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    rows = [[c.strip(" *") for c in line.split("|")[1:-1]] for line in r.stdout.splitlines() if line.startswith("| ")]
    total = rows[-1]
    assert total[0] == "All" and total[2:5] == ["23,832", "1,054", "185"], total
    for doc in ("README.md", "docs/failures.md"):                       # the documents show the same totals
        text = (ROOT / doc).read_text(encoding="utf-8")
        assert re.search(r"\*\*23,832\*\* \| \*\*1,054\*\* \| \*\*185\*\*", text), doc

    for rules in RULES.iterdir():
        check_fingerprints(rules)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(shutil.copytree(RULES / "day3", Path(tmp) / "day3"))
        (copy / "checks.py").write_text((copy / "checks.py").read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        try:
            check_fingerprints(copy)
        except AssertionError:
            print("ok")
        else:
            raise SystemExit("a changed rule file was not noticed")


if __name__ == "__main__":
    main()
