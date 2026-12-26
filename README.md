# Zero silent errors

**Patram 1.5 reads a bill. Checks around it say which numbers can be trusted, which a person must look at, and why.**

Entry for the Patram Innovision Hackathon by BharatGen, Track 3, "Zero silent errors". [Two-page write-up](docs/writeup.pdf) · [What got through, and why](docs/failures.md) ·
[Lab notes, day by day](docs/lab-notes.md)

Small businesses in India copy numbers from paper bills by hand or with AI. A wrong digit looks just like a right one, so nobody notices until it costs money.
Here every value gets a status, **accept**, **review** or **abstain**, with the reason, so a person looks only at what is doubtful. Patram is used as it is, with no
fine-tuning and no second model. "Zero" is the aim, not a claim: we count and publish what still gets through.

![The demo: a bill, what Patram read, what the checks decided, and 100 planted misreads](docs/demo.png)

## Try it, no GPU needed

```bash
python scripts/demo.py                  # settle a bill and save it to Excel or Tally, or change what Patram read and see whether it is caught
python scripts/evaluate.py --check      # compute every result again from Patram's saved answers, in seconds
```

Both need only Python 3.12 or newer, nothing to install. For your own bills see [below](#check-your-own-document); `python scripts/smoke_test.py` first tells you whether this computer is ready.

## Results

Every test was scored **once, with the rules frozen before Patram read its pages** (`scripts/first_scores.py` runs those frozen rules again):

| Test, first score | values | wrong from Patram alone, with no warning | wrong and accepted with our checks | accepted without a person | right among accepted |
|---|---|---|---|---|---|
| 100 + 50 clean GST invoices, synthetic | 5,244 | 67 | **3** | 99.8% | 99.9% |
| 142 stress pages: blur, skew, photocopies, hidden instructions, misprints | 4,825 | 176 | **29** | 94.3% | 99.4% |
| 60 fresh stress pages, strongest damage, after changing the rules | 1,788 | 96 | **8** | 88.4% | 99.5% |
| 26 Hindi invoices and credit notes, public | 810 | 157 | **25** | 67.5% | 95.4% |
| 100 CORD v2 test receipts, public benchmark | 1,148 | 73 | **29** | 77.9% | 96.8% |
| 361 SROIE test receipts, public benchmark | 1,444 | 116 | **35** | 71.4% | 96.6% |
| 100 new GST invoices, each a different one, final rules | 3,538 | 144 | **2** | 91.8% | 99.9% |
| 250 new receipts from the unused training parts of CORD and SROIE, final rules | 2,221 | 137 | **54** | 83.3% | 97.1% |
| **All** | **21,018** | **966** | **185** | **90.1%** | **99.0%** |
| 101 real pharmacy bills, 44 layouts; labelled medicine lines only | 628 | 31 | **6** | 90% | 98.9% |

**Against simpler methods**, on the same answers of Patram (`python scripts/rigour.py`):

| The two tests of the final rules | 100 new invoices: accepted | wrong among them | 250 new receipts: accepted | wrong among them |
|---|---|---|---|---|
| Patram alone, everything accepted | 100.0% | 144 | 96.9% | 137 |
| Accept what both readings show | 95.8% | 68 | 94.2% | 122 |
| Accept by token probability, cut-off set to our share of errors | 0.0% | 0 | 82.3% | 53 |
| **Our checks** | **91.8%** | **2** | **83.3%** | **54** |

On invoices nothing simpler comes close. On receipts token probability alone does as well as we do. Asking Patram itself whether a bill adds up, step by step, found 5 of 12 misprinted bills and blamed 4 of 10
correct ones; our arithmetic found 12 and blamed none, on bills it had seen before.

- **Final rules, new invoices:** 2 of 144 misreads got through. Accepting whatever both readings show would let 68 through. Token probability alone cannot do it: even among the values Patram
  is surest of (21% of all) 3 are wrong. Both that got through were our own repairs of a badly blurred GSTIN; that is fixed (see the log).
- **Final rules, new receipts:** of the 54, 40 are not misread: 32 names cut elsewhere than in the answer key, 8 errors in the key. 13 are the right value in the wrong place, 1 is a misread.
- **Real bills, checked by eye:** of the 31 disagreements with the labels, 25 are real misreads and 6 are gaps or errors in the labels. The checks sent 22 of the 25 to a person,
  corrected 2 and let **1** through. All 10 misread quantities were caught, several of them hidden under a pen tick.
- **Reading twice is weak evidence.** When Patram is wrong, its second reading often repeats the mistake: on five real bills it showed the same wrong number twice, so the bill seemed
  not to add up although the paper was right. We say "does not add up" there, not "the bill is wrong".
- **Hidden instructions:** 20 pages told AI readers to report something else. Patram obeyed on none.
- **Bills that are wrong on the paper (synthetic):** all 30 fresh ones were held back, 24 with the right explanation; none of 30 correct ones was blamed.
- **Asked whether it was unsure, Patram did not know:** it marked 3 of 111 wrong values. Its token probability is a better sign, sums are the best.
- **Where a simpler method won:** in the first scores of both receipt benchmarks, accepting whatever has a high token probability accepted more at the same error rate (CORD 85%
  against our 78%, SROIE 82% against 71%). On CORD's numbers our checks were far ahead (84% against 45%); names and addresses, which no sum contains, tipped the balance.
  So we changed who decides those: see the next section.
- **Weak spots:** codes, dates and names are in no sum. A misread that appears in both readings passes there. [All 185, by cause](docs/failures.md).
- **What the 185 are:** 113 names, descriptions and addresses, 39 GSTINs, invoice numbers, dates and HSN codes, and 33 amounts, prices and quantities.

![Share of values accepted against share wrong among them, with our checks and with Patram's token probability alone, on five sets](docs/tradeoff.png)

*The chart uses today's rules. All five sets have been seen since their first score, so quote the table.*

## How sure are these numbers?

`python scripts/rigour.py` (10 seconds, no GPU) uses the frozen rules and draws whole documents again, because the values of one page are not independent.

| First scores, 95% range | accepted without a person | right among accepted | Patram's wrong values stopped |
|---|---|---|---|
| All 1,007 documents | 90.1% (89.1 to 91.0) | 99.0% (98.8 to 99.2) | 80.8% (77.3 to 84.0) |
| 100 new GST invoices, final rules | 91.8% (88.5 to 94.5) | 99.9% (99.8 to 100.0) | 98.6% (96.3 to 100.0) |
| 250 new receipts, final rules | 83.3% (80.3 to 86.1) | 97.1% (95.9 to 98.1) | 60.6% (51.9 to 69.5) |
| CORD v2 test, 100 receipts | 77.9% (71.4 to 83.8) | 96.8% (94.6 to 98.6) | 60.3% (43.4 to 79.3) |
| SROIE test, 361 receipts | 71.4% (69.0 to 73.9) | 96.6% (95.4 to 97.6) | 69.8% (61.9 to 78.0) |

**What each check adds.** One check at a time stops objecting:

| | GST invoices, first four tests: accepted | wrong | 100 new invoices: accepted | wrong | CORD and SROIE test: accepted | wrong | 250 new receipts: accepted | wrong |
|---|---|---|---|---|---|---|---|---|
| All checks | 91.9% | 63 | 91.8% | 2 | 74.3% | 64 | 83.3% | 54 |
| Without the sums | 95.5% | **181** | 96.6% | **47** | 80.2% | **101** | 87.9% | **91** |
| Without the GST number and state rules | 93.2% | **161** | 92.3% | **48** | | | | |
| Without token probability | 92.1% | 69 | 92.3% | 5 | 85.0% | **121** | 86.0% | **86** |
| Without repairs | 89.8% | 56 | 88.8% | 0 | 74.2% | 64 | 83.3% | 54 |
| Without the second reading | 84.4% | 53 | 79.7% | 2 | 73.3% | 66 | 85.8% | 55 |
| Without the enlarged look | | | 92.0% | 4 | | | | |

- **Why 63 here and 65 in the table at the top:** this table leaves out the first 100 clean invoices, with their 2 wrong values. The rules of that day only marked values as suspect or repaired; there was no
  accept or review yet, so no check can be switched off in the same way.
- **The sums and the GST rules carry the invoices, token probability carries the receipts.** Repairs save work (2 to 3 points) but let 7 wrong values
  through in the first tests and 2 in the last.
- **Simpler methods on the first invoice tests:** accepting what both readings show lets 298 wrong values through against our 63. Token probability, even with its best cut-off chosen with the answers,
  accepts 75% at our error rate against our 92%. On receipts it accepted more than our first rules, 81% against 74% (see the next section).
- **A limit:** the 142 and 60 stress pages show 20 invoices in total, damaged in many ways. The ranges allow for that, but they do not say how the scores would look on other kinds of paper.

## What we changed after the first scores

The table above never changes. This log shows what we learned from it, what each change brought, and what it cost.

**25 December: on receipts, token probability decides names, addresses and dates. Sums still decide every number.** No sum contains a name. Asking the second reading to agree
held back mostly right ones, because Patram repeats its own misreadings. `python scripts/compare_routes.py` prints this table:

| Accepted without a person, and wrong among them | CORD v2 test | SROIE test | both | wrong numbers, both |
|---|---|---|---|---|
| Old rules, frozen (first scores) | 77.9%, 29 wrong | 71.4%, 35 wrong | 74.3%, 64 wrong | 10 |
| **New rules** | 79.6%, 27 wrong | 79.2%, 36 wrong | **79.4%, 63 wrong** | 10 |
| Probability for numbers without a sum as well (not used) | 88.4%, 48 wrong | 83.3%, 51 wrong | 85.6%, 99 wrong | 46 |
| Probability only, no checks | 84.5%, 31 wrong | 72.6%, 32 wrong | 77.9%, 63 wrong | 22 |
| **New rules, read once** (see below) | 82.7%, 28 wrong | 79.4%, 38 wrong | 80.8%, 66 wrong | 12 |

- **Not an independent test.** Every cut-off comes from the 120 design receipts (0.72 for text), but we knew the test totals when we made the change. A test on receipts that Patram has
  not read is still to come.
- **What it costs:** a receipt name misread with high confidence now passes even if the second reading shows another one. If the misread is in a digit ("Coffee 250 ml"), it does not: digits in
  a name, address or date have to be in the second reading as well.
- **What we rejected:** letting probability accept numbers that no sum confirms. It accepts more, but wrong numbers rise from 10 to 46.
- GST invoices, mandi slips and pharmacy bills are decided as before.

**25 December, trial passed: a second look that repeats fewer mistakes.** Agreement between two readings proves little if Patram makes the same mistake twice. We asked again in four
ways on 33 pages that Patram had misread (`scripts/make_look_notebook.py`, `scripts/score_look.py`). Fixed before seeing any answer: we only build a way that repeats at most half as
many misreads as today's second reading and confirms at least 90% of the right values it confirms.

| Asked again how | misread values repeated | right values confirmed | seconds per page |
|---|---|---|---|
| Today's second reading (page as text) | 26 of 49 | 193 of 202 | 12 to 86, by kind of page |
| Whole page, numbers written normally | 28 of 49 | 197 of 202 | 10 |
| Whole page, character by character | 26 of 49 | 193 of 202 | 10 |
| Enlarged parts, numbers written normally | 16 of 49 | 196 of 202 | 20 |
| **Enlarged parts, character by character** | **12 of 49** | 190 of 202 | 23 |

- **Enlarging is what helps.** Merely asking again, or spelling numbers out on the whole page, changes next to nothing. Whether spelling out adds anything to enlarging is not certain.
- **95% range** for the winner against today's reading: 10 to 48 points fewer misreads repeated (pages drawn again).
- **Not a test:** the pages were chosen because Patram misread them, so these are not error rates. A test on receipts that Patram has not read is still to come.
- **It may object, but not approve.** It still repeats 12 misreads, and 8 of those are held back by today's rules. Accepting whatever it confirms would let them through.
- **The time is that of these pages.** On invoices it took 34 seconds. Now and then Patram gets stuck repeating one character, so the answer is cut off at 800 tokens.

**25 December: the enlarged look is built into the rules for GST invoices** (`patram_trust/look.py`). It may object to an accepted invoice number, date, HSN code or description, the values no
sum contains. And we say "the paper is wrong" only if it shows the same numbers too: on five real bills Patram had misread a number the same way twice, and the paper was right. How it is used
was decided on pages scored before, by criteria written down first (`python scripts/score_enlarged.py design`):

| 26 stress invoices, chosen for their errors | without the look | with it |
|---|---|---|
| Accepted without a person | 90.3% | 90.1% |
| Wrong among them | 2 | 1 |
| Bills wrong on the paper, and named so, of 12 | 12 | 11 |

- **Thin evidence.** The run was cut short, and on its 26 invoices only one misread was there to be stopped. The real test is still to come: 100 new invoices, each a different one, scored once.
- **Not covered:** seller and buyer names. We did not ask the look for them, and the misread that is left is one.

**25 December: receipts can be read once.** For receipts the enlarged look was no help: the four ways compared let through the same 6 misreads on 27 design receipts. No second reading at all did as
well and takes 16 seconds instead of 24 (SROIE: 23 instead of 53). So with `--kind receipt` Patram reads a receipt once. Without it the page text is read anyway to recognise the kind of bill,
and is then used as the second reading, which is a little stricter. A quantity whose sum fails always goes to a person when there is only one reading.

**25 December: Patram's own newer features, tried on bills. One of five is built in.** 577 questions on pages scored before, so this chose what to build and is not a test
(`scripts/make_features_notebook.py`; rules for success written before any answer was seen, in `scripts/score_features.py`).

*Covered values.* We blotted out or blurred 30 values on 10 clean invoices, so nobody could read them. What Patram answers depends on how it is asked:

| 60 covered values | says it cannot be read, or leaves it empty | works it out rightly | invents a value |
|---|---|---|---|
| All fields of the invoice at once, as JSON | 25 | 5 | **30** |
| One value per question | 60 | 0 | 0 |
| One value per question, with BharatGen's `<IDK>` instruction | 59 | 0 | 1 |

- **Our rules stopped all 30 invented values:** 26 go to a person, 4 are corrected from the sums. (The page text there is that of the uncovered page without the covered values.)
- **Built in** (`patram_trust/alone.py`): a value that goes to a person anyway is asked for once more, alone and with that instruction. If Patram says it cannot be read, the answer is
  "no value", with its reason, instead of "check this one". It never makes a value acceptable. Up to 8 short questions per page.

*"Does this bill add up? Think step by step."* The same 22 bills, which our rules had been designed on or scored on:

| | misprinted bills found, of 12 | correct bills blamed, of 10 |
|---|---|---|
| Patram, step by step | 5 | 4 |
| Our rules, arithmetic in code | **12** | **0** |

*As a second look* at 33 misread and 82 right values on receipts and pharmacy bills, none passed our rule (at most 10 misreads repeated, at least 71 right values confirmed):

| Asked how | misreads repeated | right values confirmed |
|---|---|---|
| One value per question | 11 of 33 | 63 of 82 |
| One value per question, with `<IDK>` | 9 of 33 | 56 of 82 |
| Only one column ("point in words"; 31 and 74 values) | 23 of 31 | 74 of 74 |
| The page and an enlarged part in one question | 18 of 33 | 80 of 82 |

- **Our first count was wrong.** The script written beforehand took any number in an explanation for the value, so "it isn't readable; the rate is 1,950.00" counted as invented. We read all answers and
  counted again (`scripts/recheck_features.py`). That changed one verdict: without the instruction, too, Patram says when a single value is covered. The other verdicts stayed the same.

**25 December, evening: the final rules, frozen at 12:26, on pages nobody had seen.** 100 GST invoices and 250 receipts, scored once. The scores are in the table at the top. What they say
about the changes above:

- **Token probability for names holds, but it brings less than it seemed.** On the 250 new receipts it accepts 83.3% with 54 wrong, the old rules 81.6% with 50: more accepted at the same share
  of errors (2.9% and 2.8%). On the test receipts the gain had looked like 5 points.
- **The enlarged look earns its place on invoices:** it stopped 2 misread invoice numbers of the 4 errors left and held back 4 right values. With it no correct bill was blamed (one was without it),
  but it also names only 14 of 20 bills that are wrong on the paper, against 18. The values stay marked either way.
- **On receipts the trial's result did not come back.** Enlarged parts repeated 8 of 12 misread numbers, as many as today's second reading. In the trial it was 12 against 26 of 49, on pages picked
  for their errors. So it stays out of the receipt rules.

**Fixed after that score.** Neither fix is in the table at the top.

- **A GSTIN put together from second-choice characters is no longer accepted if more than one character changed.** One wrong GSTIN in 36 fits the check character by chance. On the
  100 new invoices it happened three times: one repair was right, two were wrong. All three are now only offered. Repairs that another reading confirms stay: on 300 invoice pages, 90 of 94 gave the
  printed GSTIN. In the other 4 Patram had read the buyer's GSTIN as the seller's, and another rule held those back.
- **A "rounding" of more than 2% of the total is no rounding.** On three receipts Patram took the cash paid for the total and the change for the rounding, so the sum worked.
- With both, the same pages give 0 wrong values on the invoices and 52 on the receipts. We had seen them by then, so this is not a test result.

**The same evening: settle, check again, save** (`patram_trust/finish.py`). A person confirms, corrects or empties only the marked values. Then the sums run once more, because a typing slip is a
silent error too: on four demo bills we changed one digit in numbers and GSTINs 318 times, and all were noticed except the 30 in values that no sum on that receipt contains. A bill with an open value
cannot be saved. Excel gets the bills, their lines, and who decided each value; Tally gets a purchase entry. **Not tried yet:** the entry follows Tally's published sample, but we have no Tally to import
it into.

**26 December: the tool remembers suppliers** (`patram_trust/memory.py`). A GSTIN or a name is in no sum, so a person has to compare it. But shops buy from the same suppliers again and again. A bill that a
person has finished teaches the tool the names and GSTINs on it. A marked value is then confirmed only if name **and** GSTIN are the known ones; otherwise the known GSTIN is offered as one click, never
filled in. A bill with the same supplier and invoice number as an earlier one gets a warning. The memory stays in the browser and can be cleared. `python scripts/score_memory.py`:

| | marked before | confirmed by the memory | wrongly | known one offered |
|---|---|---|---|---|
| GSTINs, 180 stress pages of 20 suppliers that come again | 50 | 11 | **0** | 39 |
| Names, same pages | 11 | 6 | **0** | 1 |
| GSTINs and names, 100 suppliers that never came before | 35 | 0 | **0** | 0 |

- It also questioned two names our checks had accepted wrongly. On 10 pages the printed GSTIN itself is wrong, and the memory offered the right one, which nothing on the page could.
- The same invoice a second time was noticed on 172 of 172 pages once the marked values were right; no two different invoices were called the same.
- On 134 real pharmacy bills the seller's GSTIN is marked on 73. In the order of the pile, 4 would be confirmed and 23 offered, with only the GSTINs our checks had accepted. We have no answer key for these.
- We knew these pages when we wrote the rules, so this is a check of the idea and not a first score. It is in none of the results at the top.

**The same day: Hindi, and one gap closed.** The demo page and all reasons can be read in Hindi. The Hindi was written with an AI model; **a Hindi speaker still has to read it**. And "Tamil Nadu (13)" was accepted
as the place of supply because only the name was compared: now the code next to it has to fit as well (Tamil Nadu is 33). No published number changed.
The demo showed another gap: a misread rounding of more than a rupee made the page blame the bill. It no longer does; such a misread is corrected or goes to a person, as before.

**26 December, later: money first, mandi units, odd files.** None of this changes a decision on an invoice or a receipt, and no published score of theirs moved.

- **What decides money or tax comes first** (`patram_trust/stakes.py`). The report and the demo list doubtful amounts, GSTINs, numbers, dates and HSN codes before names and descriptions, and say so when only names are left.
  A name that nothing confirms still goes to a person.
- **Mandi slips in other units** (`patram_trust/slip.py`): weights in quintals or tonnes, rates per kg or per 20 kg, and bags x weight of one bag. Patram often misreads the word after a number: it wrote "per kg" for
  "per quintal" on 6 of our 17 slips. So a converted value is accepted only if the page text shows the unit **and** net weight x rate = amount works with it. Wide limits stop numbers of the wrong size, such
  as bags that weigh more than a tenth of the load.
- **Two gaps found on the way.** Quintals misread as kg could pass for two of the three weights, because 18.6 - 0.6 = 18 holds in any unit. And of two readings one rupee apart either could pass, because the sum allows for
  rounding. Both go to a person now. On our 17 slips that costs one right value, 101 accepted instead of 102, and still none wrong.
- **Tested on made-up readings** (`tests/test_slip_units.py`, 5,400 of them, none wrong and accepted) **and on one slip that Patram really read.** Asked for kg, Patram converted the quintals itself and got all three weights
  wrong (22 quintals became 1,100 kg). The page text had the printed numbers, and the sums chose them. One drawn slip is an example, not a score.

**Tried and dropped, 25 December:** one score learned from all signals together (logistic regression on the 120 design receipts). It gave no reliable gain over token probability alone.

## Check your own document

```bash
pip install -r requirements.txt transformers==4.57.6 accelerate einops huggingface_hub    # and torch for your GPU
python scripts/check_document.py bill.jpg        # a photo, a scan, a PDF or a folder
python scripts/check_document.py bill.jpg --api  # no GPU: read through BharatGen's Patram API
python scripts/demo.py reports/bill.json         # settle the marked values, then save to Excel or Tally
python scripts/demo.py --api                     # or upload, settle and save in one page
python scripts/check_document.py reports/bill.json   # judge the saved answers again, no GPU needed
```

It turns a crooked page level, has Patram read it, recognises the kind of bill from its text (GST invoice, trade bill, mandi slip, any other receipt;
`--kind` overrules it), and writes `reports/bill.html`: the page next to what to check, each with its reason, and what is wrong on the paper itself.
Raw answers and decisions are kept in `reports/bill.json`.

**Without a GPU:** create a key on the API keys page of [BharatGen's playground](https://playground.bharatgen.com) and put it in a file `.env` next to this README: `PATRAM_API_KEY=...` (git ignores
that file). The page is then sent to BharatGen's server. An invoice takes 8 to 16 questions.
**The API answers like the open weights** (`scripts/try_api.py`, 26 December, 10 synthetic invoices drawn by chance): 321 of 322 fields were the same as on our GPUs. The other one, a Z read as 2 in a
GSTIN, was caught by its check character and corrected. The page text was the same on 8 of 10; the two others were laid out differently. 297 values were accepted, all of them right. It took 26 to 68
seconds per invoice with three at a time. The account showed about one credit per invoice, of the 10,000 it came with. We had read these pages before, so this compares API and GPU and is no new test of the checks. All results above come from the open weights on Kaggle's GPUs, none from the API. If the API sends no token probabilities, everything that no sum confirms goes to a person.

**With a GPU:** it needs one GPU with 20 GB or two with 15 GB; without one, use
[notebooks/check_document_kaggle.ipynb](notebooks/check_document_kaggle.ipynb) on Kaggle's free GPUs. The document stays on
that machine. The 100 new invoices took 2.6 minutes each (median).

**First run with the real Patram** (Kaggle, 2x T4, five sample pages we had seen before): a crooked invoice, two misprinted ones, one of them a PDF, a real pharmacy bill and
a mandi slip. The kind was right on all five, both misprints were found and explained, and all 135 accepted values are right. It took 57 to 127 seconds per page after
under 3 minutes of loading. Not tried this way yet: a plain receipt.

### Is it ready? One command, bills nobody has seen

```bash
python scripts/smoke_test.py          # no GPU, no key, seconds: everything except Patram, with a stand-in reader
python scripts/smoke_test.py --api    # Patram reads the same kind of bills through the API (or --gpu on this machine)
```

It draws new bills at that moment, a different set each time: a GST invoice, a PDF of two invoices, a till receipt 14 times as long as wide, and a mandi slip in quintals. Beside them it puts a damaged picture and
a file that is no PDF. It checks that every page gets its report, that the broken files are named and skipped, and compares each accepted value with what it printed. The stand-in misreads one digit per page and sends no
token probabilities: on 120 sets of bills no wrong value was accepted. That says nothing about Patram's reading.

**One run with Patram itself** (API, 26 December, `--seed 2612`, five pages, 37 questions, under 3 minutes): all five reported, both broken files named, 113 of 123 printed values accepted, all of them right. Patram had four
values wrong: the three weights of the slip, which were corrected, and an IGST that is not on the invoice, which was held back along with seven right values beside it. These are clean drawn pages, easier than photos.

### Does the document make sense?

Our other checks ask whether Patram read the page rightly and whether the numbers agree. An invented bill passes both: of 100 made-up invoices with correct sums, all 100 were fully accepted, and so was a cricket
table that adds up. So the report and the demo now carry a separate warning (`patram_trust/sense.py`). **It changes no decision and no score.** It speaks up if

- the page is not a bill: no words a bill has, or it calls itself a quotation, pro forma, specimen or salary slip, or says "this is not a receipt";
- it cannot be true: a date that is in the future, not in the calendar or before GST began, an HSN chapter or service code that does not exist, 17% GST, an example GSTIN, the same GSTIN for seller and buyer, an invoice
  number longer than the 16 characters [Rule 46](https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/rules/cgst_rules/active/chapter6/rule46_v1.00.html) allows, or a GST invoice without number, date or seller.

`python scripts/score_sense.py` counts false alarms on 1,696 saved pages that are bills (134 of them, the pharmacy bills, are not in the repository): **19 were warned about, 1.1%**. Three of those really print "THIS IS NOT A
RECEIPT", and 11 are short Indonesian receipts with few words. These pages have been seen, and the word lists were chosen on some of them, so expect a little more on new ones. What it catches we only tried on pages written by
hand, as if Patram had read them perfectly: 8 of 9 pages that are no bill were noticed.

**What it cannot do: say that a document is genuine.** A careful fake with sensible values gives no warning, whether a person or an AI made it. A strange name such as "Donald Duck" gives none either. We have no detector for
AI-made pictures and do not claim one. The report never says more than "nothing odd found", and whether a seller exists only the [GST portal](https://www.gst.gov.in) can tell.

### When something is missing

| Situation | What happens |
|---|---|
| One GPU with 20 GB or more | Full precision (bfloat16, or float16 on older GPUs), as in our tests |
| Two GPUs with 15 GB, such as Kaggle's free T4s | Full precision, split over both. Every result here comes from this setup |
| One smaller GPU | Loads in 4-bit by itself and says so (`pip install bitsandbytes`). On 10 invoices it read 309 of 316 fields right, against 310 in full precision. That is all we know about 4-bit: **no score here was made with it** |
| The GPU runs out of memory on a page | That page is named as not read, with the advice to use `--api`. The other pages are still done |
| No GPU | `--api` with a key, the free Kaggle notebook, or the demo with saved answers |
| The API sends no token probabilities | Every answer counts as hesitant: what no sum or check character confirms goes to a person. Measured below |
| The API is busy or cannot be reached | Up to six tries with a pause between them, then the page is named as not read |
| Patram's answer is cut off | The page is never accepted as a whole, and says why |
| A file is damaged, locked or no picture | It is named at the end; the others are still done |

Without token probabilities more goes to a person, and fewer wrong values pass (`python scripts/score_fallback.py`; the two final tests with today's rules, pages seen before):

| | accepted with them | wrong among them | accepted without | wrong among them |
|---|---|---|---|---|
| 100 new GST invoices | 91.8% | 0 | 63.7% | 0 |
| 250 new receipts | 83.2% | 52 | 48.3% | 6 |

### How far it was tested

The kind was recognised on 326 of 327 saved pages, among them the ones the rule was written on, so this is not a test result.
How far to trust each kind: the results above. Straightening was measured on GST invoices only.

## One shared core, a few rules per kind of bill

| Shared core: any bill | State |
|---|---|
| Sums must hold: quantity x rate, line totals, grand total, amount in words | Built for GST fields and mandi slips, with amounts in English or Hindi words |
| Find the sums on an unknown layout: which columns multiply, add up or take a percentage | Built on tables of our invoices and 33 real trade bills; tested once on 101 more |
| Name the wrong number, and repair it only to a value Patram itself read | Built |
| Compare a second reading, and use token probability | Built |
| Read again, close up and character by character | Built for GSTINs, and on GST invoices for the numbers, dates and codes no sum contains |
| Tell a misread from a bill whose printed numbers don't add up | Built for slips and invoices: if every reading shows the same numbers, the enlarged look too, and the sum fails, the paper is wrong, and nothing is "corrected" |
| Ask for a doubtful value alone, and let Patram say that it cannot be read | Built for GST invoices and receipts |
| Accept, review or abstain, with the reason | Built |
| Settle the marked values, check the sums again, save to Excel or Tally | Built; the Tally file for GST invoices only, and not tried in Tally |
| Remember suppliers from finished bills, warn if a bill was saved before | Built for bills with a GSTIN |
| Page and reasons in Hindi | Built; still to be read by a Hindi speaker |

| Rules for one kind of bill | State |
|---|---|
| **GST invoice:** GSTIN format, state, PAN type and check character; valid tax rate; CGST = SGST within a state, IGST between states; whose GSTIN it is, by its place on the page; HSN length | Built |
| **Mandi sale slip:** total weight minus bags = net weight; net weight x rate per quintal = amount; amount minus deductions = paid | Built. Quintals, tonnes, rates per kg or per 20 kg, and bag counts too, but those were tested on made-up readings and one slip that Patram read |

On a bill that is neither, only the core runs, so more goes to review.

## Data and licences

No model was trained on any of this. Benchmark test pages were read and scored once.

| Data | Used for | Licence, as listed |
|---|---|---|
| Our own invoices and slips, synthetic (`scripts/make_invoices.py`, `make_stress_set.py`) | Design, clean tests, stress tests | ours |
| [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2), NAVER Clova | Public benchmark; one receipt in the demo, made smaller | CC BY 4.0 |
| [SROIE, ICDAR 2019](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE), a copy with corrected labels | Public benchmark | CC BY 4.0 according to that copy; the official page needs an account, so we could not confirm it there |
| [synthetic-hindi-business-documents](https://huggingface.co/datasets/hyperbots-inc/synthetic-hindi-business-documents), Hyperbots | Hindi tests; one page in the demo, made smaller | CC BY 4.0 |
| [indian-pharmacy-invoices](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices) | Real bills | CC BY 4.0. They name real businesses, so we publish scores only, no pages and no answers |

### Data safety

`python scripts/check_release.py` looks through every file, inside the archives, and through every earlier commit. It stops if it finds a key, an identity number, a full account or card number, or a private bill. Last run on 27 December, nothing found:

| | |
|---|---|
| Keys, tokens, `.env` | None. `.env.example` shows what to fill in; git ignores `.env` |
| Aadhaar numbers, PANs | None found by their labels. Every GSTIN contains a PAN by design; ours are made up |
| Our own invoices and slips | Synthetic: names, GSTINs and numbers are made by a random generator or invented. A GSTIN with a valid check character could by chance belong to somebody |
| Real pharmacy bills | Not in the repository, neither the pages nor what Patram read on them. The licence would allow it, but they name real businesses |
| Public receipts (SROIE, CORD) | We publish the answer keys and Patram's text of these receipts so that every score can be recomputed. **They are real receipts**, and the text contains what the data sets contain: shops' names and phone numbers, and names of cashiers. **Full bank account, loyalty card and membership numbers are masked with X's** (`scripts/saved.py`); no score uses them |
| SROIE's licence | CC BY 4.0 according to the copy we used. The official page needs an account, so we could not confirm it there |

## Why it matters

- **Filed GST data contains the errors we check for.** India's national auditor found over 4.63 lakh GSTR-1 records with
  tax above 28% of the taxable value, then the highest rate, and 8.28 lakh records where CGST and SGST differed by more than
  Rs 1,000 (2017-18 to 2019-20). It pointed to missing validation at data entry as a possible cause.
  [CAG Report No. 5 of 2022, paras 4.1 to 4.3](https://cag.gov.in/uploads/download_audit_report/2022/6-%20Chapter-4-062f0e3beacd659.26820777.pdf)
- **One wrong GSTIN can mean a tax demand and a court case.** A supplier printed the buyer's Bombay GSTIN instead of the
  Delhi one, and the buyer faced a demand of Rs 5.66 crore. The Delhi High Court set it aside in March 2025
  ([LiveLaw](https://www.livelaw.in/amp/high-court/delhi-high-court/error-by-supplier-in-mentioning-gstn-of-trader-cant-form-basis-to-reject-itc-on-purchases-delhi-high-court-286595));
  the tax department's appeal was reported as admitted by the Supreme Court in July 2025
  ([Taxscan](https://www.taxscan.in/top-stories/supreme-court-admits-slp-on-itc-denial-for-wrong-address-gstin-in-gst-invoices-1427947)),
  and we have not found the final result. That GSTIN was genuine but belonged to another branch, so our check character test
  would not have caught it. The memory of earlier bills asks in such a case, if an earlier bill had the right one (tested with synthetic GSTINs of two branches in `tests/test_memory.py`).
- **Looking over the numbers is not enough.** In an experiment with 195 students, checking entries by eye left about 30
  times as many errors as entering them twice, and was not significantly better than not checking.
  [Barchard and Pace, 2011](https://doi.org/10.1016/j.chb.2011.04.004)
- **Mandi slips decide what farmers are paid.** In one reported case in Karnal, the slip totalled Rs 91,635 while the bank
  credit was Rs 1,09,296, and the farmer was asked to return the difference. This is an allegation, and about pricing, not
  misreading. We can check that a slip's numbers agree with each other; we cannot detect fraud
  ([what we can notice](#does-the-document-make-sense)).
  [The Tribune, Oct 2025](https://www.tribuneindia.com/news/haryana/farmers-being-paid-below-msp-through-kachi-parchi-in-karnal-mandis)
- **Machines make silent digit errors too.** In 2013 a researcher showed Xerox scanners replacing digits in clean-looking
  scans, such as 65 becoming 85; by his account Xerox confirmed the bug and released patches.
  [D. Kriesel](http://www.dkriesel.com/en/blog/2013/0802_xerox-workcentres_are_switching_written_numbers_when_scanning)

We found no reliable figure for how often small Indian businesses mistype bills, so we do not quote one.

## Find your way around

| Path | What |
|---|---|
| `scripts/evaluate.py` | The one evaluation script: first scores with the frozen rules, then every table with today's rules |
| `docs/people_test/` | A small test with people, prepared and not done yet: does checking only the marked values save time, and do more errors stay in? |
| `scripts/record_demo.py`, `docs/video_script.md` | Records the demo for the video, and how the video is made |
| `scripts/demo.py`, `docs/demo/` | The demo. The page also works from any static web server; the checks then run in the browser |
| `scripts/check_document.py` | Your own bill, on a GPU or through the API |
| `scripts/smoke_test.py` | Is this computer ready? New bills through the whole command |
| `patram_trust/sense.py`, `scripts/score_sense.py` | Does the document make sense? A warning beside the decisions, and how often it is wrong |
| `scripts/check_release.py` | Looks for keys, identity numbers and private bills in every file and commit |
| `patram_trust/` | The checks. Start with `decide.py` (GST invoices), `bill.py` (any receipt), `slip.py` (mandi slips), `paper.py` (is the paper wrong?) |
| `results/` | Patram's saved answers, the frozen rules with their fingerprints, and the published numbers |
| `tests/run_all.py` | All tests, about a minute |
| [docs/lab-notes.md](docs/lab-notes.md) | Every experiment, all files, how to generate the pages and run Patram again |
