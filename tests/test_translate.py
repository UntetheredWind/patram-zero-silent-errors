"""Every sentence the checks write on any saved page has a Hindi one, and so has every sentence of the demo page. No GPU.

    python tests/test_translate.py
"""
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from patram_trust.document import judge  # noqa: E402
from patram_trust.finish import finish  # noqa: E402
from patram_trust.planted import answer  # noqa: E402
from patram_trust.translate import FIELDS, REASONS, to_hindi, with_hindi  # noqa: E402
from test_document import RUNS, readings  # noqa: E402

SOURCES = [*RUNS.items(), ("day5/stress", "gst"), ("unread", "gst")]


def sentences(job) -> set[str]:
    folder, kind = job
    if folder == "unread":
        pages = [json.loads(x)["reading"] for x in open(ROOT / "outputs/day7/unread_invoices.jsonl", encoding="utf-8")]
    else:
        pages = list(readings(folder, kind).values())
    out = set()
    for r in pages:
        d = judge(r)
        out |= {d["why"], *d["paper"], *(o["text"] for o in d["odd"])} | {x["why"] for x in d["rows"]} | {x["field"] for x in d["rows"]}
        empty = finish({"bills": [{"name": "x", "reading": r, "settled": {x["key"]: x["read"] for x in d["rows"] if x["decision"] != "accept"}}]})["bills"][0]
        out |= {p["text"] for p in empty["problems"]}
    return out - {""}


def main() -> None:
    gaps = lambda s: set(re.findall(r"\{\d\*?\}", s))  # noqa: E731
    for english, hindi in REASONS:
        lost = gaps(english) - gaps(hindi)               # only where a GSTIN was read, and whose it is, may be left out
        assert gaps(hindi) <= gaps(english) and (not lost or "[{" in english or "'s GSTIN" in english), english
    with ProcessPoolExecutor(3) as pool:
        said = set().union(*pool.map(sentences, SOURCES))
    missing = sorted(s for s in said if to_hindi(s) is None)
    assert not missing, (len(missing), missing[:12])
    assert to_hindi("something new") is None and to_hindi("line 3, unit price") == "लाइन 3, दर"
    assert to_hindi('no sum confirms it. Asked for it alone, Patram says: "not read; total"').endswith('"not read; total"'), "what Patram said is never translated"

    x = json.loads((ROOT / "docs/demo/examples.json").read_text(encoding="utf-8"))
    a = answer({"reading": x[0]["reading"], "changes": []})
    assert a["after"]["hi"]["paper"] and all("hi" in r for r in a["after"]["rows"]) and with_hindi({"memory": {"text": "not read"}}) == {"memory": {"text": "not read"}}

    page = (ROOT / "docs/demo/index.html").read_text(encoding="utf-8")
    words = json.loads((ROOT / "docs/demo/hindi.json").read_text(encoding="utf-8"))
    used = {json.loads(f'"{s}"') for s in re.findall(r'\bT\("((?:[^"\\]|\\.)*)"', page)} | {re.sub(r"\s+", " ", s).strip() for s in re.findall(r"<[^>]*\bdata-t\b[^>]*>([^<]+)<", page)}
    used |= {s for e in x for s in (e["title"], e["note"])} | {json.loads(f'"{s}"') for block in re.findall(r"/\* words \*/ \{(.*?)\};", page) for s in re.findall(r': "((?:[^"\\]|\\.)*)"', block)}
    assert len(used) > 60 and not used - set(words), sorted(used - set(words))
    assert not set(words) - used, ("no longer used", sorted(set(words) - used))
    assert all(sorted(re.findall(r"\{\d\}", k)) == sorted(re.findall(r"\{\d\}", v)) for k, v in words.items()), "a gap is missing"
    print(f"{len(said)} different sentences on the saved pages, {len(used)} on the demo page, {len(FIELDS)} field names: all in Hindi\nok")


if __name__ == "__main__":
    main()
