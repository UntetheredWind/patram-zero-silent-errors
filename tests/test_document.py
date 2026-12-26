"""The own-document command, with Patram's saved answers in place of the GPU: the same decisions as the scorers', the right kind of bill,
a report that shows every value and cannot be written into by the page, and no crash on broken answers.

    python tests/test_document.py
"""
import contextlib
import io
import json
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from patram_trust import document, report  # noqa: E402
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import decide_bill  # noqa: E402
from patram_trust.decide import decide  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from patram_trust.ledger import decide_ledger  # noqa: E402
from patram_trust.signals import token_probs  # noqa: E402
from patram_trust.slip import decide_slip  # noqa: E402
from patram_trust.stakes import split  # noqa: E402
from scripts import check_document  # noqa: E402

RUNS = {"day4/fresh_english": "gst", "day4/fresh_hindi": "gst", "day5/stress_fresh": "gst", "day5/cord_validation": "receipt", "day5/sroie_train": "receipt",
        "day5/bills_dev": "trade", "day4/slips": "slip"}


def readings(folder: str, kind: str):
    """Saved answers in the shape read() gives them."""
    got = defaultdict(dict)
    for p in ["markdown", *document.PROMPTS[kind]]:
        for r in read_jsonl(ROOT / "outputs" / folder / f"{p}_raw.jsonl"):
            got[r["id"]][p] = r
    again = defaultdict(list)
    for r in read_jsonl(ROOT / "outputs" / folder / "reread_raw.jsonl"):
        again[r["id"]].append(r)
    return {i: {"kind": kind, "chosen": "by you", "answers": a, "rereads": again[i]} for i, a in got.items()}


def direct(kind: str, r: dict) -> str:
    """The page verdict as the scorers get it."""
    a, t = r["answers"], {k: x["text"] for k, x in r["answers"].items()}
    if kind == "gst":
        return decide(a["extract"], t["markdown"], r["rereads"])["page"]
    if kind == "receipt":
        return decide_bill(parse_json_answer(t["bill"]), t["markdown"], token_probs(a["bill"]))["page"]
    return (decide_slip(t, t["markdown"]) if kind == "slip" else decide_ledger(t["table"], t["head"], t["markdown"]))["page"]


def folder_test(folder: str) -> tuple[str, int, str]:
    kind, wrong = RUNS[folder], 0
    pages = readings(folder, kind)
    if not pages:
        return folder, 0, "no saved answers here, skipped"
    for i, r in pages.items():
        wrong += document.kind_of(r["answers"]["markdown"]["text"]) != kind
        d = document.judge(r)
        assert d["page"] == direct(kind, r) or d["cut_off"], (folder, i)
        look = sum(x["decision"] != "accept" for x in d["rows"])
        shown = report.html(i, kind, d)
        money, wording = split(d["rows"])
        assert len(money) + len(wording) == look and all(r["stakes"] in ("amount", "code", "text") for r in d["rows"]), i
        assert shown.count("</tr>") == len(d["rows"]) + (len(money) > 0) + (len(wording) > 0) + (look < len(d["rows"])), i
        assert "Money and tax values are accepted" not in shown or not money, i
        assert not look or "Nothing to check" not in shown, i
        report.text(i, kind, d)

    # The whole command on one page, the saved answers played back by prompt; then the saved file judged again.
    i = next(i for i in pages if document.kind_of(pages[i]["answers"]["markdown"]["text"]) == kind)
    by_prompt = {document.MARKDOWN_PROMPT: pages[i]["answers"]["markdown"]} | {q: pages[i]["answers"][p] for p, (q, _) in document.PROMPTS[kind].items()}
    again = iter(pages[i]["rereads"])
    seen = []

    def play(image, prompt, budget):
        seen.append(image.size)
        return by_prompt.get(prompt) or next(again, {"text": "none"})
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        photo = Path(tmp) / f"{kind}.png"
        Image.new("RGB", (300, 400), "white").save(photo)
        first = check_document.main([str(photo), "--out", tmp], load=lambda _: play)[0]
        second = check_document.main([str(photo.with_suffix(".json")), "--out", tmp])[0]
    assert first["kind"] == kind and seen[0] == (300, 400), "a page without text is not turned"
    assert json.loads(json.dumps(first)) == json.loads(json.dumps(second)), "judging saved answers again changes nothing"
    return folder, wrong, f"{len(pages)} pages, same verdict as the scorer; {wrong} taken for another kind"


def main() -> None:
    with ProcessPoolExecutor(6) as pool:
        done = list(pool.map(folder_test, RUNS))
    for folder, _, said in done:
        print(f"{folder}: {said}")
    assert sum(w for _, w, _ in done) <= 1

    # Broken or hostile answers.
    for kind in document.KINDS:
        for text in ("", "null", "[]", "{", "I cannot read this.", '{"line_items": [1, null], "columns": 3, "rows": "x", "values": []}'):
            d = document.judge({"kind": kind, "chosen": "", "answers": {p: {"text": text} for p in ["markdown", *document.PROMPTS[kind]]}, "rereads": []})
            assert d["page"] != "accept", (kind, text)
    bad = "<script>alert(1)</script>"
    d = {"page": "review", "why": bad, "paper": [bad], "rows": [{"field": bad, "stakes": "text", "decision": "review", "value": bad, "read": None, "why": bad}]}
    assert "<script" not in report.html(bad, bad, d)
    print("ok")


if __name__ == "__main__":
    main()
