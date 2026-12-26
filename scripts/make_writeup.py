"""docs/writeup.html -> docs/writeup.pdf. Fails if it is longer than the two pages the organisers allow.

    python scripts/make_writeup.py
"""
from pathlib import Path

import pypdfium2
from playwright.sync_api import sync_playwright

DOCS = Path(__file__).resolve().parents[1] / "docs"

if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto((DOCS / "writeup.html").as_uri())
        page.pdf(path=DOCS / "writeup.pdf", prefer_css_page_size=True, print_background=True)
        browser.close()
    pages = len(pypdfium2.PdfDocument(DOCS / "writeup.pdf"))
    left = (DOCS / "writeup.html").read_text(encoding="utf-8").count('class="todo"')
    print(f"{pages} pages, {left} gaps still marked")
    raise SystemExit(pages > 2)
