"""Reader wrong or paper wrong? On perfect and on misread pages of the stress set. Needs data/stress; no GPU.

    python tests/test_paper.py
"""
from __future__ import annotations

import copy
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.gst import amount_in_words  # noqa: E402
from patram_trust.paper import money, paper_errors  # noqa: E402
from scripts.score_doubt import labels  # noqa: E402

NUMBERS = ("quantity", "unit_price", "taxable_value")


def page(g: dict, words: str) -> str:
    """Page text the way Patram writes it for layout B."""
    out = [f"# {g['seller_name']}", f"GSTIN: {g['seller_gstin']}", "BILL TO", f"**{g['buyer_name']}**", f"GSTIN: {g['buyer_gstin']}",
           "| # | Item | HSN/SAC | Qty | Rate | GST | Taxable |", "|---|---|---|---|---|---|---|"]
    out += [f"| {i + 1} | {it['description']} | {it['hsn']} | {it['quantity']:g} | {money(it['unit_price'])} | {it['gst_rate']:g}% | {money(it['taxable_value'])} |"
            for i, it in enumerate(g["line_items"])]
    out += [f"| Sub Total | {money(g['taxable_value'])} |"] + [f"| {k.upper()} | {money(g[k])} |" for k in ("cgst", "sgst", "igst") if g[k]]
    return "\n".join(out + [f"| Round off | {g['round_off'] or 0} |", f"| **Total** | **{money(g['grand_total'] or 0)}** |", words])


def spelled(g: dict) -> list[dict]:
    text = "\n".join(" ".join(g[k]) for k in ("seller_gstin", "buyer_gstin") if g[k])
    return [{"strip": s, "text": text} for s in ("page", "strip0")]


def main() -> None:
    assert [money(x) for x in (5, 1234.5, 123456, 12345678.9, -950)] == ["5.00", "1,234.50", "1,23,456.00", "1,23,45,678.90", "-950.00"]
    hit, misread = Counter(), Counter()
    for i, lab in labels().items():
        g = lab["ground_truth"]
        if lab["condition"] not in ("clean", "misprint") and not i.startswith("blur-light"):
            continue
        right = (lab.get("true_gold") or g)["grand_total"]
        said = right
        if lab["strength"] == "words":
            said = right + 1000
        md = page(g, amount_in_words(said))
        found = paper_errors({"id": i, "pred": g}, md, spelled(g))
        if lab["condition"] != "misprint":
            assert not found, (i, found)
            for seed in range(20):                     # one digit misread in the first answer only: never the paper's fault
                rng, bad = random.Random(f"{i}{seed}"), copy.deepcopy(g)
                box, k = rng.choice([(it, k) for it in bad["line_items"] for k in NUMBERS] + [(bad, "taxable_value"), (bad, "grand_total")])
                s = f"{box[k]:.2f}"
                j = rng.choice([n for n, c in enumerate(s) if c.isdigit()])
                box[k] = float(s[:j] + rng.choice([c for c in "123456789" if c != s[j]]) + s[j + 1:])
                misread["paper blamed" if paper_errors({"id": i, "pred": bad}, md, spelled(g)) else "ok"] += 1
        else:
            hit[lab["strength"], "said"] += bool(found)
            hit[lab["strength"], "right field"] += any(set(e["fields"]) & set(lab["wrong_on_paper"]) for e in found)
            if "-v" in sys.argv:
                print(i, lab["wrong_on_paper"], *[f"{e['fields']}: {e['why']}" for e in found], sep="\n   ")
    print("faulty bills recognised, of 4 each:", dict(hit))
    print("one digit misread on a correct bill:", dict(misread))
    assert all(hit[k, "said"] == 4 for k in ("total", "line", "words", "gstin", "taxtype")), hit
    assert misread["paper blamed"] <= 0.02 * misread["ok"], misread


if __name__ == "__main__":
    main()
