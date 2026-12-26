"""Generate synthetic GST invoices: PNG page + JSON ground truth (with field boxes) per invoice.

    python scripts/make_invoices.py --n 200 --out data/synth_clean --seed 7

Same seed -> same invoices (content and layout). Needs `playwright install chromium` once.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import sync_playwright  # noqa: E402

from patram_trust.synth.invoice_data import sample_invoice  # noqa: E402
from patram_trust.synth.render import build_html, render_png  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default="data/synth_clean")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--scale", type=float, default=1.5, help="device scale factor (1.5 -> ~1190 px wide)")
    ap.add_argument("--save-html", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "labels").mkdir(parents=True, exist_ok=True)
    manifest = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 860, "height": 1200}, device_scale_factor=args.scale)
        for i in range(args.n):
            rng = random.Random(args.seed * 100_003 + i)  # per-invoice RNG: any single invoice is reproducible
            inv = sample_invoice(rng, i)
            html_doc, style = build_html(inv, rng)
            png = out / "images" / f"{inv.id}.png"
            boxes = render_png(page, html_doc, str(png), args.scale)
            if args.save_html:
                (out / "html").mkdir(exist_ok=True)
                (out / "html" / f"{inv.id}.html").write_text(html_doc, encoding="utf-8")
            label = {
                "id": inv.id,
                "image": f"images/{inv.id}.png",
                "template": style.template,
                "intra_state": inv.intra_state,
                "trade": inv.extra["trade"],
                "style": style.as_dict(),
                "ground_truth": inv.ground_truth(),
                "boxes": boxes,
            }
            (out / "labels" / f"{inv.id}.json").write_text(json.dumps(label, indent=1, ensure_ascii=False), encoding="utf-8")
            manifest.append({"id": inv.id, "image": label["image"], "label": f"labels/{inv.id}.json",
                             "template": style.template, "intra_state": inv.intra_state, "n_items": len(inv.items)})
            if (i + 1) % 25 == 0:
                print(f"{i + 1}/{args.n}", flush=True)
        browser.close()
    with open(out / "manifest.jsonl", "w", encoding="utf-8") as fh:
        for m in manifest:
            fh.write(json.dumps(m) + "\n")
    print(f"wrote {len(manifest)} invoices to {out}")


if __name__ == "__main__":
    main()
