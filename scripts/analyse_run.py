"""Score a run and measure which signals separate wrong answers from right ones.

    python scripts/analyse_run.py --run outputs/day2 --data data/synth_clean

Reads extract_raw.jsonl (and markdown_raw.jsonl, reread_raw.jsonl if present); writes scored.jsonl, wrong_answers.csv,
summary.json and report.md next to them, or into --out. CPU only.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.checks import check_page  # noqa: E402
from patram_trust.score import MONEY_FIELDS, judge, normalise, score_invoice  # noqa: E402
from patram_trust.signals import NUMERIC, all_flags, token_probs  # noqa: E402

PROB_CUTS = (0.5, 0.7, 0.9, 0.99)


def group(field: str) -> str:
    return "items.*." + field.split(".")[-1] if field.startswith("items.") else field


def edit_ops(a: str, b: str) -> list[tuple[str, str]]:
    """Character edits turning gold `a` into prediction `b`: (gold char or '', predicted char or '')."""
    n, m = len(a), len(b)
    d = [[i + j if not i * j else 0 for j in range(m + 1)] for i in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i-1][j] + 1, d[i][j-1] + 1, d[i-1][j-1] + (a[i-1] != b[j-1]))
    ops, i, j = [], n, m
    while i or j:
        if i and j and d[i][j] == d[i-1][j-1] + (a[i-1] != b[j-1]):
            if a[i-1] != b[j-1]:
                ops.append((a[i-1], b[j-1]))
            i, j = i - 1, j - 1
        elif i and d[i][j] == d[i-1][j] + 1:
            ops.append((a[i-1], ""))
            i -= 1
        else:
            ops.append(("", b[j-1]))
            j -= 1
    return ops[::-1]


def error_kind(row: dict, gold: dict, template: str) -> str:
    """layout: a value that really is printed on the page, but not the one asked for (neighbouring text,
    another field, the CGST/SGST half rate, an HSN summary subtotal). misread: the characters are wrong."""
    kind = row["field"].split(".")[-1]
    p, g = normalise(kind, row["pred"]), normalise(kind, row["gold"])
    if isinstance(p, str) and isinstance(g, str):
        return "layout" if not kind.endswith("gstin") and p.startswith(g + " ") else "misread"
    if kind == "gst_rate" and template in "AB" and p == g / 2 and gold["cgst"]:
        return "layout"
    printed = [gold[k] for k in ("taxable_value", "cgst", "sgst", "igst", "round_off", "grand_total") if k != row["field"]]
    printed += [it["taxable_value"] for i, it in enumerate(gold["line_items"]) if row["field"] != f"items.{i}.taxable_value"]
    if template == "A":
        sums = defaultdict(float)
        for it in gold["line_items"]:
            sums[it["hsn"], it["gst_rate"]] += it["taxable_value"]
        printed += list(sums.values())
    if kind in MONEY_FIELDS and p and any(abs(p - v) < 0.005 for v in printed):
        return "layout"
    return "misread"


def error_type(r: dict) -> str:
    f = r["field"].split(".")[-1]
    if f.endswith("gstin"):
        return "GSTIN misread"
    if f == "gst_rate" and r["error_kind"] == "layout":
        return "half GST rate returned"
    if f == "buyer_name" and r["error_kind"] == "layout":
        return "city appended to buyer name"
    return "amount wrong" if f in MONEY_FIELDS else "word misread"


def auroc(wrong: list[float], right: list[float]) -> float | None:
    """Chance that a random wrong answer has a LOWER score than a random right one (0.5 = useless)."""
    if not wrong or not right:
        return None
    s = sum((w < r) + 0.5 * (w == r) for w in wrong for r in right)
    return s / (len(wrong) * len(right))


def pct(a, b):
    return f"{a / b:.1%}" if b else "n/a"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="outputs/day2")
    ap.add_argument("--data", default="data/synth_clean")
    ap.add_argument("--ids", help="only the first N pages", type=int)
    ap.add_argument("--reread", help="reread_raw.jsonl, if not in the run folder")
    ap.add_argument("--out", help="folder for the results (default: the run folder)")
    a = ap.parse_args()
    run, data = Path(a.run), Path(a.data)
    out_dir = Path(a.out or a.run)
    out_dir.mkdir(parents=True, exist_ok=True)
    rereads = defaultdict(list)
    for r in read_jsonl(a.reread or run / "reread_raw.jsonl"):
        rereads[r["id"]].append(r)
    recs = read_jsonl(run / "extract_raw.jsonl")[: a.ids]
    md = {r["id"]: r["text"] for r in read_jsonl(run / "markdown_raw.jsonl")}

    rows = []
    for r in recs:
        lab = json.loads((data / "labels" / f"{r['id']}.json").read_text(encoding="utf-8"))
        gold = lab["ground_truth"]
        probs, flags = token_probs(r), all_flags(r, md.get(r["id"]))
        checks = check_page(r, md.get(r["id"]), rereads[r["id"]])
        n_pred = len((r.get("pred") or {}).get("line_items") or [])
        for row in score_invoice(r.get("pred"), gold):
            row |= {"id": r["id"], "template": r["template"], "font": lab["style"]["font"],
                    "min_prob": probs.get(row["field"], {}).get("min"),
                    "mean_prob": probs.get(row["field"], {}).get("mean"),
                    "flags": {s: d[row["field"]] for s, d in flags.items() if row["field"] in d},
                    "items_pred_vs_gold": [n_pred, len(gold["line_items"])]}
            c = checks.get(row["field"])
            if c:
                row["check"] = {k: c[k] for k in ("status", "value", "check", "why")}
                row["after"] = judge(row["field"].split(".")[-1], c["value"], row["gold"])
            if row["verdict"] == "wrong":
                row["error_kind"] = error_kind(row, gold, r["template"])
                row["error_type"] = error_type(row)
            rows.append(row)

    with open(out_dir / "scored.jsonl", "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    wrong = [r for r in rows if r["verdict"] == "wrong"]
    right = [r for r in rows if r["verdict"] == "correct"]
    missing = [r for r in rows if r["verdict"] == "missing"]
    with open(out_dir / "wrong_answers.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "template", "font", "field", "verdict", "error_kind", "pred", "gold", "min_prob", "flagged_by",
                    "check", "checked_value", "after_check", "why"])
        for r in wrong + missing:
            w.writerow([r["id"], r["template"], r["font"], r["field"], r["verdict"], r.get("error_kind", ""), r["pred"],
                        r["gold"], r["min_prob"] and round(r["min_prob"], 4), " ".join(s for s, v in r["flags"].items() if v),
                        *([r["check"]["status"], r["check"]["value"], r["after"], r["check"]["why"]] if "check" in r else [""] * 4)])

    out: list[str] = []
    S: dict = {"pages": len(recs), "precision": sorted({r["precision"] for r in recs}), "fields": len(rows)}
    P = out.append
    P(f"# Run report: {run.as_posix()}\n")
    P(f"{len(recs)} pages, {len(rows)} fields, precision {', '.join(S['precision'])}. "
      f"JSON parsed on {sum(bool(r.get('pred')) for r in recs)}/{len(recs)}; "
      f"{sum(r['truncated'] for r in recs)} cut off. Mean {sum(r['seconds'] for r in recs) / len(recs):.1f} s per page. "
      f"Second reading (Markdown) available for {sum(r['id'] in md for r in recs)} pages.\n")

    def table(title, key):
        P(f"\n## {title}\n\n| | fields | correct | wrong | of which layout | of which misread | blank |\n|---|---|---|---|---|---|---|")
        d = defaultdict(list)
        for r in rows:
            d[key(r)].append(r)
        S[title] = {}
        for k in d if key is not tmpl else sorted(d):
            c = Counter(r["verdict"] for r in d[k])
            e = Counter(r.get("error_kind") for r in d[k])
            n = len(d[k])
            S[title][k] = {"n": n, **c, "layout": e["layout"], "misread": e["misread"]}
            P(f"| {k} | {n} | {pct(c['correct'], n)} | {c['wrong']} | {e['layout']} | {e['misread']} | {c['missing']} |")

    tmpl = lambda r: r["template"]  # noqa: E731
    table("Overall", lambda r: "all fields")
    table("By template", tmpl)
    table("By field", lambda r: group(r["field"]))
    bad_pages = {r["id"] for r in wrong + missing}
    S["pages_fully_correct"] = len(recs) - len(bad_pages)
    P(f"\nPages with every field right: {len(recs) - len(bad_pages)} / {len(recs)}.")

    # day 3 checks
    P(f"\n## Checks and repairs\n\nSecond reading for {sum(r['id'] in md for r in recs)} pages, spelled-out GSTIN re-read for "
      f"{sum(bool(rereads[r['id']]) for r in recs)}. \"Flagged\" = left as read but marked suspect.\n")
    P("| Wrong answers | count | repaired, right | repaired, WRONG | flagged | missed |\n|---|---|---|---|---|---|")
    S["checks"] = {"wrong": {}, "right": {}}
    status = lambda r: r["check"]["status"]  # noqa: E731

    def line(name, rs):
        c = {"count": len(rs), "repaired_right": sum(status(r) == "repaired" and r["after"] == "correct" for r in rs),
             "repaired_wrong": sum(status(r) == "repaired" and r["after"] != "correct" for r in rs),
             "flagged": sum(status(r) == "suspect" for r in rs), "missed": sum(status(r) == "ok" for r in rs)}
        S["checks"]["wrong"][name] = c
        P(f"| {name} | " + " | ".join(str(v) for v in c.values()) + " |")
    for t, _ in Counter(r["error_type"] for r in wrong).most_common():
        line(t, [r for r in wrong if r["error_type"] == t])
    line("all", wrong)
    P("\n| Right answers | count | falsely flagged | changed to another right form | changed to WRONG |\n|---|---|---|---|---|")
    kinds = {"GSTINs": lambda f: f.endswith("gstin"), "numbers": lambda f: f.split(".")[-1] in NUMERIC,
             "names": lambda f: f.endswith("_name"), "everything": lambda f: True}
    for name, keep in kinds.items():
        rs = [r for r in right if keep(r["field"]) and "check" in r]
        c = {"count": len(rs), "flagged": sum(status(r) == "suspect" for r in rs),
             "same": sum(status(r) == "repaired" and r["after"] == "correct" for r in rs),
             "broken": sum(status(r) == "repaired" and r["after"] != "correct" for r in rs)}
        S["checks"]["right"][name] = c
        P(f"| {name} | " + " | ".join(str(v) for v in c.values()) + " |")
    after = Counter(r.get("after", r["verdict"]) for r in rows)
    silent = [r for r in rows if "check" in r and r["after"] != "correct" and status(r) != "suspect"]
    clean = {r["id"] for r in rows} - {r["id"] for r in rows if r.get("after", r["verdict"]) != "correct"}
    S["after"] = {**after, "silent_errors": len(silent), "pages_fully_correct": len(clean),
                  "suspect": sum("check" in r and status(r) == "suspect" for r in rows)}
    P(f"\nFields right: {len(right)} before, {after['correct']} after repair, of {len(rows)}. Fully right pages: "
      f"{S['pages_fully_correct']} before, {len(clean)} after, of {len(recs)}. Fields marked suspect: {S['after']['suspect']}. "
      f"**Wrong and not marked: {len(silent)}** (before: {len(wrong)}).\n")
    if silent:
        P("| page | field | given | truth | min prob |\n|---|---|---|---|---|")
        for r in silent[:60]:
            P(f"| {r['id']} ({r['template']}) | {r['field']} | {r['check']['value']} | {r['gold']} | {r['min_prob'] and round(r['min_prob'], 3)} |")
    src = Counter((r["check"]["why"].rsplit("[", 1)[-1].rstrip("]"), r["after"]) for r in rows
                  if r["field"].endswith("gstin") and status(r) == "repaired")
    if src:
        P("\nWhere the repaired GSTINs came from: " + "; ".join(f"{s}: {n} {v}" for (s, v), n in src.most_common()) + ".")

    # signals
    P("\n## Signals: wrong answers caught, right answers falsely flagged\n")
    P("\"Can judge\" = fields the signal says anything about. Blank answers are left out of wrong/right.\n")
    P("| Signal | can judge (wrong / right) | wrong caught | of all wrong | right falsely flagged |\n|---|---|---|---|---|")
    S["signals"] = {}

    def sig(name, fn, store=True):
        w = [fn(r) for r in wrong]
        g = [fn(r) for r in right]
        wj, gj = [x for x in w if x is not None], [x for x in g if x is not None]
        S["signals"][name] = {"wrong_judged": len(wj), "wrong_caught": sum(wj), "wrong_total": len(w),
                              "right_judged": len(gj), "right_flagged": sum(gj), "right_total": len(g)}
        P(f"| {name} | {len(wj)} / {len(gj)} | {sum(wj)} ({pct(sum(wj), len(wj))}) | {pct(sum(wj), len(w))} | {sum(gj)} ({pct(sum(gj), len(gj))}) |")

    names = ["gstin_check", "state_vs_tax", "totals", "amount_in_words", "two_prompts_disagree"]
    for s in names:
        sig(s, lambda r, s=s: r["flags"].get(s))
    for cut in PROB_CUTS:
        sig(f"min token prob < {cut}", lambda r, c=cut: None if r["min_prob"] is None else r["min_prob"] < c)

    def anyrule(r, extra=()):
        v = [r["flags"].get(s) for s in names[:3] + list(extra) if r["flags"].get(s) is not None]
        return any(v) if v else None
    sig("any GST rule (first three)", anyrule)
    sig("any rule, words or disagreement", lambda r: anyrule(r, names[3:]))
    for cut in (0.5, 0.9):
        sig(f"any of the above or min prob < {cut}",
            lambda r, c=cut: bool(anyrule(r, names[3:])) or (r["min_prob"] is not None and r["min_prob"] < c))
    P("\nA failing arithmetic rule flags every field it involves, so most of its false flags are right values "
      "sitting next to a wrong one. Whole pages:\n\n| Rule | pages flagged | of which really contain an error | of which are fully right |\n|---|---|---|---|")
    S["page_flags"] = {}
    for s in names:
        pg = {r["id"] for r in rows if r["flags"].get(s)}
        S["page_flags"][s] = [len(pg), len(pg & bad_pages), len(pg - bad_pages)]
        P(f"| {s} | {len(pg)} | {len(pg & bad_pages)} | {len(pg - bad_pages)} |")

    P("\n## Which signal catches which kind of error\n\n| Error | count | pages | " + " | ".join(names) + " | prob < 0.5 | prob < 0.9 |\n|---|---|---|" + "---|" * (len(names) + 2))
    S["by_error_type"] = {}
    for t, n in Counter(r["error_type"] for r in wrong).most_common():
        w = [r for r in wrong if r["error_type"] == t]
        c = [sum(bool(r["flags"].get(s)) for r in w) for s in names] + [sum(r["min_prob"] < x for r in w) for x in (0.5, 0.9)]
        S["by_error_type"][t] = {"count": n, "pages": len({r["id"] for r in w}), **dict(zip(names + ["p<0.5", "p<0.9"], c))}
        P(f"| {t} | {n} | {len({r['id'] for r in w})} | " + " | ".join(map(str, c)) + " |")

    P(f"\nPatram's own abstention: {len(missing)} of {len(rows)} fields left blank although the invoice has a value; "
      f"so {len(wrong)} of {len(wrong) + len(missing)} errors were silent.")
    S["blank"] = len(missing)

    P("\n## Token probability, field by field\n")
    P("AUROC: chance that a wrong answer has a lower probability than a right one of the same field (0.5 = no information, 1 = perfect).\n")
    P("| Field | wrong | right | AUROC (min) | median min prob, wrong | median, right |\n|---|---|---|---|---|---|")
    S["auroc"] = {}

    def med(v):
        v = sorted(v)
        return v[len(v) // 2] if v else float("nan")
    groups = {"all fields": lambda r: True, "GSTINs": lambda r: r["field"].endswith("gstin"),
              "all except GSTINs": lambda r: not r["field"].endswith("gstin")}
    groups |= {g: (lambda r, g=g: group(r["field"]) == g) for g in dict.fromkeys(group(r["field"]) for r in wrong)}
    for g, keep in groups.items():
        w = [r["min_prob"] for r in wrong if keep(r) and r["min_prob"] is not None]
        c = [r["min_prob"] for r in right if keep(r) and r["min_prob"] is not None]
        A = auroc(w, c)
        if A is not None:
            S["auroc"][g] = A
            P(f"| {g} | {len(w)} | {len(c)} | {A:.3f} | {med(w):.3f} | {med(c):.3f} |")

    # what slips through everything
    left = [r for r in wrong if not anyrule(r, names[3:])]
    P(f"\n## Wrong answers no rule or second reading flags ({len(left)})\n\n| page | field | kind | read | truth | min prob |\n|---|---|---|---|---|---|")
    for r in left[:60]:
        P(f"| {r['id']} ({r['template']}) | {r['field']} | {r['error_kind']} | {r['pred']} | {r['gold']} | {r['min_prob'] if r['min_prob'] is None else round(r['min_prob'], 3)} |")
    S["unflagged_wrong"] = len(left)

    ops = Counter()
    for r in wrong:
        if r["field"].endswith("gstin") and r["pred"]:
            ops.update(edit_ops(str(r["gold"]), str(r["pred"]).strip()))
    P("\n## GSTIN character errors (truth -> read)\n")
    P(", ".join(f"{g or '(nothing)'}->{p or '(dropped)'} x{n}" for (g, p), n in ops.most_common(40)) or "none")
    S["gstin_edits"] = [[g, p, n] for (g, p), n in ops.most_common()]
    (out_dir / "report.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    (out_dir / "summary.json").write_text(json.dumps(S, indent=1, ensure_ascii=False), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
