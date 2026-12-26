"""The doubt parsers and scorer on made-up answers. Needs data/stress; no GPU.

    python tests/test_doubt.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.doubt import KEYS, conflict, marks, strip_marks, table  # noqa: E402
from scripts.score_doubt import labels, rows  # noqa: E402


def main() -> None:
    assert strip_marks("<partial_blur>2,252</partial_blur>") == ("2,252", "partial") and strip_marks("<heavy_blur></heavy_blur>") == (None, "heavy")
    assert strip_marks("37<heavy_blur>,18</heavy_blur>3") == ("37,183", "heavy") and strip_marks("12") == ("12", None) and strip_marks(12) == (12, None)
    assert conflict('```json\n{"consistent": false, "conflicts": ["x"]}\n```') is True and conflict("Yes, they agree.") is None
    keys = labels()
    pages = [i for i in keys if i.startswith(("clean", "blur", "photocopy", "misprint", "awkward-blank"))]
    n = Counter()
    for i in pages:
        g = keys[i]["ground_truth"]
        cols = ["Sl No.", "Description of Goods", "HSN/SAC", "Quantity", "Rate", "per", "GST Rate", "Amount"]
        lines = [[j + 1, it["description"], it["hsn"], f"{it['quantity']}", f"{it['unit_price']:,.2f}", "Nos", f"{it['gst_rate']:g}%", f"{it['taxable_value']:,.2f}"]
                 for j, it in enumerate(g["line_items"])]
        perfect = {"marks": json.dumps({"values": {k: g[k] for k in KEYS} | {"eway_bill_number": None}, "not_on_page": [], "unclear": []}),
                   "sure": json.dumps({k: {"value": g[k], "confidence": "high"} for k in KEYS}), "table": json.dumps({"columns": cols, "rows": lines})}
        found = rows(keys[i], perfect, {"pred": g})
        bad = [r for r in found if r["own"] != "right" or r["first"] != "right" or r["doubt"]]
        assert not bad, (i, bad[:3])
        assert len([r for r in found if r["signal"] == "table"]) == 6 * len(lines), i
        spoiled = json.dumps({"values": {k: g[k] for k in KEYS} | {"seller_name": "<partial_blur>Xyz</partial_blur>"}, "unclear": ["buyer_name"]})
        c = Counter((r["own"], r["doubt"]) for r in rows(keys[i], {"marks": spoiled}, None))
        assert c["wrong", True] == 1 and c["right", True] == 1 and not c["wrong", False], (i, c)
        n["pages"] += 1
    assert not marks("no JSON here") and not table("nor here")
    print("ok:", n["pages"], "pages; a flawless, confident reader shows no errors and no doubt")


if __name__ == "__main__":
    main()
