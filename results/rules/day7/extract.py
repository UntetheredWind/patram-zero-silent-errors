"""Prompts for Patram and parsing of its JSON answers.

Model-agnostic: this module builds prompt text and parses output text. Running the model lives in
patram_trust.runner (GPU side).
"""
from __future__ import annotations

import json
import re

HEADER_FIELDS = [
    "invoice_number", "invoice_date", "seller_name", "seller_gstin", "buyer_name", "buyer_gstin",
    "place_of_supply", "taxable_value", "cgst", "sgst", "igst", "round_off", "grand_total",
]
ITEM_FIELDS = ["description", "hsn", "quantity", "unit_price", "gst_rate", "taxable_value"]

SCHEMA_HINT = {
    "invoice_number": "string", "invoice_date": "string, as printed", "seller_name": "string",
    "seller_gstin": "15-character GSTIN", "buyer_name": "string", "buyer_gstin": "15-character GSTIN",
    "place_of_supply": "state name", "taxable_value": "number", "cgst": "number or null",
    "sgst": "number or null", "igst": "number or null", "round_off": "number or null",
    "grand_total": "number",
    "line_items": [{"description": "string", "hsn": "string", "quantity": "number",
                    "unit_price": "number", "gst_rate": "number (percent)", "taxable_value": "number"}],
}

EXTRACT_PROMPT = (
    "Extract the following fields from this GST invoice. Return only a JSON object with exactly "
    "these keys:\n" + json.dumps(SCHEMA_HINT, indent=1) + "\n"
    "Rules: copy names, invoice numbers and GSTINs exactly as printed. Write amounts as plain numbers "
    "without currency symbols or thousands separators. taxable_value is the total before tax. "
    "Use null for a field that is not on the invoice; if you cannot read a value reliably, use null."
)


MARKDOWN_PROMPT = "Parse this document to Markdown."


def parse_json_answer(text: str) -> dict | None:
    """Pull the first JSON object out of a model answer (handles ```json fences and chatter)."""
    if not text:
        return None
    t = re.sub(r"```(?:json)?", "", text).strip()
    start = t.find("{")
    if start < 0:
        return None
    depth, in_str, esc = 0, False, False
    for i in range(start, len(t)):
        ch = t[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(t[start:i + 1])
                except json.JSONDecodeError:
                    return None
    return None
