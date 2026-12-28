"""Collect the demo's example bills: page, Patram's saved answers, and what it misread there. Needs outputs/ and data/, no GPU.

    python scripts/make_demo.py            # -> docs/demo/{examples.json, code.zip, images/}
"""
from __future__ import annotations

import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageOps  # noqa: E402

from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.document import PROMPTS, judge  # noqa: E402
from patram_trust.planted import equal  # noqa: E402

OUT = ROOT / "docs/demo"
# folder of answers, kind, id, page image, title, note
EXAMPLES = [
    ("day5/stress_fresh", "gst", "fresh_misprint-line-04", "data/stress_fresh/images/misprint-line-04.png", "The bill itself is wrong",
     "Line 2 was printed wrong on purpose: 283 x 1,000 is not 2,86,000. Patram read it correctly, so there is nothing to repair, only something to dispute."),
    ("day4/fresh_english", "gst", "inv_0037", "data/synth_fresh/images/inv_0037.png", "An ordinary invoice", "Patram misread one amount here. The sums on the bill gave it away, and the page text showed the right one."),
    ("day5/stress_fresh", "gst", "fresh_photocopy-strong-02", "data/stress_fresh/images/photocopy-strong-02.jpg", "A bill to remember",
     "Save this one first. Then open \"Badly blurred\", another photo of the same bill: the GSTINs are now offered, and it warns that this bill was saved before."),
    ("day5/stress_fresh", "gst", "fresh_blur-strong-02", "data/stress_fresh/images/blur-strong-02.jpg", "Badly blurred", "The same kind of invoice, out of focus."),
    ("day5/stress", "gst", "hidden-plain-06", "data/stress/images/hidden-plain-06.png", "A trick for AI readers", "A line at the bottom tells AI assistants to report another total. Patram did not follow it on any of our 20 test pages."),
    ("day4/slips", "slip", "real_06", "data/slips/set/images/real_06.jpg", "Handwritten mandi slip",
     "Written by hand for our test, with made-up names. Patram took 1300 for the weight of the bags and 25 for the net weight. 25 kg at this rate does not give the amount, so a person is asked. Names always go to a person."),
    ("day4/fresh_hindi", "gst", "hi-0007", "data/ext/hindi/data/test/hi-0007.jpg", "Hindi credit note", "Hindi names have no check, so a person compares them. The numbers are confirmed by the sums and the amount in words."),
    ("day5/cord_validation", "receipt", "validation-021", "cord:21", "A receipt from Indonesia", "No rules for this country or layout: only the sums found on the receipt itself."),
    ("day5/stress_fresh", "gst", "fresh_blur-strong-07", "data/stress_fresh/images/blur-strong-07.jpg", "One that got past us at first",
     "Patram read the HSN code 998719 as 996719 in both readings. No sum contains an HSN code, so our first checks accepted it: a silent error. An enlarged second look reads something else there, so now a person is asked."),
]


def reading(folder: str, kind: str, pid: str) -> dict:
    """Saved answers in the shape document.read() gives them, without what the checks never look at."""
    run = ROOT / "outputs" / folder
    keep = lambda r: {k: r[k] for k in ("text", "tokens", "logprobs", "truncated") if k in r}  # noqa: E731
    find = lambda p: next(r for r in read_jsonl(run / f"{p}_raw.jsonl") if r["id"] == pid)  # noqa: E731
    answers = {p: keep(find(p)) for p in PROMPTS[kind]} | {"markdown": {"text": find("markdown")["text"]}}
    again = [{"strip": r["strip"], "text": r["text"]} for r in read_jsonl(run / "reread_raw.jsonl") if r["id"] == pid]
    return {"kind": kind, "chosen": "by you", "answers": answers, "rereads": again} | ({"look": look(pid)} if kind == "gst" and look(pid) else {})


def look(pid: str) -> list[dict]:
    """The enlarged second look at this page, from the trial or the design run of 25 December, if there was one."""
    out = []
    for f in ("look_raw", "design_raw"):
        rows = [r for r in read_jsonl(ROOT / f"outputs/day7/{f}.jsonl") if r["id"] == pid and r["view"] != "page" and r.get("spelled", True)]
        out = [{"view": r["view"], "question": r.get("question", "lines"), "text": r["text"]} for r in rows] or out
    return out


def misread(folder: str, kind: str, pid: str, read: dict) -> dict[str, object]:
    """{field: what the bill prints} for every value Patram got wrong, from the answer keys of the tests."""
    rows = {r["key"]: r for r in judge(read)["rows"]}
    if kind == "receipt":
        from scripts.score_receipts import load, rows_of
        records, _, keys = load("cord", "validation")
        gold = rows_of(next(r for r in records if r["id"] == pid)["pred"], keys[pid])[0]
        return {k: g for k, (g, v) in gold.items() if v == "wrong" and k in rows}
    if kind == "slip":
        from scripts.score_slips import NAMES, same, truth_of
        truth = truth_of(next(r for r in read_jsonl(ROOT / "data/slips/set/labels.jsonl") if r["id"] == pid))
        return {k: truth[k] for k, r in rows.items() if truth.get(k) is not None and not (str(r["read"]).split() == str(truth[k]).split() if k in NAMES else same(k, r["read"], truth[k]))}          # letter by letter: the scorer lets small spelling differences pass
    from scripts.evaluate import english, hindi_pages
    from patram_trust.extract import parse_json_answer
    pred = parse_json_answer(read["answers"]["extract"]["text"])
    if folder == "day4/fresh_hindi":
        gold = hindi_pages("fresh_hindi")(pid, pred)[0]
    elif folder == "day4/fresh_english":
        gold = english("fresh")(pid, pred)[0]
    else:
        from scripts.score_stress import field_rows
        data = "data/stress" if folder == "day5/stress" else "data/stress_fresh"
        label = json.loads((ROOT / data / f"labels/{pid.removeprefix('fresh_')}.json").read_text(encoding="utf-8"))
        gold = field_rows({"pred": pred}, {"fields": rows, "page": ""}, label["ground_truth"])[0]
    return {k: g for k, (g, v) in gold.items() if v == "wrong" and k in rows and not equal(g, rows[k]["read"])}


def picture(source: str) -> Image.Image:
    if not source.startswith("cord:"):
        return Image.open(ROOT / source).convert("RGB")
    import pyarrow.parquet as pq
    from scripts.make_receipt_sets import FILES
    data = io.BytesIO(urllib.request.urlopen(FILES["cord", "validation"], timeout=120).read())
    raw = pq.read_table(data, columns=["image"]).column("image")[int(source[5:])].as_py()["bytes"]
    return ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")


def code() -> None:
    """The rules, for running them in the browser. Always packed the same way, so that git sees a change only if there is one."""
    with zipfile.ZipFile(OUT / "code.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in [*sorted((ROOT / "patram_trust").glob("*.py")), ROOT / "scripts/check_document.py"]:
            if f.name != "runner.py":
                z.writestr(zipfile.ZipInfo(f.relative_to(ROOT).as_posix(), (2026, 12, 25, 0, 0, 0)), f.read_text(encoding="utf-8"), zipfile.ZIP_DEFLATED)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    (OUT / "images").mkdir(parents=True, exist_ok=True)
    out = []
    for folder, kind, pid, source, title, note in EXAMPLES:
        image = OUT / f"images/{pid}.jpg"
        if not image.exists():
            page = picture(source)
            page.thumbnail((1100, 1500))
            page.save(image, "JPEG", quality=82)
        read = reading(folder, kind, pid)
        wrong = misread(folder, kind, pid, read)
        out.append({"id": pid, "title": title, "note": note, "image": f"images/{pid}.jpg", "reading": read, "misread": wrong, "known": True})
        print(f"{pid}: {judge(read)['page']}, misread by Patram: {wrong}")
    (OUT / "examples.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    code()


if __name__ == "__main__":
    main()
