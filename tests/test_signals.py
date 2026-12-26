"""Signals and checks must stay silent on perfect answers and fire on planted errors. Needs data/synth_clean; no GPU.

    python tests/test_signals.py
"""
from __future__ import annotations

import copy
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from patram_trust.checks import check_page  # noqa: E402
from patram_trust.gst import format_inr, is_valid_gstin  # noqa: E402
from patram_trust.names import check_name  # noqa: E402
from patram_trust.repair import check_gstin, fold  # noqa: E402
from patram_trust.reread import parse_gstins  # noqa: E402
from patram_trust.signals import all_flags, token_probs  # noqa: E402


def perfect(label: dict) -> tuple[dict, str]:
    """The answer and the Markdown page a flawless reader would produce."""
    g, st = label["ground_truth"], label["style"]
    d = date.fromisoformat(g["invoice_date"]).strftime(st["date_fmt"])
    m = lambda x: format_inr(x, st["indian"])  # noqa: E731
    md = (f"**{g['seller_name']}**\nGSTIN: {g['seller_gstin']}\nInvoice No. {g['invoice_number']} Dated {d}\n"
          f"{g['buyer_name']}, City\nGSTIN {g['buyer_gstin']}\nPlace: {g['place_of_supply']} (09)\n| a | b |\n")
    for it in g["line_items"]:
        md += (f"| {it['description']} | {it['hsn']} | {it['quantity']:g} Pcs | {st['cur']}{m(it['unit_price'])} "
               f"| {it['gst_rate']:g}% | {m(it['taxable_value'])} |\n")
    md += " | ".join(m(g[k]) for k in ("taxable_value", "cgst", "sgst", "igst", "round_off", "grand_total"))
    md += f"\n{g['amount_in_words']}\n"
    pred = {k: v for k, v in g.items() if k != "amount_in_words"} | {"invoice_date": d}
    return pred, md


def planted(label: dict, pred: dict, md: str) -> None:
    """One error of each day 3 kind: found, blamed on the right field, and repaired only when Patram read the value."""
    pid = label["id"]

    def findings(bad, page=md, rereads=()):
        return {k: c for k, c in check_page({"pred": bad}, page, rereads).items() if c["status"] != "ok"}

    # a misread amount: only that field is reported, and the second reading supplies the value
    bad = copy.deepcopy(pred)
    bad["line_items"][0]["taxable_value"] += 90
    got = findings(bad)
    assert list(got) == ["items.0.taxable_value"] and got["items.0.taxable_value"]["status"] == "repaired", (pid, got)
    assert got["items.0.taxable_value"]["value"] == pred["line_items"][0]["taxable_value"], (pid, got)
    # the same misread in both readings: still found, but nothing to repair it with
    truth = copy.deepcopy(label["ground_truth"])
    truth["taxable_value"] += 1000.37
    bad = copy.deepcopy(pred) | {"taxable_value": truth["taxable_value"]}
    got = findings(bad, perfect(label | {"ground_truth": truth})[1])
    one_line = len(pred["line_items"]) == 1  # there the line amount is the same number, read correctly
    assert got["taxable_value"]["status"] == "suspect" or one_line and got["taxable_value"]["value"] == pred["taxable_value"], (pid, got)
    # the CGST half of every rate
    if pred["cgst"] and all(it["gst_rate"] for it in pred["line_items"]):
        bad = copy.deepcopy(pred)
        for it in bad["line_items"]:
            it["gst_rate"] /= 2
        got = findings(bad)
        assert {k: c["value"] for k, c in got.items()} == \
            {f"items.{i}.gst_rate": it["gst_rate"] for i, it in enumerate(pred["line_items"])}, (pid, got)
    # a letter dropped from a GSTIN: repaired from another reading, left alone without one
    g = pred["seller_gstin"]
    bad = pred | {"seller_gstin": g[:4] + g[5:]}
    got = findings(bad)
    assert got["seller_gstin"]["status"] == "repaired" and got["seller_gstin"]["value"] == g, (pid, got)
    blind = md.replace(g, bad["seller_gstin"])
    assert findings(bad, blind)["seller_gstin"]["status"] == "suspect", pid
    spelled = [{"strip": "page", "text": " ".join(g)}]
    assert findings(bad, blind, spelled)["seller_gstin"]["value"] == g, pid


def details() -> None:
    assert parse_gstins("GSTIN: 2 9 U Z X F G 0 3 5 9 H 1 Z W\n29LCTPN7107V1ZZ\nnone") == ["29UZXFG0359H1ZW", "29LCTPN7107V1ZZ"]
    assert fold("32TCDCl7583G1ZV") == "32TCDCI7583G1ZV" and fold("29GEC CA5737V2ZC") == "29GECCA5737V2ZC"
    # valid but unsure (inv_0190): flagged, cleared by a matching re-read, contradicted by a different valid one
    read, truth = "09RLRPD6016H2ZI", "09LRLPD6016H2ZI"
    assert is_valid_gstin(read) and is_valid_gstin(truth)
    rec = {"pred": {"seller_gstin": read}, "tokens": ['{"', "seller_gstin", '":', ' "', "09", "RLRPD6016H2ZI", '"}'],
           "logprobs": [0.0] * 5 + [-0.98, 0.0], "alternatives": {}}
    say = lambda s: [{"strip": "page", "text": " ".join(s)}]  # noqa: E731
    assert check_gstin(rec, "seller_gstin")["status"] == "suspect"
    assert check_gstin(rec, "seller_gstin", None, say(read))["status"] == "ok"
    assert check_gstin(rec, "seller_gstin", None, say(read.replace("6016H", "6O16H")))["status"] == "ok"  # O for 0
    assert truth in check_gstin(rec, "seller_gstin", None, say(truth))["why"]
    for name, gstin, status in [("Trimurti Surgicals, Indore", "23", "repaired"), ("Trimurti Surgicals, Indore", "27", "suspect"),
                                ("Rao Textiles, Pvt. Ltd.", "27", "ok"), ("Khanna, Mehta and Co", "07", "suspect"),
                                ("Delhi Traders", "07", "ok")]:
        assert check_name(name, gstin)["status"] == status, name


def main() -> None:
    n = 0
    details()
    for p in sorted((ROOT / "data/synth_clean/labels").glob("*.json")):
        label = json.loads(p.read_text(encoding="utf-8"))
        pred, md = perfect(label)
        flagged = [(s, k) for s, d in all_flags({"pred": pred}, md).items() for k, v in d.items() if v]
        assert not flagged, (p.stem, flagged)
        found = {k: c for k, c in check_page({"pred": pred}, md).items() if c["status"] != "ok"}
        assert not found, (p.stem, found)
        planted(label, pred, md)
        for field, signals in {"grand_total": ("totals", "amount_in_words", "two_prompts_disagree"),
                               "taxable_value": ("totals", "two_prompts_disagree"),
                               "seller_gstin": ("gstin_check", "two_prompts_disagree")}.items():
            bad = copy.deepcopy(pred)
            v = bad[field]
            bad[field] = v[:5] + ("X" if v[5] != "X" else "Y") + v[6:] if isinstance(v, str) else v + 10
            flags = all_flags({"pred": bad}, md)
            assert all(flags[s].get(field) for s in signals), (p.stem, field)
        n += 1
    assert is_valid_gstin("29GEC CA5737V2ZC") and not is_valid_gstin("29GECCA5737V2ZD")
    text = ['{"', "seller", '":', ' "', "29", "A", '",', ' "', "line_items", '":', ' [{"', "hsn", '":', ' "', "99", '"}]}']
    probs = token_probs({"tokens": text, "logprobs": [0.0] * 5 + [-1.0] + [0.0] * 8 + [-2.0, 0.0]})
    assert abs(probs["seller"]["min"] - 0.3679) < 1e-3 and abs(probs["items.0.hsn"]["min"] - 0.1353) < 1e-3, probs
    print(f"ok: {n} invoices, no false flags, all planted errors caught")


if __name__ == "__main__":
    main()
