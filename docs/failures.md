# What got through, and why

Ten tests were scored **once, with the rules frozen before Patram read the pages**. Plain Patram gave 1,054 wrong values in them, and says nothing about any of them.
Our checks let 185 through. This page explains all 185, as they were in that first score, not after later fixes. Real pharmacy bills are at the end.

| Test, first score | values | wrong from plain Patram | accepted silently |
|---|---|---|---|
| Clean invoices, day 3 (100) | 3,472 | 49 | 2 |
| Clean invoices, day 4 (50) | 1,772 | 18 | 1 |
| Hindi invoices and credit notes (26) | 810 | 157 | 25 |
| Stress set (142) | 4,825 | 176 | 29 |
| Fresh stress pages (60) | 1,788 | 96 | 8 |
| CORD v2 test receipts (100) | 1,148 | 73 | 29 |
| SROIE test receipts (361) | 1,444 | 116 | 35 |
| New GST invoices, final rules (100) | 3,538 | 144 | 2 |
| New receipts, final rules (250) | 2,221 | 137 | 54 |
| GST invoices made by somebody else, final rules (84) | 2,814 | 88 | 0 |
| **All** | **23,832** | **1,054** | **185** |

## The causes

Every one of the 185 is listed with its cause in [silent_errors.csv](silent_errors.csv); `python scripts/failures.py` counts them. We assigned the causes by hand; for the new CORD receipts by comparing the answer key with Patram's answer, without the page.

| Cause | How many | Example | What we did, or what is left |
|---|---|---|---|
| **1. The right value under the wrong label, line or column** | 74 | On a credit note Patram gave the number of the *original* invoice. On a page turned by 10 degrees it swapped the HSN codes of two lines. | Credit notes: labels are now checked. Crooked pages are turned level first (52 wrong values fell to 9). On receipts still open: "cash" can be taken for "total", or a shop's brand for its company name. |
| **2. Misread, and nothing contradicted it** | 22 | HSN code 998719 read as 996719, twice. On one receipt Patram read 5.00 as 3.00 and the total 8.00 as 6.00, so the wrong numbers still add up. | Low token probability now sends names and codes to a person. A confident repeated misread still passes. |
| **3. Patram wrote what *should* be there, not what is printed** | 7 | The bill prints 4,07,920 where 4,09,920 would be right; the JSON answer said 4,09,920, so every sum worked. A receipt prints "ICE BLACKCOFFE"; the answer said "COFFEE". | On invoices each amount is now compared with its own cell in the page text. Corrected spelling on receipts still passes. |
| **4. Our own repair was wrong** | 4 | The bill prints 1,22,000 and Patram read it correctly. Our repair made it 1,26,000, because that fits the sum. | A repair now needs proof from the page itself. Both cases go to a person today. The other two are blurred GSTINs on the new invoices, put together from Patram's second-choice characters until the check character fitted. One in 36 wrong ones fits by chance; such repairs are now only offered. |
| **5. The right words, cut elsewhere than in the answer key** | 61 | "2 Tahu Isi" for "Tahu Isi" | Nothing was misread, but we count it as wrong. |
| **6. The answer key is wrong** | 17 | The receipt prints "BLACK PEPPER"; the CORD key says "BLACK PAPPER" | Checked by eye. We left the score as it is. |

**What a wrong value would cost.** Most of the 185 are wording, not money:

| | invoices and credit notes (478) | receipts (711) | all |
|---|---|---|---|
| Amounts, prices, quantities, taxes | 14 | 19 | 33 |
| GSTINs, invoice numbers, dates, HSN codes | 38 | 1 | 39 |
| Names, descriptions, addresses | 15 | 98 | 113 |

Causes 3 and 4 are the same trap, once for the model and once for us: on a bill that is wrong, the most plausible number is not the printed one.
A second reading as plain page text still showed the printed number on these bills, which is why we ask for both.

## What the checks cannot see

- **Codes, dates and names are in no sum.** Plant the same one-digit misread in both readings of an invoice, and a wrong HSN code, invoice number or date passes, while a wrong
  amount is caught (`scripts/demo.py`, "Try 100 misreads").
- **Rounding hides small errors.** An amount that is off by a few paise, on a slip by up to one rupee, fits the sum. On slips such a value now goes to a person if another reading shows a different one.
- **A bill that is wrong but consistent** looks right. We check that a bill agrees with itself, not that it is honest. Since 26 December a separate warning names what cannot be true, such as a date in the future (`patram_trust/sense.py`); a careful fake still passes.
- **A genuine GSTIN of the wrong branch** passes: the check character is right.
- **Cash for total.** On three new receipts Patram gave the cash paid as the total and the change as "rounding", so the sum worked. A rounding above 2% of the total no longer counts as one.

## Where more goes to a person than should

- Strongly blurred pages: 73% of values are accepted, and no page passes whole.
- Hindi pages: 68%. Names in Hindi have no check at all, so every one goes to a person.
- Receipts: 78% (CORD) and 71% (SROIE). There, Patram's own token probability accepted more than our checks at the same error rate, so it has decided names since (see the README).

## Real pharmacy bills

101 real bills in 44 layouts, scored once. The public labels cover medicine lines only: 628 values, 31 disagreements, 6 of them accepted by our checks. We looked at all 31 on the page:

| | disagreements | sent to a person | corrected | accepted |
|---|---|---|---|---|
| Patram misread the bill | 25 | 22 | 2 | **1** |
| The label is wrong or incomplete, Patram is right | 6 | 1 | 0 | 5 |

- The one that got through: 38.58 read as 38.38, in two columns and in both readings, with quantity 1. The sum holds.
- **Reading twice is not independent.** Five bills seemed not to add up in both readings. On all five the paper is right, and Patram made the same mistake twice.
- Pen ticks over a quantity turn 5 into 6 and 2 into 12. None of our synthetic pages has that.
- We checked only the disagreements by eye, and only one of us did.
