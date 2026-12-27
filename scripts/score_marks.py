"""A paper that is no bill: twenty made-up mark sheets, read by Patram, decided by sums nobody told the program about.

    python scripts/score_marks.py          # scores the saved answers; no key, no GPU
    python scripts/score_marks.py --ask    # first reads the 20 pages through BharatGen's API (needs PATRAM_API_KEY; three questions a page)
    python scripts/score_marks.py -v       # also lists every misread and every value accepted wrong

The pages come from scripts/make_mark_sheets.py; every board, school and pupil on them is invented. Three questions a page:

    the page as Markdown                       the first reading
    everything on it as JSON, the table by rows  the second reading
    name, roll number, percentage and result     asked for by name

WRITTEN BEFORE ANY ANSWER WAS SEEN (27 December 2026), with the rules of patram_trust/sheet.py as they stand in results/rules/day11:

    The aim is the bills' aim: no wrong value accepted. Counted is every number of the table, every total, the percentage, the result, the name and the roll
    number; a value the rules accept that is not on the sheet at that place counts as wrong. Beside it: how much a person still has to look at, what Patram
    alone would have got wrong, and what "accept what two readings agree on" would have let through. Four sheets print a mistake of their own: how many are
    named, and how many of the sixteen right sheets are blamed.
    The layouts are ours and the rules were written for tables like them, so this says whether the idea carries over to another paper, not how it would do
    on the mark sheets of a real board. Nothing was tuned on Patram's answers: there were none.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FROZEN = ROOT / "results/rules/day11"
import patram_trust  # noqa: E402

if (FROZEN / "sheet.py").exists():
    patram_trust.__path__.insert(0, str(FROZEN))          # the rules as they were before the first page was read
from patram_trust import sheet  # noqa: E402
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import number, plain  # noqa: E402
from patram_trust.extract import MARKDOWN_PROMPT, parse_json_answer  # noqa: E402

SET, RUN = ROOT / "data/mark_sheets", ROOT / "outputs/day11"
PROMPTS = {
    "marks_markdown": (MARKDOWN_PROMPT, 2500),
    "marks_json": ("Extract everything on this document as JSON. Give the table as a list with one object per row, and use the column headings as printed for its keys.", 2500),
    "marks_asked": ('Extract the following fields from this mark sheet. Return only a JSON object with exactly these keys:\n'
                    '{"student_name": "string", "roll_number": "string", "percentage": "number", "result": "string, as printed"}\n'
                    "Use null for a field that is not on the page; if you cannot read a value reliably, use null.", 300),
}
KINDS = {"cell": "marks in the table", "total": "totals", "percentage": "percentage", "result": "result", "roll": "roll number", "name": "name"}


def ask_all() -> None:
    from PIL import Image

    from patram_trust import api
    secret = api.key()
    if not secret:
        raise SystemExit("No key: put PATRAM_API_KEY=... into .env")
    RUN.mkdir(parents=True, exist_ok=True)
    ask = api.reader(secret)
    for name, (prompt, budget) in PROMPTS.items():
        done = {r["id"] for r in read_jsonl(RUN / f"{name}_raw.jsonl")} if (RUN / f"{name}_raw.jsonl").exists() else set()
        with (RUN / f"{name}_raw.jsonl").open("a", encoding="utf-8") as out:
            for row in read_jsonl(SET / "manifest.jsonl"):
                if row["id"] not in done:
                    out.write(json.dumps({"id": row["id"], "prompt": prompt} | ask(Image.open(SET / row["image"]), prompt, budget), ensure_ascii=False) + "\n")
                    out.flush()
        print(f"  {name}: read", flush=True)
    print(f"{ask.state['calls']} calls to the API")


def verdict(v) -> str | None:
    return "fail" if sheet.FAIL.search(str(v or "")) else "pass" if sheet.PASS.search(str(v or "")) else None


def alike(a: str, b: str, least: float) -> bool:
    a, b = plain(a), plain(b)
    return bool(a and b) and (a == b or SequenceMatcher(None, a, b).ratio() >= least)


def truth_of(s: dict) -> dict:
    """{(kind, subject, column): the value printed}."""
    t = {("cell", r["subject"], c): float(v) for r in s["rows"] for c, v in r["cells"].items()} | {("total", None, c): float(v) for c, v in s["total_row"].items()}
    return t | {("percentage", None, None): float(s["percentage"]), ("result", None, None): verdict(s["result"]), ("roll", None, None): plain(s["roll"]), ("name", None, None): plain(s["student"])}


def place(v: dict, s: dict) -> tuple | None:
    """Where on the sheet a value the rules speak about stands; None if nowhere."""
    if v["where"] not in ("cell", "total"):
        return v["where"], None, None
    col = next((c for c in s["columns"] if alike(c, v["column"], 0.8)), None)
    if v["where"] == "total":
        return ("total", None, col) if col else None
    row = [r["subject"] for r in s["rows"] if plain(r["subject"]) and plain(r["subject"]) in plain(v["row"]) or alike(r["subject"], v["row"], 0.75)]
    row = [x for x in row if plain(x) == plain(v["row"])] or sorted(row, key=len)[-1:]          # "Science" is also in "Social Science"
    return ("cell", row[0], col) if row and col else None


def as_read(v: dict):
    w = v["where"]
    return number(v["read"]) if w in ("cell", "total", "percentage") else verdict(v["read"]) if w == "result" else plain(v["read"])


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if "--ask" in argv:
        ask_all()
    if not (RUN / "marks_markdown_raw.jsonl").exists():
        print("Mark sheets: not read yet (python scripts/score_marks.py --ask)")
        return
    got = {name: {r["id"]: r["text"] for r in read_jsonl(RUN / f"{name}_raw.jsonl")} for name in PROMPTS}
    c, notes, named, blamed = Counter(), [], [], []
    sheets = list(read_jsonl(SET / "labels.jsonl"))
    for s in sheets:
        i = s["id"]
        d = sheet.decide(got["marks_markdown"].get(i), sheet.load(got["marks_json"].get(i)), parse_json_answer(got["marks_asked"].get(i, "")) or {})
        truth, seen = truth_of(s), set()
        for v in d["values"]:
            at = place(v, s)
            right = at in truth and at not in seen and as_read(v) == truth[at]
            if at in truth:
                seen.add(at)
            kind = v["where"]
            c[kind, "read right" if right else "read wrong"] += at in truth
            c[kind, "twice", right] += v["twice"]
            c[kind, v["decision"], right] += 1
            if not right:
                notes.append(f"{i} ({s['template']}, {s['condition']}) {KINDS[kind]} {v['row'] or ''} {v['column'] or ''}: read {v['read']!r}, printed {truth.get(at, 'nowhere')!r}: "
                             + ("ACCEPTED" if v["decision"] == "accept" else f"to a person, {v['why']}") + (", and both readings say so" if v["twice"] else ""))
        for at in truth:
            c[at[0], "on the sheets"] += 1
            c[at[0], "not read"] += at not in seen
            if at not in seen:
                notes.append(f"{i} ({s['template']}, {s['condition']}) {KINDS[at[0]]} {at[1] or ''} {at[2] or ''}: not read")
        (named if s["misprint"] else blamed).append((i, d["paper"], (s["misprint"] or {}).get("says")))
    kinds = list(KINDS)

    def n(*key) -> int:
        return sum(c[k, *key] for k in kinds)
    total = n("on the sheets")
    print(f"A paper that is no bill: {len(sheets)} made-up mark sheets, {total} values (sums nobody told the program about; rules frozen before the first page was read)\n")
    print("| | values | accepted | wrong among the accepted | to a person |\n|---|---|---|---|---|")
    print(f"| Patram alone, the first reading | {total} | {n('read right') + n('read wrong')} | **{n('read wrong')}**, and {n('not read')} not read at all | 0 |")
    print(f"| Accept what two readings agree on | {total} | {n('twice', True) + n('twice', False)} | **{n('twice', False)}** | {total - n('twice', True) - n('twice', False)} |")
    print(f"| The sums of the page, and the second reading | {total} | {n('accept', True) + n('accept', False)} | **{n('accept', False)}** | {total - n('accept', True) - n('accept', False)} |")
    print("\n| | on the sheets | misread or not read by Patram alone | accepted by the sums | wrong among them |\n|---|---|---|---|---|")
    for k in kinds:
        print(f"| {KINDS[k]} | {c[k, 'on the sheets']} | {c[k, 'read wrong'] + c[k, 'not read']} | {c[k, 'accept', True] + c[k, 'accept', False]} | {c[k, 'accept', False]} |")
    hit = [x for x in named if x[1]]
    print(f"\nThe paper's own mistakes: {len(hit)} of {len(named)} named; of {len(blamed)} sheets without one, {sum(bool(x[1]) for x in blamed)} blamed.")
    same = hashlib.sha256((FROZEN / "sheet.py").read_bytes()).hexdigest() == hashlib.sha256((ROOT / "patram_trust/sheet.py").read_bytes()).hexdigest() if (FROZEN / "sheet.py").exists() else None
    print("Rules: " + ("results/rules/day11/sheet.py, frozen before the pages were read; today's patram_trust/sheet.py is the same file." if same else
                       "results/rules/day11/sheet.py, frozen before the pages were read; today's patram_trust/sheet.py has changed since." if same is False else "NOT FROZEN."))
    if "-v" in argv:
        print("\n".join(notes))
        for i, paper, says in named + blamed:
            if paper or says:
                print(f"{i}: planted: {says or 'nothing'}; said: {paper or 'nothing'}")


if __name__ == "__main__":
    main()
