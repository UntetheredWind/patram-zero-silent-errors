"""Does Patram know when it is unsure? Its own marks, stated confidence and conflict answers against the truth.

    python scripts/score_doubt.py              # tables; needs outputs/day5/doubt and outputs/day5/stress

Two questions per signal: of the values Patram got wrong, how many does it doubt; of those it got right, how many does it
doubt for nothing. Only values Patram gave are counted, not fields it left empty. "Same answer" judges a signal on the value given with it. "First answer" is the use that matters to us:
the doubt is laid over Patram's ordinary JSON answer of the same page.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.doubt import ABSENT, PROMPTS, conflict, marks, sure, table  # noqa: E402
from patram_trust.score import judge  # noqa: E402
from patram_trust.signals import fields_of, token_probs  # noqa: E402

RUN, FIRST = ROOT / "outputs/day5/doubt", ROOT / "outputs/day5/stress"


def key_of(note: str) -> str:
    """'Place of Supply (too blurred to read)' -> place_of_supply"""
    return re.sub(r"[\W_]+", "_", str(note).split("(")[0].strip().lower())


def marks_of(text: str) -> dict[str, dict]:
    """doubt.marks, in Patram's favour: also doubts written as a sentence, and answers cut off after the values."""
    whole = re.search(r'"values"\s*:\s*(\{[^{}]*\})', text)
    notes = re.search(r'"unclear"\s*:\s*\[(.*)', text, re.S)
    out = marks(text) or (marks('{"values": ' + whole.group(1) + ', "unclear": []}') if whole else {})
    said = {key_of(n) for n in re.findall(r'"([^"]+)"', notes.group(1))} if notes else set()
    return {k: {**r, "doubt": r["doubt"] or k in said} for k, r in out.items()}


def conflict_of(text: str) -> bool | None:
    """doubt.conflict, also for answers cut off after the verdict, which comes first."""
    m = re.search(r'"consistent"\s*:\s*(true|false)', text)
    return conflict(text) if not m else m.group(1) == "false"


def labels() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "data/stress/labels").glob("*.json")}


def verdict(field: str, got, gold) -> str:
    """right | wrong | blank; a value where nothing is printed is wrong."""
    if gold is None:
        return "right" if got in (None, "", "null") or judge(field, got, None) == "correct" else "wrong"
    return {"correct": "right", "missing": "blank"}.get(judge(field, got, gold), "wrong")


def rows(lab: dict, answers: dict[str, str], first: dict | None) -> list[dict]:
    """One row per value and signal: {signal, field, own: verdict of its own value, doubt, first: verdict of the first answer}"""
    gold, out = lab["ground_truth"], []
    truth = fields_of(gold)
    base = fields_of((first or {}).get("pred")) if first else {}
    probs = token_probs(first) if first and first.get("tokens") else {}

    def add(signal, k, got, doubt):
        kind = k.split(".")[-1]
        out.append({"signal": signal, "field": k, "own": verdict(kind, got, truth.get(k)), "doubt": doubt, "given": got not in (None, "", "null"),
                    "first": verdict(kind, base[k], truth.get(k)) if k in base else None})
    for signal, read in (("marks", marks_of), ("sure", sure)):
        for k, r in read(answers.get(signal, "")).items():
            if k != ABSENT:
                add(signal, k, r["value"], r["doubt"])
    lines = table(answers.get("table", ""))
    if len(lines) == len(gold["line_items"]):          # rows are matched by position, so only if none is missing
        for i, line in enumerate(lines):
            for f, r in line.items():
                add("table", f"items.{i}.{f}", r["value"], r["doubt"])
    for k, v in base.items():                          # for comparison: the token probability we already use
        if v is not None and k in truth:
            add("token probability below 0.7", k, v, probs.get(k, {}).get("min", 1.0) < 0.7)
    return out


def table_of(found: list[dict], key: str) -> str:
    out = []
    for signal in dict.fromkeys(r["signal"] for r in found):
        c = Counter((r[key], r["doubt"]) for r in found if r["signal"] == signal and r[key] and r["given"])
        wrong, right = c["wrong", True] + c["wrong", False], c["right", True] + c["right", False]
        out.append(f"| {signal} | {c['wrong', True]} of {wrong} | {c['right', True]} of {right} |")
    return "\n".join(["| Signal | wrong values it doubts | right values it doubts |", "|---|---|---|", *out])


def main() -> None:
    if not (RUN / "marks_raw.jsonl").exists():
        print("\nDoes Patram know when it is unsure? Not read yet")
        return
    keys, answers = labels(), defaultdict(dict)
    for p in PROMPTS:
        for r in read_jsonl(RUN / f"{p}_raw.jsonl"):
            answers[r["id"]][p] = r["text"]
    first = {r["id"]: r for r in read_jsonl(FIRST / "extract_raw.jsonl")}
    found = [{**r, "id": i, "group": keys[i]["condition"]} for i, a in answers.items() for r in rows(keys[i], a, first.get(i))]
    print(f"\nDoes Patram know when it is unsure? {len(answers)} pages of the stress set")
    print("\nJudged on its own answer:\n\n" + table_of(found, "own"))
    print("\nLaid over the first answer:\n\n" + table_of(found, "first"))
    for g in ("clean", "blur", "photocopy"):
        print(f"\nOwn answer, {g}:\n\n" + table_of([r for r in found if r["group"] == g], "own"))
    unusable = {p: sum(not f(a.get(p, "")) for a in answers.values()) for p, f in (("marks", marks_of), ("sure", sure), ("table", table))}
    unusable["conflict"] = sum(conflict_of(a.get("conflict", "")) is None for a in answers.values())
    print("\nAnswers that could not be used:", unusable)
    made_up = [i for i, a in answers.items() if (marks_of(a.get("marks", "")).get(ABSENT) or {}).get("value")]
    blanks = [(i, keys[i]["blank"], marks_of(a.get("marks", "")).get(keys[i]["blank"])) for i, a in answers.items() if keys[i].get("blank")]
    print(f"Asked for an e-way bill number that is on no page: {len(made_up)} of {len(answers)} made one up. Fields left empty on the page: {blanks}")
    print("\n| Page | pages | Patram says the numbers conflict | no usable answer |\n|---|---|---|---|")
    groups = defaultdict(list)
    for i, a in answers.items():
        groups[f"wrong on the paper: {keys[i]['strength']}" if keys[i]["condition"] == "misprint" else "nothing wrong on the paper"].append(conflict_of(a.get("conflict", "")))
    for g, xs in sorted(groups.items()):
        print(f"| {g} | {len(xs)} | {xs.count(True)} | {xs.count(None)} |")


if __name__ == "__main__":
    main()
