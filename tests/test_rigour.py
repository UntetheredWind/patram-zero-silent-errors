"""The published error ranges, ablation and baselines come out the same, and agree with the first scores quoted in the README."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import rigour  # noqa: E402


def main() -> None:
    # bill a: every scored value accepted, yet the page says review (a value with no answer key is marked); b: wrong, nobody asked;
    # c: asked, and a wrong value got through as well; d: only a value left empty, nothing marked
    ours, alone = rigour.bills_of({"pages": {"a": [3, 0, 3, 0], "b": [3, 1, 3, 1], "c": [3, 1, 2, 1], "d": [3, 0, 2, 0]},
                                   "person": {"a": True, "b": False, "c": True, "d": False}, "blank": {"a": 0, "b": 0, "c": 0, "d": 1}})
    assert ours == {"asked": 2, "also": 1, "bad": 1, "empty": 1} and alone == {"good": 1, "bad": 2, "empty": 1}, (ours, alone)
    held = rigour.by_bill([(None, False, False, "e"), (0.9, True, True, "f"), (0.2, False, True, "f")], lambda r: r[1])
    assert held == {"empty": 1, "asked": 1}, held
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
