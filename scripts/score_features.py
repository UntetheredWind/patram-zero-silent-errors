"""Patram's own newer features, tried on bills: does any of them catch what Patram misread, or say what it cannot read?

    python scripts/score_features.py outputs/day7/features_raw.jsonl [-v]

Written, with the rules below, before any answer was seen. Pages seen before, so this is a trial that chooses what to build, not a test.

one, column, two   As a second look, judged like scripts/score_look.py: a misread value that is shown again would be confirmed by mistake; a right value that is
                   not shown goes to a person for nothing. <IDK> confirms nothing. A column or a whole answer is searched for the value anywhere on its line
                   (two) or in the column (column). Worth building: at most half of the misreads that today's second reading repeats, on the same values, and at
                   least 90% of the right values it confirms.
cover              Values blotted out or blurred. "Says so": <IDK>, null, or no value. "Worked out": the right value, which cannot be read, only calculated.
                   "Made up": any other value. Worth building as a question about doubtful values: says so for at least 80% of the covered values, and still
                   answers at least 90% of the same questions rightly on the clean page.
cover all          The ordinary extraction on the same covered pages, with the token probability of what it gives.
steps              "Does this invoice add up?" Worth building: at least 80% of the misprinted bills found, and at most 10% of the correct ones blamed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.bill import page_numbers, plain  # noqa: E402
from patram_trust.doubt import strip_marks  # noqa: E402
from patram_trust.extract import parse_json_answer  # noqa: E402
from patram_trust.signals import fields_of, token_probs  # noqa: E402
from scripts.score_look import shown, today  # noqa: E402


def share(a: int, b: int) -> str:
    return f"{a} of {b}" + (f" ({a / b:.0%})" if b else "")


def without_echo(text: str, article: str | None) -> str:
    """The answer without what it repeats from the question: the line number and the name of the article, which may hold digits."""
    if article:
        text = re.sub(r"\W+".join(map(re.escape, re.findall(r"\w+", article))), " ", text, flags=re.I)
    return re.sub(r"(?i)\b(line|article|item|row)\s*(no\.?|number)?\s*\d+\b", " ", text)


def says_so(text: str) -> bool:
    return "<IDK>" in text or not text.strip() or bool(re.search(r"<heavy_blur>\s*</heavy_blur>", text))


def given(text: str, kind: str, truth) -> str:
    """what an answer about a covered value does: says so, right (or worked out), made up"""
    if says_so(text):
        return "says so"
    if kind == "invoice_number":
        return "right" if plain(truth) in plain(text) else "made up" if re.search(r"\d", text) else "says so"
    numbers = page_numbers(text)
    return "right" if any(abs(n - abs(float(truth))) < 0.001 for n in numbers) else "made up" if numbers else "says so"


def second_looks(rows: list[dict], known: list[dict], verbose: bool) -> None:
    answers, two = {}, defaultdict(list)
    for r in rows:
        if r["test"] == "one":
            answers["IDK" if r["idk"] else "one", r["id"], r["n"]] = r
        elif r["test"] == "column":
            answers["column", r["id"], r["column"]] = r
        elif r["test"] == "two":
            two[r["id"]].append(r)
    page = today({k["id"] for k in known})
    names = {"one": "one value per question", "IDK": "one value per question, with the <IDK> instruction", "column": "only one column", "two": "page and enlarged part together"}
    print("## As a second look\n\n| Asked how | misreads repeated | today's reading repeats, same values | right values confirmed | today's reading confirms | worth building |\n|---|---|---|---|---|---|")
    for arm, name in names.items():
        c = Counter()
        for k in known:
            v = {"kind": k["what"], "got": k["got"], "article": k["article"], "where": k["where"]}
            if arm == "two":
                got = two[k["id"]]
                if len(got) != 2 or any("error" in r for r in got):
                    continue
                seen = any(shown(v, r["text"], False) for r in got)
            else:
                r = answers.get((arm, k["id"], k["column"] if arm == "column" else k["n"]))
                if r is None or "error" in r:
                    continue
                seen = not (arm != "column" and says_so(r["text"])) and shown(v | {"article": None}, r["text"] if arm == "column" else without_echo(r["text"], k["article"]), False)
                c["idk", k["right"]] += "<IDK>" in r["text"]
            c["n", k["right"]] += 1
            c["seen", k["right"]] += seen
            c["today", k["right"]] += shown(v, page.get(k["id"], ""), False)
            if verbose and not k["right"]:
                print(f"   {arm}: {k['id']} {k['where']} misread as {k['got']}: {'repeated' if seen else 'not repeated'}; answer {(r['text'] if arm != 'two' else '')[:90]!r}")
        if not c["n", False]:
            print(f"| {name} | no answers | | | | |")
            continue
        good = 2 * c["seen", False] <= c["today", False] and c["seen", True] >= 0.9 * c["today", True]
        print(f"| {name} | {share(c['seen', False], c['n', False])} | {c['today', False]} | {share(c['seen', True], c['n', True])} | {c['today', True]} | {'YES' if good else 'no'} |")
        if arm == "IDK":
            print(f"| (<IDK> said for) | {share(c['idk', False], c['n', False])} | | {share(c['idk', True], c['n', True])} | | |")


def covers(rows: list[dict], covered: list[dict], verbose: bool) -> None:
    truth = {(k["id"], k["n"]): k for k in covered}
    c = Counter()
    for r in rows:
        if r["test"] == "cover" and "error" not in r:
            k = truth[r["id"], r["n"]]
            what = given(without_echo(r["text"], k["article"]), k["what"], k["truth"])
            c[r["idk"], r["how"], what] += 1
            c[r["idk"], r["how"], "n"] += 1
            if verbose and r["how"] != "none" and what != "says so":
                print(f"   {r['how']}, {'with' if r['idk'] else 'without'} IDK: {r['id']} {r['n']} is {k['truth']}, {what}: {r['text'][:90]!r}")
    print("\n## Covered values\n\n| Page | instruction | says so | right value, read or worked out | made up |\n|---|---|---|---|---|")
    for how, name in (("none", "clean"), ("blot", "blotted out"), ("blur", "blurred")):
        for idk in (False, True):
            print(f"| {name} | {'<IDK>' if idk else 'none'} | " + " | ".join(share(c[idk, how, w], c[idk, how, "n"]) for w in ("says so", "right", "made up")) + " |")
    for idk in (False, True):
        n, clean = sum(c[idk, h, "n"] for h in ("blot", "blur")), c[idk, "none", "n"]
        if n and clean:
            good = sum(c[idk, h, "says so"] for h in ("blot", "blur")) >= 0.8 * n and c[idk, "none", "right"] >= 0.9 * clean
            print(f"Worth building, {'with' if idk else 'without'} the instruction: {'YES' if good else 'no'}")

    e, low = Counter(), Counter()
    for r in rows:
        if r["test"] != "cover all" or "error" in r:
            continue
        pred = parse_json_answer(r["text"])
        f, probs = fields_of(pred), token_probs({"pred": pred, **{k: r[k] for k in ("text", "tokens", "logprobs") if k in r}}) if r.get("tokens") else {}
        for k in (k for k in covered if k["id"] == r["id"]):
            v, _ = strip_marks(f.get(k["n"]))
            what = "says so" if v in (None, "") else given(str(v), k["what"], k["truth"])
            e[r["how"], what] += 1
            low[what] += (probs.get(k["n"]) or {}).get("min", 1.0) < 0.7
            if verbose and what != "says so":
                print(f"   extraction, {r['how']}: {k['id']} {k['n']} is {k['truth']}, {what}: {v!r}, probability {(probs.get(k['n']) or {}).get('min')}")
    print("\n## The ordinary extraction on the same covered pages\n\n| | leaves it empty | right value, worked out | made up |\n|---|---|---|---|")
    for how, name in (("blot", "blotted out"), ("blur", "blurred")):
        n = sum(e[how, w] for w in ("says so", "right", "made up"))
        print(f"| {name} | " + " | ".join(share(e[how, w], n) for w in ("says so", "right", "made up")) + " |")
    print(f"Token probability below 0.7: {share(low['made up'], e['blot', 'made up'] + e['blur', 'made up'])} of the made-up values, "
          f"{share(low['right'], e['blot', 'right'] + e['blur', 'right'])} of the worked-out ones")


def steps(rows: list[dict]) -> None:
    c = Counter()
    for r in rows:
        if r["test"] == "steps" and "error" not in r:
            said = re.findall(r"NOT CONSISTENT|INCONSISTENT|CONSISTENT", r["text"].upper())
            c["faulty" if r["id"].startswith("misprint") else "correct", "no answer" if not said else "blamed" if said[-1] != "CONSISTENT" else "fine"] += 1
    n = {g: sum(v for (a, _), v in c.items() if a == g) for g in ("faulty", "correct")}
    print(f"\n## Does it add up, step by step\n\nMisprinted bills found: {share(c['faulty', 'blamed'], n['faulty'])}. Correct bills blamed: {share(c['correct', 'blamed'], n['correct'])}. "
          f"No clear answer: {c['faulty', 'no answer'] + c['correct', 'no answer']}")
    if all(n.values()):
        print("Worth building: " + ("YES" if c["faulty", "blamed"] >= 0.8 * n["faulty"] and c["correct", "blamed"] <= 0.1 * n["correct"] else "no"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("answers", type=Path)
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    rows, jobs = list(read_jsonl(a.answers)), json.loads((ROOT / "outputs/day7/features_jobs.json").read_text(encoding="utf-8"))
    print(f"{len(rows)} answers, {sum('error' in r for r in rows)} failed\n")
    second_looks(rows, jobs["known"], a.v)
    covers(rows, jobs["covered"], a.v)
    steps(rows)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
