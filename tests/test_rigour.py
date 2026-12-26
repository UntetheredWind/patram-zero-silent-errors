"""The published error ranges, ablation and baselines come out the same, and agree with the first scores quoted in the README."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import rigour  # noqa: E402


def main() -> None:
    text = rigour.tables()
    assert text == rigour.OUT.read_text(encoding="utf-8"), "run scripts/rigour.py --publish and check the README"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for line in ("| All |", "| 100 CORD", "| 361 SROIE"):
        cells = next(x for x in text.splitlines() if x.startswith(line)).split("|")[3:6]
        for low_high in cells:
            value, low, high = re.findall(r"[\d.]+(?=%)", low_high)
            assert f"{value}% ({low} to {high})" in readme, (line, low_high)
    full, sums = (re.findall(r"\| (\d+) (?=\|)", next(x for x in text.splitlines() if x.startswith(f"| {n} |"))) for n in ("all checks", "without the sums"))
    assert int(full[0]) < int(sums[0]) and int(full[1]) < int(sums[1])


if __name__ == "__main__":
    main()
    print("ok")
