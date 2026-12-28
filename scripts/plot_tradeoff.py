"""The trade-off: how much is accepted without a person, against how many of the accepted values are wrong.

    .venv/Scripts/python scripts/plot_tradeoff.py       # -> docs/tradeoff.png and docs/tradeoff.csv (no GPU)

Two ways to choose what to accept, on the same answers:
  Patram's own confidence   accept a value if its least certain token is above a cut-off; the line sweeps the cut-off
  our checks                the dot is what the system accepts today. To its right, values the checks doubt are added, the
                            most confident first; to its left, the least confident accepted ones are dropped
Values that tie in confidence are added together, so the order of ties cannot flatter either line.
"""
from __future__ import annotations

import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patram_trust.batch import read_jsonl  # noqa: E402
from patram_trust.decide import decide  # noqa: E402
from patram_trust.signals import token_probs  # noqa: E402

SETS = {"fresh": "Clean English invoices", "stress": "Damaged and tricked invoices", "fresh_hindi": "Hindi invoices and credit notes",
        "cord": "Unfamiliar receipts (CORD test)", "sroie": "Unfamiliar receipts (SROIE test)"}
NOTES = {"fresh": "the rules have since been adjusted", "stress": "the rules have since been adjusted on these pages", "cord": "names are decided differently since the first score", "sroie": "names are decided differently since the first score",
         "fresh_hindi": "the rules have since been adjusted on these pages"}


def rows_for(rec: dict, rows: dict, right, d: dict) -> list[tuple]:
    """(confidence, Patram right, accepted by the checks, final value right) for every judged value of a page."""
    probs, out = token_probs(rec), []
    for k, (_, plain) in rows.items():
        got = d["fields"].get(k)
        if plain == "blank":
            out.append((None, False, False, False))        # nothing to accept, but it counts as a value of the page
            continue
        final = plain == "right" if got is None or got["value"] == got["read"] else right(k, got["value"])
        accepted = d["page"] != "abstain" and (got is None or got["decision"] == "accept")
        out.append((probs.get(k, {}).get("min", 1.0 if got is None else 0.0), plain == "right", accepted, final))
    return out


def receipts(records: list[dict], pages: dict, keys: dict) -> list[tuple]:
    from patram_trust.bill import decide_bill
    from scripts.score_receipts import rows_of, same
    out = []
    for rec in records:
        rows, _ = rows_of(rec["pred"], keys[rec["id"]])
        out += rows_for(rec, rows, lambda k, v: rows[k][0] is not None and same(k.split(".")[-1], v, rows[k][0]),
                        decide_bill(rec["pred"], pages.get(rec["id"]), token_probs(rec)))
    return out


def collect(name: str) -> list[tuple]:
    if name in ("cord", "sroie"):
        from scripts.score_receipts import RUN, load
        if not (ROOT / f"{RUN}{name}_test/bill_raw.jsonl").exists():
            return []
        return receipts(*load(name, "test"))
    if name == "new receipts":                  # only for strict() below, not in the chart
        from scripts.score_unread_receipts import SETS as UNREAD
        from scripts.score_unread_receipts import load
        return [x for s in UNREAD for x in receipts(*load(s))]
    out = []
    if name == "stress":
        from scripts.score_stress import DATA, RUN, field_rows, load
        if not (ROOT / RUN / "extract_raw.jsonl").exists():
            return []
        for rec, text, rereads, lab in load(ROOT / RUN, ROOT / DATA):
            d = decide(rec, text, rereads)
            out += rows_for(rec, *field_rows(rec, d, lab["ground_truth"]), d)
        return out
    from scripts.evaluate import SETS as KNOWN
    from scripts.evaluate import english, hindi_pages
    folder = ROOT / KNOWN[name][1]
    text = {r["id"]: r["text"] for r in read_jsonl(folder / "markdown_raw.jsonl")}
    rereads: dict[str, list] = {}
    for r in read_jsonl(folder / "reread_raw.jsonl"):
        rereads.setdefault(r["id"], []).append(r)
    truth_of = (hindi_pages if "hindi" in name else english)(name)
    for rec in read_jsonl(folder / "extract_raw.jsonl"):
        out += rows_for(rec, *truth_of(rec["id"], rec["pred"]), decide(rec, text.get(rec["id"]), rereads.get(rec["id"], [])))
    return out


def curve(items: list[tuple], n: int) -> list[tuple[float, float]]:
    """items: (sort key, right). [(share accepted, share wrong among accepted)], one point per distinct key."""
    done = wrong = 0
    out = []
    for _, group in groupby(sorted(items, key=lambda x: x[0], reverse=True), key=lambda x: x[0]):
        for _, ok in group:
            done, wrong = done + 1, wrong + (not ok)
        out.append((done / n, wrong / done))
    return out


def measure(name: str) -> dict | None:
    rows = collect(name)
    if not rows:
        return None
    n, given = len(rows), [r for r in rows if r[0] is not None]
    alone = curve([(round(p, 4), ok) for p, ok, _, _ in given], n)
    ours = curve([((acc, round(p, 4)), final) for p, _, acc, final in given], n)
    taken = [final for _, _, acc, final in given if acc]
    dot = (len(taken) / n, taken.count(False) / len(taken)) if taken else None
    # The most the confidence cut-off can accept without letting through a larger share of errors than the checks do.
    same = max((x for x, y in alone if dot and y <= dot[1]), default=0.0)
    return {"name": name, "n": n, "alone": alone, "ours": ours, "dot": dot, "silent": taken.count(False), "same_error": same}


def strict(share: float = 0.6) -> None:
    """The public receipts again, accepting only about `share` of the values: the doubted and then the least confident accepted ones go to a person."""
    print("\nA STRICT SETTING ON RECEIPTS, today's rules. Not a new test: these receipts have been seen since their first score, and the cut-off on token\n"
          f"probability is picked afterwards, with the answers known, so that about {share:.0%} of the values are accepted.\n\n"
          "| Public receipts | values | as it is: accepted | wrong among them | strict: accepted | wrong among them | Patram's token probability alone: accepted | wrong among them |\n"
          "|---|---|---|---|---|---|---|---|")
    for name, title in (("cord", "CORD v2 test"), ("sroie", "SROIE test"), ("new receipts", "250 new receipts")):
        s = measure(name)
        if s:
            points = (s["dot"], *(min(s[k], key=lambda p: abs(p[0] - share)) for k in ("ours", "alone")))
            print(f"| {title} | {s['n']:,} | " + " | ".join(f"{x:.1%} | {round(x * y * s['n'])} ({y:.1%})" for x, y in points) + " |")


def draw(sets: list[dict], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, soft, grid, blue, orange = "#191919", "#666666", "#e6e6e6", "#257de0", "#f47230"
    plt.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 10, "text.color": ink, "axes.edgecolor": grid,
                         "xtick.color": soft, "ytick.color": soft, "axes.labelcolor": soft})
    cols = 2 if len(sets) > 1 else 1
    lines = (len(sets) + 1) // cols
    fig, axes = plt.subplots(lines, cols, figsize=(4.9 * cols, 3.5 * lines + 0.7), squeeze=False)
    for ax, s in zip(axes.flat, sets):
        for key, color, z in (("alone", orange, 2), ("ours", blue, 3)):
            xs, ys = zip(*s[key])
            ax.plot([100 * x for x in xs], [100 * y for y in ys], color=color, lw=2, solid_joinstyle="round", zorder=z)
        if s["dot"]:
            x, y = 100 * s["dot"][0], 100 * s["dot"][1]
            ax.plot(x, y, "o", ms=9, color=blue, mec="white", mew=2, zorder=5, clip_on=False)
        top = 100 * max(s["alone"][-1][1], s["ours"][-1][1], 0.004)
        ax.set(xlim=(0, 100), ylim=(0, top * 1.12))
        if s["dot"]:
            share = f"{x:.0f}%" if x < 99.5 or x == 100 else f"{x:.1f}%"
            left = x < 45
            ax.annotate(f"accepted today: {share},\n{s['silent']} wrong of {round(s['dot'][0] * s['n']):,}", (x, y), xytext=(x + (3 if left else -6), top * 0.72),
                        ha="left" if left else "right", va="center", color=ink, fontsize=9, zorder=6,
                        arrowprops={"arrowstyle": "-", "color": soft, "lw": 0.8, "shrinkB": 6})
        ax.set_title(f"{SETS[s['name']]} ({s['n']:,} values)", loc="left", fontsize=10.5, color=ink, fontweight="bold", pad=20)
        ax.text(0, 1.03, NOTES[s["name"]], transform=ax.transAxes, fontsize=8.5, color=soft)
        ax.grid(True, color=grid, lw=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.tick_params(length=0)
        ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:g}%")
    for ax in axes.flat[len(sets):]:
        ax.set_visible(False)
    for ax in axes[:, 0]:
        ax.set_ylabel("Wrong, of those accepted")
    for ax in axes[-1]:
        ax.set_xlabel("Values accepted without a person")
    fig.suptitle("On invoices the checks let far fewer errors through; on receipts they are about level with confidence", x=0.012, ha="left", fontsize=13, fontweight="bold")
    handles = [plt.Line2D([], [], color=c, lw=2, marker=m, ms=8, mec="white", mew=1.5) for c, m in ((blue, "o"), (orange, None))]
    fig.legend(handles, ["With our checks (dot: what is accepted today)", "Patram's own confidence alone"], loc="upper left", ncols=2, frameon=False,
               bbox_to_anchor=(0.005, 1 - 0.33 / fig.get_figheight()), fontsize=9.5, labelcolor=ink)
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.62 / fig.get_figheight()), h_pad=1.8, w_pad=2)
    fig.savefig(path, dpi=170, facecolor="white")


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=4) as pool:
        sets = [s for s in pool.map(measure, SETS) if s]
    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    with open(out / "tradeoff.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["set", "how values are chosen", "share accepted", "share wrong among accepted"])
        for s in sets:
            for key, label in (("alone", "Patram's confidence"), ("ours", "our checks")):
                w.writerows([SETS[s["name"]], label, f"{x:.4f}", f"{y:.5f}"] for x, y in s[key])
    draw(sets, out / "tradeoff.png")
    print("| Set | values | accepted by the checks | wrong among them | accepted by confidence alone at the same error rate |\n|---|---|---|---|---|")
    for s in sets:
        x, y = s["dot"] or (0, 0)
        print(f"| {SETS[s['name']]} | {s['n']} | {x:.0%} | {s['silent']} ({y:.2%}) | {s['same_error']:.0%} |")
