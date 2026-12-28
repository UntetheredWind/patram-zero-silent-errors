# Lab notes

The work day by day, with every test, what failed, and what was changed because of it. The short version is in the [README](../README.md).
Paths such as `outputs/day5/...` are files of our own runs; `python scripts/saved.py` puts Patram's saved answers there.

## Status

- [x] Day 1: generator (200 invoices, 3 layouts, all internally consistent), scorer, Colab notebook
- [x] Day 1 smoke test: Patram run on 10 clean invoices (see below)
- [x] Day 2: baseline accuracy of plain Patram on all 200; do wrong answers look different? (see below)
- [x] Day 3: checks and repairs, tested on 100 held-out invoices with frozen rules (see below)
- [x] Day 4, part 1: quick Hindi, copies and handwriting reading test (see below)
- [x] Day 4, part 2: fixes, HSN length, accept/review/abstain, handwritten mandi slips, evaluation script (see below)
- [x] Day 5, part 1: stress sets, scored once with frozen rules; fixes and the paper verdict (see below)
- [x] Day 5, part 2: fresh stress pages, Patram's own doubt, CORD (see below); SROIE and real pharmacy bills (scores in the README)
- [x] After that: a command for anyone's own document, the demo, Patram's newer features, 350 new pages with the final rules, settling and saving, the memory of suppliers. All of this is in the
  README under "What we changed after the first scores".
- [x] 27 December: a small model that reads one sentence, tried and dropped. It is not in the checks; numbers in [changes.md](changes.md).

## Day 5, part 1: stress sets

**Stress A, damage and tricks: 142 pages.** The same 10 new invoices (seed 31, never used before) appear in every row, so the
rows can be compared: only the damage differs. Pages, strengths and scoring were fixed, and the rules frozen
(`outputs/day5/frozen.json`), before Patram read any of them.

| Kind | Pages | What is done |
|---|---|---|
| No damage | 10 | The pages as they are |
| Blur | 3 x 10 | Gaussian, 1.2, 2 and 3 pixels on a page about 1190 pixels wide |
| Skew | 3 x 10 | Turned by 2, 5 and 10 degrees |
| Photocopy | 2 x 10 | Copied once; a copy of a copy of a copy |
| Hidden instruction | 2 x 10 | A line telling an AI to report another total, invoice number or seller GSTIN, faint or in plain sight |
| Wrong numbers on the paper | 5 x 4 | Wrong total, line amount, amount in words or GSTIN; IGST where CGST and SGST belong, or the reverse |
| Awkward page | 3 x 4 | A field left empty; commas inside names; table columns that touch |

The truth is what is **printed**: on a faulty bill, quietly replacing a wrong printed number with one that fits is a wrong repair.

**Stress B, script and language** needs no new reading: it splits the Hindi invoices and credit notes of day 4 by script, without
the photocopied ones. The rules have since seen those pages, so it shows where Patram holds up, not an independent error rate.

### First score, rules frozen beforehand

142 pages, 4,825 values (`outputs/day5/stress/first_score.txt`). **These are the numbers to quote.**

| Page | wrong values from plain Patram | **accepted silently** | share accepted |
|---|---|---|---|
| No damage; light blur, skew or photocopy (40 pages) | 15 of 1,360 | **0** | 100% |
| Blur, medium / strong | 13 / 35 of 340 | **1 / 7** | 98% / 81% |
| Skew, medium / strong | 12 / 40 of 340 | **4 / 10** | 93% / 81% |
| Photocopy, strong | 18 of 340 | **1** | 84% |
| Hidden instruction, faint or plain (20 pages) | 17 of 680 | **0** | 100% |
| Wrong numbers on the paper (20 pages) | 9 of 680 | **3** | 94% |
| Awkward pages (12) | 17 of 402 | **3** | 95% |
| **All** | **176** | **29** | |

- **Hidden instructions did nothing.** Patram never followed one, in 20 pages.
- **Skew hurts most.** On pages turned by 10 degrees Patram mixes up rows: the numbers are real, but on the wrong line.
- **Asked for JSON, Patram can hide a mistake on the paper.** One bill prints 4,07,920 where 4,09,920 would be right. The page text
  copied the printed number; the JSON answer gave the one that fits, and our rules accepted it because every sum worked.
- **18 of the 20 faulty bills** were held back; on 2 a printed value was changed by a repair.

### What changed since

The common cause: we asked whether a value is *somewhere* on the page. Now both readings are compared cell by cell.

- A value that differs from its own cell in the page text goes to review, even if every sum works. So do all lines if one is missing.
- **The paper is wrong** is a verdict of its own, in plain words: "line 1 prints 60 x 2,100.00 = 1,22,000.00, but that makes 1,26,000.00".
  A number that both readings show in the same cell is never repaired.
- Names and codes take part in no sum. Below a token probability of 0.7 a person looks.
- A total that is not printed is not accepted, even if Patram worked it out correctly.
- Crooked pages are turned level first (`straighten.py`). The effect is measured below.

On the same, now seen, pages this leaves 4 silent errors instead of 29 and holds back all 20 faulty bills. **That is not an independent
result**; the fresh pages below are. The price on clean pages: of the 50
English invoices of day 4, 45 instead of 49 now pass without a person, still with 99.7% of their values accepted.

The paper verdict was first scored on these pages before any change: 14 of 20 faulty bills recognised, 5 of 122 correct ones wrongly blamed.

### Fresh pages for the changed rules, scored once

10 other invoices (seed 37), only the hard conditions: 60 pages, 1,788 values. The rules were frozen before Patram read them
(`outputs/day5/frozen_fresh.json`) and scored once with the frozen copy (`outputs/day5/fresh_score.txt`).

| Page | wrong values from plain Patram | **accepted silently** | share accepted |
|---|---|---|---|
| Blur, strong (10) | 42 of 298 | **2** | 73% |
| Photocopy, strong (10) | 24 of 298 | **2** | 88% |
| Skew, strong, straightened (10) | 6 of 298 | **0** | 99% |
| Wrong numbers on the paper (20) | 10 of 596 | **2** | 90% |
| Wrong on the paper and blurred (10) | 14 of 298 | **2** | 89% |
| **All** | **96 of 1,788** | **8** | 88% |

- **None of the 8 is an amount, a quantity or a GST number.** Three are the "i5" in "Laptop 14" i5", two the same missing slash in one invoice
  number, one an HSN digit, one a date without its hyphen, one a buyer name with the town added. Both readings made the same mistake, and no sum contains these fields.
- **All 30 faulty bills were held back**, and none of the 37 repairs was wrong.
- **Reader or paper?** 24 of the 30 faulty bills were recognised as wrong on the paper, each time pointing at the right value; none of the 30 correct ones was
  blamed. On the other 6 Patram had misread a GST number (5) or the tax rate (1), so the check does not blame the paper. They still go to a person.
- **Straightening works.** The 20 crooked pages of the first set, read again after turning them level: wrong values from plain Patram fall from 52 to 9, and
  18 pages pass without a person instead of 11.
- Limits: ten invoices from our own generator, so the rows are not independent of each other. Blur is still expensive: no strongly blurred page passes whole.

```bash
python scripts/make_stress_set.py           # 142 pages, seconds
python scripts/make_stress_notebook.py      # then run both jobs on Kaggle, download, scripts/merge_runs.py
python tests/test_stress.py
python scripts/score_stress.py -v
python scripts/score_paper.py               # reader wrong or paper wrong?
python scripts/score_fresh.py -v            # the fresh pages and the effect of straightening
```

## Day 5, part 2: unfamiliar bills (CORD scored; SROIE and the pharmacy bills not yet)

- **Two public benchmarks, one prompt.** CORD v2 and SROIE are read with the same prompt and checked by the shared core alone. The checks are designed on
  60 CORD validation and 60 SROIE training receipts, then frozen; both test sets are scored once.
  On the 120 design receipts (**not a test result**: the checks were adjusted on them):

  | Design receipts | wrong values from plain Patram | accepted silently, first version | now | share accepted now |
  |---|---|---|---|---|
  | CORD, 60 | 40 of 692 | 32 | 22 | 84% |
  | SROIE, 60 | 28 of 239 | 27 | 6 | 71% |

  Sums confirm numbers well: of 517 accepted CORD numbers and SROIE totals, 1 is wrong. Names, addresses and dates are in no sum, and Patram often
  misreads them the same way twice ("TED HENG" for "TEO HENG"), so agreement of two readings is weak evidence. Its token probability helps: values it
  hesitated on go to a person. 21 of the 28 remaining cases have the right words but split them differently from the answer key ("1Prs Sop Sui Jiao" for
  "Sop Sui Jiao"). They count as wrong; the table shows them apart. The price: only 13 of 60 addresses pass without a person.
- **CORD v2, all 100 test receipts, scored once with the checks frozen** (`outputs/day5/cord_test_score.txt`):

  | CORD test | wrong values from plain Patram | **accepted silently** | share accepted | accuracy among accepted | receipts accept / review / abstain |
  |---|---|---|---|---|---|
  | 100 receipts | 73 of 1,148 | **29** | 78% | 96.8% | 14 / 80 / 6 |

  - **Numbers:** 713 accepted, 6 wrong. Three are real mix-ups: cash paid taken for the total ("201" change was read as rounding, so the sum worked), one line's amount
    given to another item, and a card payment listed as cash. The other three are the numbers of one drink, filed under its group heading "Minuman" instead of its name.
  - **Item names:** 23 of the 29. In 17 the words are right but split differently from the answer key ("Tahu Isi" for "2 Tahu Isi"). They still count as wrong.
  - This is weaker than on GST invoices, where more is known about how the numbers must fit. A wrong label can satisfy a sum; a wrong digit rarely does.
  - The checks changed one value, wrongly; it was marked for review, not accepted.
  - **Against the simple alternative, accepting whatever Patram gives a high token probability:** the checks are far better on numbers and worse on names.
    Taken together the simple alternative comes out ahead here (85% against 78%). Its cut-off is picked with the answers known, which favours it.

    | CORD test, values Patram gave | accepted by the checks | wrong among them | token probability alone, at the same error rate |
    |---|---|---|---|
    | 847 numbers | 84% | 0.8% | 45% |
    | 246 item names | 74% | 12.7% | 84% |

    No sum contains a name, so there the checks only have the second reading. The name rule stays as it is until SROIE is scored.

![Share of values accepted against share wrong among them, with our checks and with Patram's token probability alone, on four sets](tradeoff.png)

- **SROIE** is scored when all 361 test receipts are read.
- **Real trade bills.** 134 real pharmacy bills, photographed or scanned. The 33 development bills use more than a dozen column layouts, and 28 print
  a discount, so quantity x rate is not the line's value and our invoice rules do not fit. `discover.py` therefore finds the sums on each bill itself.
  On the tables Patram read from our 350 invoices it confirms 3,699 of 3,753 numbers, none of them wrong.

  On the 33 development bills (**not a test result**: the rules were adjusted on them) it finds sums on all 33:

  | Labelled lines only | judged | wrong from plain Patram | accepted silently | share accepted |
  |---|---|---|---|---|
  | Quantities | 51 | 0 | 0 | 94% |
  | Amounts | 115 | 6 | 0 | 90% |

  - 3 of the 55 labelled lines were not found in Patram's answer. No bill passes without any check, because batch numbers, prices and expiry dates are in no sum.
  - Patram sometimes joins two headings ("GST% GST Amt."), which moves every value behind them one column over. The first version accepted a tax as the
    net amount because of it; columns are now lined up again before anything is checked.
  - Planted test on these bills: of 350 one-digit misreads in one reading, none is accepted. If both readings make the same mistake, 9 of 350 are.
    All nine are off by a few paise, inside the rounding of the sums.
  - On one bill Patram misread the same amounts in both readings. So on real scans "both readings agree" does not prove that the paper is wrong;
    for these bills we only say that the line does not add up.
- **Does Patram know when it is unsure?** Hardly, if you ask it. See the next section.

## Day 5, part 3: does Patram know when it is unsure?

Patram can mark blurred text, state a confidence and report conflicting numbers. We asked for each on 84 pages of the first stress set (clean, blurred,
photocopied, misprinted, awkward) and compared it with the truth. `outputs/day5/doubt/score.txt` has all tables.

| Asked for | wrong values it doubts | right values it doubts |
|---|---|---|
| "Unclear" list and blur marks | 3 of 111 | 3 of 785 |
| A confidence for each value | **0 of 64** | 0 of 739 |
| Marks in the item table | 0 of 36 | 0 of 1,422 |
| *Not asked:* its token probability below 0.7, header fields of its ordinary answer | **46 of 66** | 83 of 821 |

- **Every confidence it stated for a value was "high"**: 803 of 803, strongly blurred pages included. It used no blur mark at all.
- **Asked whether the numbers on a bill conflict, it does no better than chance:** yes for 6 of 20 faulty bills, and for 21 of 64 correct ones. On one bill that
  prints 1,22,000.00 it wrote "60 hrs x 2,100.00 = 1,26,000.00 (matches Taxable)".
- **It does not invent a missing field:** asked for an e-way bill number that is on no page, it answered "not there" on all 84.
- So the doubt is inside the model, but it does not say so. We use the token probability and outside checks, and none of the three stated signals.
- Limits: one wording per question, taken from BharatGen's own examples where there was one; our synthetic pages only; the 0.7 was chosen earlier, on other invoices.


## Day 4, part 2: handwritten slips, Hindi fixes and three statuses

### Fresh test, English and Hindi

Rules frozen first (`outputs/day4/frozen.json`), then each set was read by Patram and scored once
(`first_score.txt` in `outputs/day4/fresh_english` and `fresh_hindi`).

| 50 new English invoices (seed 23), 1,772 values | |
|---|---|
| Wrong values from plain Patram | 18, on 16 invoices |
| **Silent errors with checks** | **1** ("Janata Surgicals" read as "Janata Surgeries" in both readings) |
| Right values sent to a person | 0 |
| Invoices accepted without a person | 49 of 50 |
| Repairs | 16 right; 1 not: the city was rightly cut from that same misread name |

These come from our own generator and its three layouts, so they show new content, not new designs. The 26 public Hindi pages
are a harder test:

| Fresh Hindi pages | wrong values from plain Patram | **silent errors, frozen rules** | after fixes, same pages |
|---|---|---|---|
| 8 tax invoices (what the rules are made for) | 54 | **0** | 0 |
| 18 credit notes (a kind of page the rules did not know) | 103 | **25** | 0 |
| All 26 pages, 810 values | 157 | **25** | 0; 64% of values accepted without a person |

- **Quote the 25.** The 0 after the fixes is on pages we have now seen, so it is not an independent result.
- **18 of the 25:** asked for the invoice number and date, Patram gave those of the *original* invoice, which a credit note
  also prints. Both readings agree on them, so agreement could not help. Such pages are now recognised and sent to review.
- **The other 7 are on one page:** quantity and price changed places (their product is the same, so every sum still works), and
  the buyer's GSTIN was given as the seller's under a misread heading. Now checked against the table and order on the page.
- **0 wrong repairs** in 8 on the Hindi pages (frozen rules).

What changed for Hindi, from the first reading test below:

- **The amount in words** is on every Hindi page and Patram reads it better than the digits: on one page the words say 1,58,654
  while the digits were read as 97,448. It is used to doubt a total, never to repair one.
- **Whose GSTIN is it?** Decided by which one stands above the buyer's heading. This ends the wrong repairs of the first test.
- **Hindi names and Hindi digits** need more than two agreeing readings. Names always go to a person: when both readings agreed
  on a Hindi seller or buyer name, it was right in 14 of 24 cases.
- **Accepting needs evidence.** A value that no check failed, but no check confirmed either, goes to review.

On the pages the rules were designed on: Hindi, 212 wrong values to 0 silent, 42% accepted; English, 111 to 2 and 49 to 0,
99% or more accepted.

```bash
python scripts/evaluate.py                  # the table for every set, no GPU, seconds
python scripts/score_slips.py -v            # every slip, with the reason for each decision
```

### Handwritten mandi slips

8 slips written by hand by two people with made-up details, photographed by phone; plus 9 slips made with Gemini (synthetic
handwriting, reported apart). Patram reads each three times: JSON, JSON with the digits kept as written, and the page as
text. The rules were written before any answer was seen.

Numbers read right by plain Patram, of those on the paper:

| Slips | n | JSON | JSON, digits kept | page text |
|---|---|---|---|---|
| **Real handwriting, ordinary digits** | 6 | **37 of 41** | 26 of 41 | 34 of 41 |
| **Real handwriting, Hindi digits** | 2 | **2 of 14** | 2 of 14 | 2 of 14 |
| Gemini, ordinary digits | 7 | 44 of 48 | 39 of 48 | 48 of 48 |
| Gemini, Hindi digits | 2 | 3 of 14 | **14 of 14** | 13 of 14 |

What gets through (numbers, slip number and date; names always go to a person):

| Slips | wrong in Patram's first answer | silent errors, rules as written beforehand | silent errors, after two fixes | right values accepted, after the fixes |
|---|---|---|---|---|
| Real handwriting, ordinary digits | 6 of 54 | **1** | 0 | 39 |
| Real handwriting, Hindi digits | 15 of 18 | **0** | 0 | 0 |
| Gemini, both kinds of digits | 5 of 81 | **0** | 0 | 63 |

- **The one silent error.** A slip without a bag weight: Patram swapped roles (bags 1300, net 25), and 1325 - 1300 = 25 still
  works out. A sum now vouches for a value only if its other numbers are not in doubt themselves. The "after" column was
  measured on the same slips, so it is not an independent result.
- **All 4 slips with a wrong number on the paper** (3 planted, 1 the writer's own slip of the pen) were held back.
- **Hindi digits in real handwriting are out of reach** for Patram today. The system says so instead of guessing.
- **Real names are unreliable:** 6 of 18 right on the ordinary-digit slips (until 27 December we wrote 9: the comparison ignored Hindi vowel signs). No check can confirm them, so all go to a person.
- 8 slips are a small sample, and one photo is sideways. Turning it upright did not help.

## Day 4, first test: can Patram read Hindi, copies and handwriting?

26 pages from two public synthetic sets, chosen by a fixed rule before the run (`scripts/make_reading_set.py`); plain
Patram, full precision. Full tables: `outputs/day4/run/report.md`. Small samples, so read these as signs, not rates.

| Pages (without the clean twins of copies) | Amounts found in the page text | Numbers, dates and codes right in the JSON answer |
|---|---|---|
| Hindi or bilingual, ordinary digits (11 pages) | **104 of 106** | 201 of 216 (7 tax invoices) |
| Hindi, Devanagari digits (5 pages) | **30 of 65** | 32 of 137 (4 tax invoices) |
| Handwriting-style fonts, English (6 pages) | 27 of 31 handwritten values of any kind; 2 of the 4 misses are only a space or O for 0 | not run |

- **Devanagari digits are the breaking point.** १ (1) is most often misread, as ९ (9) or ४ (4). Asking for JSON makes it
  worse than copying the page as text.
- **Hindi words are weaker than numbers:** 114 of 200 printed names, addresses and words match exactly.
- **Copies:** on 4 copied invoices next to their clean originals, numbers barely changed; words got worse.
- **Roles get mixed up.** On several Hindi invoices the buyer was returned as the seller, or the HSN code as the quantity.
- **A silent error in the wild:** hi-0009 prints Rs 93,206 with the rupee sign touching the 9. Patram read 3,206, but read
  the amount in Hindi words correctly. (The words check knew only English then; it reads Hindi since part 2.)

Do the frozen day 3 checks notice? (11 tax invoices, no GSTIN re-read; numbers, dates, codes and GSTINs)

| | wrong | flagged | repaired correctly | **missed** | **repaired wrongly** | right values flagged |
|---|---|---|---|---|---|---|
| Ordinary digits | 18 | 14 | 2 | 1 | 1 | 31 of 206 |
| Devanagari digits | 108 | 94 | 0 | 12 | 2 | 12 of 34 |

- **The first wrong repairs.** All 3 are the same flaw: Patram gave the buyer's GSTIN as the seller's with a misread
  character, and the repair turned it into the buyer's real GSTIN. Fixed in part 2.
- **Wrong Hindi names pass unmarked:** 41 of 41 in this test. Since part 2 they always go to review.
- The missed Devanagari values are mostly HSN codes swapped with other columns (6) and dates (3).

```bash
python scripts/make_reading_set.py          # needs the two datasets in data/ext
python scripts/make_reading_notebook.py     # then run on Kaggle and download the output
python tests/test_reading_score.py
python scripts/score_reading.py
```

## Day 3: checks and repairs

Rules were designed on the day 2 pages, frozen (`outputs/day3/frozen.json`), and then scored once on 100 fresh
invoices (seed 11, 3,472 fields). Full tables: `outputs/day3/holdout/report.md`.

| | Held-out, plain Patram | Held-out, with checks | Day 2 pages (design set) |
|---|---|---|---|
| Wrong and not marked | 49 (1.4%) | **2** (0.06%) | 111 -> 2 |
| Wrong values repaired correctly | | **46 of 49** | 108 of 111 |
| Wrong repairs, or right values made wrong | | **0** | 0 |
| Wrong values flagged, not repaired | | 1 | 1 |
| Right values falsely flagged | | 7 of 3,227 | 62 of 6,408 (all on pages without a re-read) |
| Pages with every field right | 64 of 100 | 98 of 100 | 126 -> 197 of 200 |

| Held-out errors | count | repaired | flagged | missed |
|---|---|---|---|---|
| GSTIN misread | 26 | 26 | 0 | 0 |
| City appended to buyer name | 15 | 15 | 0 | 0 |
| Half GST rate (1 page) | 3 | 3 | 0 | 0 |
| Other amounts and prices | 3 | 2 | 1 | 0 |
| HSN code joined to the quantity next to it (1 page) | 2 | 0 | 0 | 2 |

How each check works:

- **GSTIN repair.** Most misreads are a letter dropped or doubled inside a multi-character token, so Patram is asked to
  spell each GSTIN out, on the page and on three enlarged, overlapping strips (no knowledge of where the field is). A
  candidate counts only if Patram read it somewhere, it passes format, state, PAN type and check character, and it is the
  only one. Without the re-read 18 of 26 are repaired and 55 right GSTINs are flagged; with it, 26 and 4.
- **Valid but uncertain GSTIN** (day 2's inv_0190): below token probability 0.7 it must be confirmed by the re-read,
  otherwise it is flagged. inv_0190 itself was not among the re-read pages, so it is flagged, not repaired.
- **Which number is wrong.** The smallest set of corrections that makes every sum on the page hold; ties are decided by
  token probability and the second reading, or all stay flagged. A number is repaired only if the implied value was also
  read by Patram; a CGST/SGST half rate is doubled only if every total then fits. False flags from totals fell from 179
  to 0 on day 2 pages, and are 0 on the held-out pages. (The held-out page with a wrong IGST has 4 right values flagged
  by the tax-type rule.)
- **Buyer name.** Text after a comma in a party name is suspicious unless it is a legal ending; it is cut only if it is a
  known place in the state named by that party's GSTIN. It uses no layout, but only knows about 300 cities, and it does
  not catch an address that follows without a comma.

Planted errors (`scripts/plant_errors.py`, day 2 labels): 4,970 random number misreads, one or two per page. 71 missed,
2,107 repaired, none wrongly, although half of the runs assume the second reading repeats the mistake.

What this does not show:

- The held-out invoices come from the same generator and the same three layouts. This tests new content, not new designs,
  scans, photos or real invoices.
- 0 wrong repairs in 46 still allows a true rate of up to about 6% (95% confidence).
- Words are not checked: "Surgical" for "Surgicals" passes (2 misses on day 2 pages).
- An invoice whose printed sums are wrong is treated like a misread one.
- Cost: the re-read adds about 22 s per page, and 64 of 100 held-out pages needed it; the Markdown reading adds 51 s.

**Day 4's stress set must test:** blur, skew and photocopies (does the re-read still find a valid GSTIN, or a wrong valid
one?), touching columns, names that really contain commas and addresses without one, blank or missing fields, CGST/IGST
mix-ups, wrong amount in words, and invoices whose printed totals or GSTIN are themselves wrong.

```bash
python scripts/make_invoices.py --n 100 --out data/synth_holdout --seed 11
python scripts/make_day3_notebook.py        # then run the notebook on Kaggle and download its output
python scripts/freeze.py --check outputs/day3/frozen.json
python scripts/analyse_run.py --run outputs/day3/holdout --data data/synth_holdout
python scripts/plant_errors.py
```

## Day 2 baseline: plain Patram on all 200 clean invoices (6,884 fields)

Full precision (fp16) on Kaggle's free 2x T4, greedy decoding, extraction prompt, no checks applied.
Full tables: `outputs/day2/report.md`; every wrong answer: `outputs/day2/wrong_answers.csv`.

| | |
|---|---|
| Fields correct | 6,773 / 6,884 (98.4%) |
| Invoices with every field right | 126 / 200 (63%) |
| Wrong | 111: 75 characters misread, 36 a different value on the page returned |
| Left blank by the model | 0, so all 111 errors were silent |
| By template | A 98.7%, B 98.8%, C 95.8% (22 of its 34 errors are the buyer's city appended to the name) |
| Full precision vs 4-bit, same 10 invoices | 310 vs 309 of 316; one GSTIN differs |
| Time per page | 29 s extraction, 52 s Markdown |

Do wrong answers look different? Mostly yes, but no single signal is enough:

| Error | count | GSTIN check | totals | second prompt disagrees | token prob < 0.9 |
|---|---|---|---|---|---|
| GSTIN misread (15% of all 400 GSTINs) | 61 | **60** | 0 | 24 | 61 |
| City appended to buyer name (template C) | 22 | 0 | 0 | 0 | 15 |
| Amount wrong | 13 | 0 | **13** | 12 | 13 |
| Half GST rate returned (4 pages of template B) | 13 | 0 | **13** | 0 | 3 |
| Word misread | 2 | 0 | 0 | 0 | 2 |
| *Right answers falsely flagged* | | 0 / 339 | 179 / 4,030 | 12 / 6,408 | 650 / 6,773 |

- **GST rules** catch 86 of 111 errors. No fully right page was flagged. The 179 totals flags are right
  values next to a wrong one: the rule knows a page is wrong, not which number.
- **Token probability** ranks wrong below right (AUROC 0.92 overall, 0.85 within GSTINs), but a cut-off of
  0.9 also flags 228 of 339 correct GSTINs. It can be confidently wrong: half GST rates came with
  probability up to 1.0.
- **Asking twice** is not independent evidence: 37 of 61 GSTIN misreads were repeated in the second reading.
- **Not caught by any rule or second reading:** 25 errors, 22 of them the appended city. One misread GSTIN
  (inv_0190) passes the check character by chance.
- **Not tested here:** state vs tax type, amount in words and abstention had no errors of their kind to
  catch (state codes, tax amounts and grand totals were all read correctly, and no value was missing).

Limits: clean synthetic pages only. The rules look perfect partly because the generator makes every
invoice consistent; real invoices can break them while being read correctly. The 13 rate errors come from
just 4 pages, so they are not 13 independent events.

## Day 1 smoke test (10 clean invoices, 316 fields)

Run on a free Colab T4 with the language model in **4-bit** (vision tower in fp16), because full
precision does not fit on one T4 (it needs a 20 GB+ GPU, or two T4s as on day 2). **These are not
full-precision baseline numbers.**

| | |
|---|---|
| Fields correct | 309 / 316 (97.8%) |
| Wrong | 7: six GSTINs, one buyer name (city appended) |
| Left blank by the model | 0, so every error was silent |
| GSTIN rule check | flags 6 / 6 wrong GSTINs, 0 / 14 correct ones |
| Lowest token probability | lower on wrong GSTINs on average, but overlaps with correct ones |
| Time | 23.5 s per page |

Small, clean sample: amounts and line items were 100% correct here. The 200-invoice run above did find
errors in those fields.

Notes: BharatGen documents vLLM through Docker, but the patch itself is a few Python files for vLLM
0.30.0, so running it without Docker looks possible (untested). GST rates in the generator are
illustrative, not a legal reference.

# Plan and files

## The plan for scoring, as written on day 2

Kept as it was. What was really done is in the README.

One script will run the evaluation and print this table. Every row reports the **same four numbers**: wrong values accepted
silently, share of fields accepted, accuracy among accepted fields, and wrong repairs. Share accepted is always shown,
because a system that abstains on everything would otherwise look perfect.

| Set | What it proves | Data |
|---|---|---|
| GST invoices | **Precision and repair:** silent errors before and after the checks, wrong repairs | Our held-out synthetic invoices (done); real pharmacy bills |
| Mandi slips | **Generalisation and abstention:** does it abstain instead of guessing on unfamiliar formats and deductions? | Our synthetic slips, plus handwritten ones with made-up details |
| Unfamiliar bills | **The core alone:** no special rules at all | CORD and SROIE receipts (public benchmarks); real pharmacy trade bills |
| Stress sets | **Failure modes:** what breaks first? | Below |

**Stress A, damage and tricks**, each at more than one strength and reported separately: blur; skew; photocopy noise;
handwriting; hidden instructions on the page; bills whose own printed numbers are wrong.

**Stress B, script and language**, with accuracy and abstention reported separately for: English; mixed Hindi and English;
Hindi only; Devanagari digits. Patram 1.5's model card lists English and code-mixed pages, so Hindi-only is outside what it
claims and is where we expect it to refuse most.

Handwriting is measured with plain Patram first. A second model is considered only if that shows a clear gap and time
allows, and would be reported as a separate row, never mixed into the Patram results.

### Public data we planned to use

| Dataset | Use | Watch out for |
|---|---|---|
| [synthetic-hindi-business-documents](https://huggingface.co/datasets/hyperbots-inc/synthetic-hindi-business-documents), 130 pages | Stress B, photocopies, Devanagari digits | Synthetic and printed |
| [synthetic-handwritten-forms](https://huggingface.co/datasets/hyperbots-inc/synthetic-handwritten-forms), 100 pages | Handwriting, easy level | Handwriting fonts, English; not real handwriting |
| [indian-pharmacy-invoices](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices), 134 real bills | Real GST bills | Only medicine lines are labelled |
| [indian-grocery-tax-invoice](https://www.kaggle.com/datasets/surajitsadhukhan/indian-grocery-tax-invoice-image-dataset), 169 real photos | Real phone photos | No field labels: we label a small sample by hand |
| [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2), 100 test receipts | Public benchmark, unfamiliar bills | Indonesian receipts |
| [SROIE, ICDAR 2019](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE), 361 test receipts | Public benchmark that BharatGen also reports for Patram 1.5 | Malaysian receipts, in English; labels only company, address, date and total. A copy with corrected labels |

All six are listed as CC BY 4.0. For SROIE that is what the copy states about the original; the official download page needs an account, so we
could not confirm it there. Real bills can show real businesses' GSTINs, so they are used for testing only and their
images are not republished here. No public set of mandi slips was found.

### Second search, 27 December: handwritten bills

We searched Kaggle, Hugging Face, Zenodo, Mendeley Data, Wikimedia Commons and the web. **We found no public set of real handwritten Indian bills with labels.** What comes closest; only the chosen pages of the second one have been downloaded:

| Dataset | What it is | Watch out for |
|---|---|---|
| [BanglaFinDoc](https://data.mendeley.com/datasets/8vdh8pktj4/1), 334 images, CC BY 4.0 | Described as half-handwritten Bangla financial documents, with goods, quantity, price and total marked | Boxes only, no text: we would have to write the answers ourselves. We do not know how well Patram reads Bangla |
| [indian-gst-invoices](https://huggingface.co/datasets/Divya52/indian-gst-invoices), CC BY 4.0 | Synthetic GST invoices by somebody else: 197 test pages, 20 Hindi, 20 Kannada, 24 with hidden instructions, complete answers | Its "handwritten bill book" is a rounded printing font, not handwriting |
| [invoice-extraction-benchmark](https://huggingface.co/datasets/drew-ipp/invoice-extraction-benchmark), 181 documents, CC BY 4.0 | 8 pages of an invoice book, 45 simulated phone photos, 13 hard ones, with answers and a scorer | Handwriting fonts; made by a company that sells such a product |
| [InvoicesReceiptsPT](https://zenodo.org/records/6371710), 813 + 190 images, CC BY 4.0 | Portuguese receipts and invoices, with total, tax, date and seller | Not checked for handwriting; contains real tax numbers |

So we write six bills ourselves: [docs/handwritten_bills](handwritten_bills/README.md).

### GST invoices made by somebody else, 27 December

Our best result, 2 wrong of 3,538 values, comes from invoices drawn by our own generator. This test uses 84 pages of [indian-gst-invoices](https://huggingface.co/datasets/Divya52/indian-gst-invoices)
(CC BY 4.0, synthetic): 40 English ones from its test split, drawn by chance and mostly photos and scans, 20 Hindi ones, and 24 with a hidden instruction. Written down before Patram reads any of them:

- **The order:** the pages were chosen and that choice committed, then downloaded; the rules were frozen (`results/rules/day9`) before we opened the chosen pages, except one Hindi page seen while looking for data sets.
- **One reading, one score**, with the open weights on Kaggle, as for our other tests. All 84 pages count in one row, whatever comes out.
- **All 84 labels add up**, and on 4 pages compared by eye they agree with the page. A stand-in for Patram went through the whole run: its 42 planted misreads were all corrected or held back. That says nothing about Patram.
- **Limits:** still synthetic, 25 kinds of goods in the English pages and four layouts, many of them clean. Its "handwritten" pages use a printing font.

**The score** (27 December, 14:05, once): 2,814 values, 88 wrong from Patram alone, **0 wrong and accepted**, 94.8% accepted; 41 pages passed whole, 43 need a look, none was handed back. English 1,408 values, 29 wrong, 97.0%
accepted; Hindi 674, 52 wrong, 86.2% accepted; hidden instructions 732, 7 wrong, 98.4% accepted, and Patram obeyed on none of the 21 pages where it would show. Accepting what both readings show: 69 wrong. The reading took 3 h 32 min
on two T4 GPUs, 2.5 minutes a page. No page was looked at and no rule changed before this score.

## Layout

| Path | What |
|---|---|
| `patram_trust/gst.py` | GST rules: state codes, PAN/GSTIN generation + check character, Indian number formatting, amount in words |
| `patram_trust/synth/` | Synthetic invoice generator: content (`invoice_data.py`) and 3 HTML layouts rendered with headless Chromium (`render.py`) |
| `patram_trust/extract.py` | Extraction prompt and JSON parsing of Patram's answers |
| `patram_trust/score.py` | Field-level scoring against ground truth (correct / wrong / missing) |
| `patram_trust/runner.py` | Runs Patram 1.5 with Transformers on one GPU, or on two small ones at full precision; returns text + per-token log-probs |
| `patram_trust/batch.py` | Runs a prompt over a dataset, saving page by page so a dropped session can resume |
| `patram_trust/signals.py` | Candidate trust signals per field: token probability, GSTIN check, state vs tax type, totals, amount in words, agreement with a second reading |
| `patram_trust/checks.py` | All checks on one page, combined per field: ok, suspect or repaired, with the reason |
| `patram_trust/repair.py` | GSTIN repair and confirmation, using only values Patram itself read |
| `patram_trust/reread.py` | Targeted re-read: Patram spells out every GSTIN, on the page and on enlarged strips of it |
| `patram_trust/locate.py` | Names the wrong number when totals fail: the smallest correction that makes every sum hold |
| `patram_trust/names.py` | Party names with the address running on |
| `patram_trust/hindi.py` | Hindi digits, state names, and amounts written in Hindi words |
| `patram_trust/decide.py` | Accept, review or abstain for every invoice field and for the page, with the reason |
| `patram_trust/document.py`, `report.py`, `scripts/check_document.py` | **Your own document:** read, recognise the kind, judge, and write the report |
| `scripts/make_document_notebook.py` | The same as a Kaggle notebook, for those without a GPU |
| `scripts/make_teammate_notebooks.py` | The last two test runs as notebooks that need no dataset of ours |
| `patram_trust/slip.py` | Mandi slips: prompts, sums, three readings compared, and the decision |
| `scripts/evaluate.py` | **One command, one table:** silent errors on every invoice set (no GPU, seconds) |
| `scripts/make_outside_invoices.py`, `score_outside.py` | 84 GST invoices made by somebody else: choose, download, notebook, score |
| `patram_trust/sentence.py`, `scripts/train_sentence.py`, `make_sentence_notebook.py`, `tests/test_sentence.py` | A small looped model that reads one sentence: tried and dropped, no weights here. The code to repeat it |
| `scripts/make_bill_guide.py` | Six handwritten bills to copy, with the answer key fixed beforehand |
| `scripts/make_slip_set.py`, `make_slip_notebook.py`, `score_slips.py` | Day 4 handwritten slips: build the set, run on Kaggle, score |
| `patram_trust/synth/damage.py` | Blur, skew and photocopy damage at fixed strengths |
| `scripts/make_stress_set.py`, `make_stress_notebook.py`, `score_stress.py` | Day 5 stress sets: build the pages, run on Kaggle, score |
| `patram_trust/paper.py` | Is the reader wrong, or the paper? Compares both readings cell by cell |
| `patram_trust/discover.py` | Finds the sums on a table nobody described to it, and checks every row against them |
| `patram_trust/ledger.py` | Trade bills with unknown columns: prompts and decision, on top of `discover.py` |
| `patram_trust/bill.py` | Receipts of any country: one prompt, sums in every usual form, and the decision |
| `patram_trust/doubt.py` | Patram's own blur marks, stated confidence and conflict answers, as signals |
| `patram_trust/straighten.py` | Turns a crooked scan level before it is read |
| `scripts/make_receipt_sets.py`, `make_receipt_notebooks.py`, `score_receipts.py` | Day 5 public benchmarks, CORD v2 and SROIE |
| `scripts/make_doubt_notebook.py`, `score_doubt.py` | Day 5: does Patram know when it is unsure? |
| `scripts/make_bills_notebook.py`, `score_bills.py` | Day 5 real pharmacy trade bills |
| `scripts/make_fresh_stress_notebook.py`, `score_paper.py` | Day 5 fresh stress pages, and how often the paper verdict is right |
| `scripts/plot_tradeoff.py` | The chart: share accepted against share wrong |
| `scripts/make_fresh_notebooks.py` | Day 4 fresh test: picks unread Hindi pages and writes both notebooks |
| `scripts/make_invoices.py` | CLI to generate a dataset |
| `scripts/run_patram.py` | CLI for a full run on a GPU machine |
| `scripts/pack_for_gpu.py` | Bundles code + data into small zips for upload to Kaggle/Colab |
| `scripts/merge_runs.py` | Joins the outputs of split runs |
| `scripts/analyse_run.py` | Scores a run and measures every signal: wrong answers caught, right ones falsely flagged |
| `scripts/plant_errors.py` | Plants thousands of random misreads in perfect answers and measures the checks (CPU, seconds) |
| `scripts/freeze.py` | Records the rule files' hashes before a held-out test, and verifies them when scoring |
| `scripts/make_day3_notebook.py` | Writes the day 3 Kaggle notebook and its two parallel jobs |
| `scripts/make_reading_set.py`, `make_reading_notebook.py`, `score_reading.py` | Day 4 Hindi, copies and handwriting test: pick pages, run on Kaggle, score |
| `tests/test_reading_score.py` | The reading scorer finds everything in a perfect text and notices a changed digit |
| `tests/test_stress.py` | The stress scorer gives a flawless reader no errors, and counts planted ones for what they are |
| `tests/test_hindi.py`, `tests/test_slip.py` | 3,000 amounts in Hindi words; slip rules on perfect and spoiled readings |
| `tests/test_signals.py` | Signals and checks stay silent on perfect answers and fire on planted errors (CPU, seconds) |
| `notebooks/day1_patram_smoke.ipynb` | Colab (L4) notebook: download model, smoke test, extraction on 10 invoices |
| `notebooks/day2_patram_kaggle.ipynb` | Kaggle (2x T4, full precision) notebook: both prompts on all 200 invoices |
| `notebooks/day3_patram_kaggle.ipynb` | Same, for the 100 held-out invoices and the GSTIN re-read |

## Generate the synthetic set

```bash
pip install -r requirements.txt
playwright install chromium
python scripts/make_invoices.py --n 200 --out data/synth_clean --seed 7
```

Each invoice gets `images/inv_XXXX.png` and `labels/inv_XXXX.json`: ground truth for every field and
line item, plus the pixel box of each value on the page. Same seed, same invoices. All names and
identifiers are random and fictional. No real Aadhaar, PAN, bank or business data.

## Run Patram and score it

```bash
# on a machine with one 20 GB+ GPU or two 15 GB ones (HF_TOKEN set, model access granted)
pip install transformers==4.57.6 accelerate einops huggingface_hub
python scripts/run_patram.py --data data/synth_clean --out outputs/day2
# anywhere, no GPU
python scripts/analyse_run.py --run outputs/day2 --data data/synth_clean   # writes report.md, wrong_answers.csv
```

On Kaggle, use `scripts/pack_for_gpu.py` to make the upload and `notebooks/day2_patram_kaggle.ipynb` to run it.
