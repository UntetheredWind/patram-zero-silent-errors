"""Rehearsal of the fresh-page scorer with flawless made-up answers, before Patram's are looked at. No GPU.

    python tests/test_fresh.py
"""
from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import scripts.score_fresh as fresh  # noqa: E402
from patram_trust.gst import amount_in_words  # noqa: E402
from tests.test_paper import page, spelled  # noqa: E402


def main() -> None:
    out = {"extract": [], "markdown": [], "reread": []}
    for prefix, folder in (("fresh_", "data/stress_fresh"), ("seen_", "data/stress")):
        for m in map(json.loads, open(ROOT / folder / "manifest.jsonl", encoding="utf-8")):
            if prefix == "seen_" and not m["id"].startswith(("skew-medium", "skew-strong")):
                continue
            lab = json.loads((ROOT / folder / f"labels/{m['id']}.json").read_text(encoding="utf-8"))
            g, i = lab["ground_truth"], prefix + m["id"]
            right = (lab.get("true_gold") or g)["grand_total"]
            out["extract"].append({"id": i, "pred": g})
            out["markdown"].append({"id": i, "text": page(g, amount_in_words(right + 1000 if lab["strength"] == "words" else right))})
            out["reread"] += [{"id": i, **x} for x in spelled(g)]
    assert len(out["extract"]) == 80
    with tempfile.TemporaryDirectory() as t:
        for name, rows in out.items():
            (Path(t) / f"{name}_raw.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        fresh.FRESH = t
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            fresh.main(True)
    text = text.getvalue()
    top = text.split("Does straightening")[0]
    assert "silent:" not in text and "verdict:" not in text, text
    assert re.search(r"\| All \| 60 \| 0 of \d+ \| \*\*0\*\*", top), text
    assert "| Wrong on the paper | 20 | 20 | 20 |" in text and "| Wrong on the paper and blurred | 10 | 10 | 10 |" in text, text
    print("ok: 60 fresh pages; a flawless reader has no silent errors, and all 30 faulty bills are recognised")


if __name__ == "__main__":
    main()
