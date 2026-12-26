"""The reading scorer finds everything in a perfect text and notices one changed digit. CPU, seconds."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from scripts.score_reading import fold, found_in, printed_values, score_fields  # noqa: E402

if __name__ == "__main__":
    total, missed, n, caught, bad = 0, [], 0, 0, 0
    for r in read_jsonl(ROOT / "data/reading_test/labels.jsonl"):
        want = list(printed_values(r))
        hit = found_in(r["ocr_text"], want)
        total += len(want)
        missed += [(r["id"], k, v) for k, _, v in want if not hit[k]]
        for k, kd, v in want:
            if kd == "amounts" and r["ocr_text"].count(v) == 1:
                d = max(i for i, c in enumerate(v) if c.isdigit() and c not in "0०")
                n += 1
                caught += not found_in(r["ocr_text"].replace(v, v[:d] + ("3" if fold(v[d]) == "7" else "7") + v[d + 1:]), want)[k]
        if r["doc_type"] == "tax_invoice":
            t = json.loads(r["labels"])
            p = {**t, "buyer_name": t["bill_to_name"], "buyer_gstin": t["bill_to_gstin"], "taxable_value": t["taxable_total"],
                 "line_items": [{**x, "unit_price": x["rate"]} for x in t["line_items"]]}
            bad += sum(v != "right" for _, v, _, _ in score_fields(p, r))
    print(f"perfect text: {total - len(missed)} of {total} found; changed digit noticed {caught} of {n}; perfect fields not right: {bad}")
    for m in missed:
        print("  missed", m)
    assert not missed and caught == n and not bad
