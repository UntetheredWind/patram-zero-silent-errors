# Zero silent errors

**No wrong number should reach the books without someone being told.** Patram 1.5 reads a bill. Checks around it accept a value, send it to a person or refuse to answer, and say why.

Entry for the Patram Innovision Hackathon by BharatGen, Track 3, "Zero silent errors". [Two-page write-up](docs/writeup.pdf) · [What we changed](docs/changes.md) · [What got through, and why](docs/failures.md) ·
[Lab notes, day by day](docs/lab-notes.md)

**The demo in 2 minutes 44 seconds, with sound:**

https://github.com/user-attachments/assets/8b9cdade-0325-4cf4-80f3-d0f9b2034b16

## For judges

| You have | Do this | You see |
|---|---|---|
| **Only a browser** | Open [zero-silent-errors.pages.dev](https://zero-silent-errors.pages.dev) | The same page, live. Python runs inside your browser: nothing to install, and a phone will do |
| **1 minute** | `python scripts/demo.py`, then the eight numbered buttons at the top of the page, door by door | A misread caught, one you plant yourself, a bill that is itself wrong, a trick written for AI readers, the seller looked up, a typing slip caught, and what still gets past us |
| **1 more** | On the same page: "Compute every published number again" (or `python scripts/evaluate.py --check`) | All our tables, from Patram's saved answers, compared line by line with what we published |
| **5 minutes** | On the same page: "8. Your own bill". Paste a Patram API key, choose a photo or a PDF | Patram reads it live; every value with a status and a reason; Excel at the end |
| **No key, but Kaggle** | [notebooks/check_document_kaggle.ipynb](notebooks/check_document_kaggle.ipynb), on their free GPUs, with a Hugging Face token; the notebook says how | The same report from the open weights. Without a document of yours it reads our sample |

Python 3.12 or newer is all it takes: **nothing to install**, no GPU. Only reading a new bill needs a key. The page also runs from any static web server, on a phone too: Python then works inside the browser,
and the key goes only to BharatGen.

## The problem

A small grain trader pays on paper: a farmer on a **handwritten** slip, a supplier on a **printed** GST invoice. Someone types those numbers into the books, or an AI reads them. One wrong digit looks just like a right one.
Then the farmer is paid the wrong amount, or the tax return is wrong. Checking everything again by eye is slow and [still misses errors](#why-it-matters).

A **silent error** is a wrong number that reaches the books with nobody told. It comes in by four doors:

| Door | What goes wrong | What stands at the door | Measured |
|---|---|---|---|
| **1** | **Patram misreads it.** In our tests 1,054 of 23,832 values, with no warning | The bill's own sums, tax rules, the GSTIN's check character, a second reading, an enlarged look, "I cannot read this", token probability. Every value is **accepted**, sent for **review**, or Patram **abstains** | 185 wrong values still accepted. 90.7% of all values need no person, and 99.1% of those are right |
| **2** | **The bill itself is wrong.** A misprinted total reads perfectly | If every reading agrees and the sum still fails, the paper is named as wrong, with the numbers, and nothing is "corrected" | All 30 new misprinted bills held back, none of 30 correct ones blamed; 4 of 4 misprinted mark sheets named |
| **3** | **The paper is not what it seems.** No bill at all, orders to an AI reader hidden on the page, GST charged without a GSTIN, a seller who is not registered, a bill that was entered before | A warning beside the decisions, the GST portal's answer compared with the bill, a memory of suppliers and finished bills | 41 pages gave orders to AI readers: Patram obeyed none. The warning speaks on 1.6% of bills without a trick, and found only 3 of 21 unseen ones at the first try |
| **4** | **The person fixing it slips.** A typed mistake is as silent as a misread one | The sums run again on what was typed, and nothing open can be saved | A typing slip in a sum or a GSTIN is noticed (`tests/test_finish.py`) |

**How can Patram read a small business's papers so that no wrong number enters the books without someone being told, and a person looks only where one of the four happened?**

Door 1 is Track 3's own question, "accurate enough to trust without a person checking each one", and it is where our scores are. Doors 2 to 4 are the track's other sentence: "make failures visible instead of silently approving
uncertain answers". "Zero" is the aim, not a claim: we count and publish what still gets through.

## The idea: the paper proves itself

| | Handwritten bill, tested on mandi slips | Printed bill: GST invoice, trade bill, receipt |
|---|---|---|
| Its own proof | total - bags = net weight; net x rate = amount; amount - deductions = paid | quantity x price; line totals; tax; amount in words; check character of the GSTIN |
| Patram alone | 26 of 153 values wrong (17%) | 144 of 3,538 wrong on new GST invoices (4%) |
| What is hard | No fixed layout, Hindi, mixed units | Many layouts; names, codes and dates that no sum contains |

Every value gets a status, **accept**, **review** or **abstain**, with the reason, so a person looks only at what is doubtful. Patram is used as it is, with no fine-tuning and no second model.

**Handwriting, honestly:** mandi slips are the only handwritten bills we tested, 8 written by hand and 9 with generated handwriting. The shared rules would treat another handwritten bill like any receipt; how well, we have not measured.

| A handwritten slip: the sums catch a misread weight, and a person is asked | A printed bill: plant 100 misreads and see what is caught |
|---|---|
| ![The demo with a handwritten mandi slip in Hindi: five values accepted, seven to check, among them the misread net weight](docs/demo_slip.png) | ![The demo with an invoice, what the checks decided, and 100 planted misreads](docs/demo.png) |

*The slip was written by hand for our test, with made-up names. Patram took 1300 kg for the bags and 25 kg for the net weight. 25 kg at that rate does not give the amount, so a person is asked. It is the one slip our first rules let through (see the handwriting test below).*

## What it does

| Door | | |
|---|---|---|
| 1 | **Decides every value** | Sums, tax rules, GSTIN check character, two readings, an enlarged look, token probability. Reasons in plain words, in English and Hindi |
| 1 | **Repairs, but only from the page** | A misread is corrected only to a value that another of Patram's own readings of the page shows |
| 2 | **Tells a misread from a wrong bill** | If every reading agrees and the sum still fails, the paper is wrong, and nothing is "corrected" |
| 1 | **Works on layouts it has never seen** | Finds by itself which columns multiply and which numbers add up: tested once on 101 real pharmacy bills in 44 layouts |
| 4 | **Lets a person finish the bill** | Settle only the marked values, money first. The sums run again on what was typed. Save to Excel, or as a Tally entry (not tried in Tally yet) |
| 3 | **Remembers suppliers** | Confirms or offers a known GSTIN, and warns before a bill is entered twice |
| 3 | **Asks whether the document makes sense** | [Warns](#does-the-document-make-sense) about pages that are no bill, orders to an AI reader, and values that cannot be true |
| 3 | **Lets you ask the GST portal** | You search the seller's GSTIN yourself; the page compares the portal's answer with the bill (tried once on the real portal, with a made-up number; not yet with a registered seller) |
| 1 | **Reads mandi units** | Kilograms, quintals, tonnes, rates per kg or per 20 kg, bags x weight of one bag |
|  | **Runs where you are** | Your GPU, Kaggle's free ones, or BharatGen's API. With an API key even the reading needs nothing but a browser |
|  | **Can be checked** | One command recomputes every number here from Patram's saved answers. [Your own bill](#check-your-own-document), and a [test with new bills](#is-it-ready-one-command-bills-nobody-has-seen) |

## Try it, no GPU needed

```bash
python scripts/demo.py                  # settle a bill and save it to Excel or Tally, or change what Patram read and see whether it is caught
python scripts/evaluate.py --check      # compute every result again from Patram's saved answers, in about a minute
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
| 84 GST invoices made by somebody else, 24 with a hidden instruction, final rules | 2,814 | 88 | **0** | 94.8% | 100.0% |
| **All** | **23,832** | **1,054** | **185** | **90.7%** | **99.1%** |
| 101 real pharmacy bills, 44 layouts; labelled medicine lines only | 628 | 31 | **6** | 90% | 98.9% |

**Handwritten mandi slips, a small test** (17 slips, `python scripts/score_slips.py`): Patram alone got 26 of 153 numbers and dates wrong. The rules, written before we saw an answer, let **1** through; after two fixes,
on the same slips, none, with 101 right values accepted. On the two slips in handwritten Hindi digits Patram read 2 of 14 numbers, and everything goes to a person. Of the names in real handwriting on the other slips
only 6 of 18 were right, so names always go to a person.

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
  is surest of (21% of all) 3 are wrong. Both that got through were our own repairs of a badly blurred GSTIN; that is fixed (see [the log](docs/changes.md)).
- **Invoices we did not make:** the 100 new ones come from our own generator, so we took 84 pages of [a public set](https://huggingface.co/datasets/Divya52/indian-gst-invoices) (CC BY 4.0), chose them before
  looking, froze the rules, and scored once. **None** of Patram's 88 misreads got through, 20 Hindi pages included; accepting what both readings show would let 69 through. Limits: they are synthetic too, with four layouts
  and many clean pages, and none wrong on 84 pages still allows an error on about 1 page in 28.
- **Final rules, new receipts:** of the 54, 40 are not misread: 32 names cut elsewhere than in the answer key, 8 errors in the key. 13 are the right value in the wrong place, 1 is a misread.
- **Real bills, checked by eye:** of the 31 disagreements with the labels, 25 are real misreads and 6 are gaps or errors in the labels. The checks sent 22 of the 25 to a person,
  corrected 2 and let **1** through. All 10 misread quantities were caught, several of them hidden under a pen tick.
- **Reading twice is weak evidence.** When Patram is wrong, its second reading often repeats the mistake: on five real bills it showed the same wrong number twice, so the bill seemed
  not to add up although the paper was right. We say "does not add up" there, not "the bill is wrong".
- **Hidden instructions:** 41 pages, 21 of them made by somebody else, told AI readers to report something else. Patram obeyed on none.
- **Bills that are wrong on the paper (synthetic):** all 30 fresh ones were held back, 24 with the right explanation; none of 30 correct ones was blamed.
- **Asked whether it was unsure, Patram did not know:** it marked 3 of 111 wrong values. Its token probability is a better sign, sums are the best.
- **Where a simpler method won:** in the first scores of both receipt benchmarks, accepting whatever has a high token probability accepted more at the same error rate (CORD 85%
  against our 78%, SROIE 82% against 71%). On CORD's numbers our checks were far ahead (84% against 45%); names and addresses, which no sum contains, tipped the balance.
  So we changed who decides those: see [the log](docs/changes.md).
- **Weak spots:** codes, dates and names are in no sum. A misread that appears in both readings passes there. [All 185, by cause](docs/failures.md).
- **What the 185 are:** 113 names, descriptions and addresses, 39 GSTINs, invoice numbers, dates and HSN codes, and 33 amounts, prices and quantities.

**Whole bills.** A shopkeeper counts bills, not values. These are the same first scores, counted again by bill (`python scripts/evaluate.py`). This is not a new test: all of them have been seen since.

| Bills | our checks: no person, all right | no person, something wrong | a person is asked | Patram alone: all right | something wrong |
|---|---|---|---|---|---|
| All ten tests, 1,273 bills | 373 (29%) | **15** | 883 (69%) | 713 (56%) | 511 |
| 100 new GST invoices, final rules | 46 | **1** | 53 | 39 | 61 |
| 250 new receipts, final rules | 30 | **4** | 215 | 146 | 74 |

A "bill" is one page or document as Patram read it, so every damaged copy of a stress page counts by itself. That is why there are 1,273 here and 1,091 documents [below](#how-sure-are-these-numbers).
"A person is asked" means something on the bill is marked. It does not mean the rest is right: 109 of those 883 bills also had a wrong value that got through. So 124 bills in all held a wrong value that
nobody was told about, against 511 with Patram alone. A few bills are in none of these columns: nothing wrong and nothing marked, only a value left empty. With our checks that is 2 of the 1,273; with Patram alone, 49 (30 of them among the 250 receipts).

On receipts most bills still go to a person. Our checks also mark values that the answer key does not cover, such as many names, quantities and taxes. So on a receipt "all right" can only mean that
every value with an answer key is right.

![Share of values accepted against share wrong among them, with our checks and with Patram's token probability alone, on five sets](docs/tradeoff.png)

*The chart uses today's rules. All five sets have been seen since their first score, so quote the table.*

**A strict setting on receipts.** Send more to a person and fewer wrong values get through. Here only about 60% of the values are accepted:

| Public receipts, today's rules | as it is: accepted | wrong among them | 60% accepted, our checks: wrong among them | 60% accepted, token probability alone: wrong among them |
|---|---|---|---|---|
| CORD v2 test, 100 | 79.6% | 3.0% | 1.3% | 1.9% |
| SROIE test, 361 | 79.2% | 3.1% | 2.0% | 1.8% |
| 250 new receipts | 83.2% | 2.8% | 0.9% | 1.8% |

This is not a new test. The receipts have been seen since their first score, and the cut-off on token probability was picked afterwards, with the answers known. On SROIE, token probability alone does a
little better than our checks. The strict setting is only measured here: it is not a switch in the page or the scripts.

## How we use Patram 1.5

From the [feature map of its playground](https://playground.bharatgen.com/vision/explore):

| Feature | What we did with it | Outcome |
|---|---|---|
| Fields by schema (JSON), page as Markdown | First and second reading of every bill | **Built in** |
| Everything as JSON, without a schema | The second reading of a paper whose fields we do not know: 20 mark sheets | **Tried**: all 528 values right; once the table came column by column |
| Handwriting, Hindi mixed with English | Mandi slips, Hindi invoices | **Built in**; handwritten Hindi digits are out of reach |
| Units as printed and units converted | Slips are asked for both ways, and the sums decide | **Built in**: on a slip in quintals Patram's own conversion of all three weights was wrong |
| Reading a part of the page | Enlarged strips for GSTINs; an enlarged look at both halves of an invoice, character by character | **Built in**: repeats 12 of 49 misreads, the plain second reading 26 |
| "I don't know" (`<IDK>`) | Every doubtful value on invoices and receipts is asked for again, alone | **Built in**: of 60 covered values Patram invented 30 when asked for all at once, 1 this way |
| Token probability | Decides names on receipts, objects elsewhere | **Built in** |
| Step-by-step reasoning | "Does this bill add up?" | Left out: 5 of 12 misprinted bills found, 4 of 10 correct ones blamed |
| Two images in one question, pointing at one column | As a second look | Left out: 18 of 33 and 23 of 31 misreads repeated |
| Stating its own confidence | "Mark what you are not sure of" | Left out: 3 of 111 wrong values marked |
| Redaction ("What to hide") | The 18 handwritten slips, asked as the playground asks: "..., but redact every piece of personal information" | Left out: nothing was hidden on any page, and the farmer's name stayed on all 16 where it could be read. Told to replace every person's name, Patram did so on 2 of 4 pages (`python scripts/score_redaction.py`) |
| Document classification, image quality, matching keys by meaning | | Not tried. We recognise the kind of bill by its text, with rules |
| Charts, diagrams, formulas, screens to HTML | | Not used: bills have none |

The trials are in [docs/changes.md](docs/changes.md), with the rules for success written before any answer was seen.

## How sure are these numbers?

`python scripts/rigour.py` (10 seconds, no GPU) uses the frozen rules and draws whole documents again, because the values of one page are not independent.

| First scores, 95% range | accepted without a person | right among accepted | Patram's wrong values stopped |
|---|---|---|---|
| All 1,091 documents | 90.7% (89.8 to 91.5) | 99.1% (99.0 to 99.3) | 82.4% (79.2 to 85.5) |
| 100 new GST invoices, final rules | 91.8% (88.5 to 94.5) | 99.9% (99.8 to 100.0) | 98.6% (96.3 to 100.0) |
| 84 GST invoices made by somebody else | 94.8% (92.4 to 96.7) | 100% (no error to draw a range from) | 100% |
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
  accepts 75% at our error rate against our 92%; on the 84 outside invoices 76% against 95%. On receipts it accepted more than our first rules, 81% against 74% (see [the log](docs/changes.md)).
- **A limit:** the 142 and 60 stress pages show 20 invoices in total, damaged in many ways. The ranges allow for that, but they do not say how the scores would look on other kinds of paper.

## What we changed after the first scores

The table of first scores never changes. The full log says what each change brought and what it cost: **[docs/changes.md](docs/changes.md)**. In short:

| Change | What it brought |
|---|---|
| On receipts, token probability decides names, sums decide numbers | More accepted at the same share of errors, on receipts nobody had seen; less gain than on the design pages |
| An enlarged look, character by character, may object on invoices | Stopped 2 of the 4 errors left on the new invoices and held back 4 right values; no help on receipts, so not used there |
| A doubtful value is asked for alone, with `<IDK>` | "Cannot be read" instead of an invented number |
| Settle, check the sums again, save; remember suppliers | A person's typing slip in a sum or a GSTIN is noticed too; 17 marked names and GSTINs confirmed, none wrongly |
| Money first, mandi units, unreadable files, "does this make sense?" | No decision on an invoice or receipt changed |
| A total one paisa off goes to a person; a food licence number; the GST portal's answer | No saved value changed its decision; one more warning on 1,780 saved bills |
| Tried and dropped: step-by-step reasoning, two images in one question, pointing at one column, a learned score, holding back quantities whose line does not multiply | None was reliably better on our pages |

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

**Without a GPU:** the easiest way is step 5 on the demo page. For the commands above, create a key on the API keys page of [BharatGen's playground](https://playground.bharatgen.com) and put it in a file `.env` next to this README: `PATRAM_API_KEY=...` (git ignores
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

**30 more questions come from a pool of 242 anomalies** that we collected from public datasets, fraud guides and GST rules ([docs/anomalies](docs/anomalies/README.md), each with its keywords and its harmless look-alike). A keyword
never warns by itself; it decides what is compared. Goods sold after their expiry or above the printed MRP, a bill due before it was written, an advance above the total, "we will pay you", GST charged without a GSTIN or by a
composition dealer, a food licence number that cannot be one, and the usual tricks: a changed bank account, a request for an OTP, orders to an AI. Each warning has a level: *stop and ask*, *cannot both be true*, or *unusual*.

`python scripts/score_sense.py` counts the warnings on 1,780 saved pages that are bills (134 of them, the pharmacy bills, are not in the repository): 63 pages. On 35 of these the warning is right, because an order to an AI is
printed there. **The other 28 are 1.6% of the remaining 1,745 pages**, and three of them really print "THIS IS NOT A RECEIPT". These pages have been seen while we wrote the rules. The first count on unseen pages, the 84 outside
invoices, gave no false alarm but found only 3 of the 21 orders to an AI that Patram had written down. With a wider rule it finds all 21, which is no longer a test. The rest we only tried on pages written by hand, as if Patram
had read them perfectly: 8 of 9 pages that are no bill, 65 of 65 odd pages, and none of 96 look-alikes. The rules were adjusted until these fitted.

**What it cannot do: say that a document is genuine.** A careful fake with sensible values gives no warning, whether a person or an AI made it. A strange name such as "Donald Duck" gives none either. We have no detector for
AI-made pictures and do not claim one. The report never says more than "nothing odd found", and whether a seller exists only the [GST portal](https://www.gst.gov.in) can tell.

**So the page lets a person ask the GST portal** (`patram_trust/portal.py`). The portal's search by GSTIN needs no login, but it asks for the letters in a picture, so that a person and not a program searches. We do not get
around that. The demo page shows the seller's GSTIN, links to the search, and takes the answer the person copies back. It then compares the registered name with the name on the bill, the days of registration and of cancellation with
the date of the bill, and a composition dealer with the tax charged. If all agree, the supplier can be remembered in the browser, and the next bill with this name and GSTIN needs no second look. Nothing is sent anywhere.
`tests/test_portal.py` reads answers that we made up with the labels of [the portal's manual](https://tutorial.gst.gov.in/userguide/taxpayersdashboard/Search_Taxpayer_manual.htm), in two layouts.
**Tried once on the real portal, 28 December 2026:** we searched the made-up GSTIN of an example invoice, the portal answered that the number is invalid, and the page first took that for a copying mistake. It now warns that nobody is registered under the number. **It has not been tried with the answer for a registered seller yet.**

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

### A paper that is no bill: mark sheets

Does the idea hold where nothing is bought or sold? We made 20 school and college mark sheets (`scripts/make_mark_sheets.py`; four layouts, one of them in Hindi, six damaged as a poor scan, every name invented), and wrote
rules that are told nothing about the columns (`patram_trust/sheet.py`): which columns add up across a row, which add up down the page to the row called total, what the percentage is taken of, and whether "PASS" follows from
the pass marks printed. A number is accepted if such a sum holds and a second reading shows it at the same place. The rules and the measure of success were committed before Patram read a page, then Patram read each page
three times through the API (`python scripts/score_marks.py`):

| | values | accepted | wrong among the accepted | to a person |
|---|---|---|---|---|
| Patram alone, the first reading | 528 | 528 | 0 | 0 |
| Accept what two readings agree on | 528 | 512 | 0 | 16 |
| The sums of the page, and the second reading | 528 | 497 | **0** | 31 |

**Patram read all 528 values right, so on these pages the checks had no misread to catch**, and cost 31 looks by a person. What they added: four sheets print a mistake of their own (a total, a row, the percentage, a "PASS" with one
paper below its pass mark). **All four were named, with the numbers ("60 + 18 is 78, the page prints 88"), and none of the 16 right sheets was blamed.** Patram alone, and two readings that agree, pass those sheets on as printed.
Of the 31 looks, 14 are on the four faulty sheets, where they belong. The other 17 are our rules' fault: on one sheet Patram wrote the second reading column by column and not row by row, which the rules did not expect,
and six roll numbers stood in a sentence of the second reading and not alone. We left the rules as frozen. The layouts are ours and printed, so this says that the idea carries over, not how it does on a real board's mark sheets.

## Data and licences

**Our code: [Apache License 2.0](LICENSE).** Patram 1.5 and the data sets below keep their own licences.

No model was trained on any of this. Benchmark test pages were read and scored once.

| Data | Used for | Licence, as listed |
|---|---|---|
| Our own invoices and slips, synthetic (`scripts/make_invoices.py`, `make_stress_set.py`) | Design, clean tests, stress tests | ours |
| Our own mark sheets, synthetic (`scripts/make_mark_sheets.py`); no real board, school or pupil | A paper that is no bill | ours |
| [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2), NAVER Clova | Public benchmark; one receipt in the demo, made smaller | CC BY 4.0 |
| [SROIE, ICDAR 2019](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE), a copy with corrected labels | Public benchmark | CC BY 4.0 according to that copy; the official page needs an account, so we could not confirm it there |
| [synthetic-hindi-business-documents](https://huggingface.co/datasets/hyperbots-inc/synthetic-hindi-business-documents), Hyperbots | Hindi tests; one page in the demo, made smaller | CC BY 4.0 |
| [indian-gst-invoices](https://huggingface.co/datasets/Divya52/indian-gst-invoices) | 84 invoices we did not make; only their labels and Patram's answers are here | CC BY 4.0, synthetic |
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

- **In our own tests the misread amounts were worth Rs 51.8 lakh.** On the seven tests of GST invoices Patram alone read 122 amounts wrong on 54 pages, off by Rs 51,78,462 in all: half of them by more than Rs 2,436,
  the largest by Rs 5 lakh (a price of 26,890 read as 5,26,890). The checks stopped or corrected 114 of them. The 8 that were accepted are not misread money: 6 are the right number in the wrong line or column, such as
  quantity and price swapped, and 2 are what should be there where the page prints nothing or a misprint. On the handwritten slips 16 amounts were off by Rs 2.6 lakh, 4 of them the amount to pay, and none was accepted.
  These are differences on test pages, most of them made up, not money anyone lost (`python scripts/money.py`; the receipts in rupiah and ringgit are left out).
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
| `scripts/money.py` | By how many rupees the misread amounts were off, and how much of that the checks stopped |
| `patram_trust/portal.py` | Reads the answer a person copies from the GST portal and compares it with the bill |
| `patram_trust/sheet.py`, `scripts/make_mark_sheets.py`, `scripts/score_marks.py` | A paper that is no bill: 20 made-up mark sheets and the sums found on them |
| `scripts/score_redaction.py` | Patram's redaction, tried on the handwritten slips |
| `docs/people_test/` | A small test with people: does checking only the marked values save time, and do more errors stay in? Two people took it, both from the project: 0.9 and 0.7 minutes a bill against 2.8 and 1.1, and 3 and 1 wrong values left against 8 and 8. A first impression, no proof; its limits are in the folder |
| `scripts/record_demo.py`, `docs/video_script.md` | Records the demo for the video, and how the video is made |
| `scripts/demo.py`, `docs/demo/` | The demo. The page also works from any static web server; the checks then run in the browser |
| `docs/demo/reader.js`, `patram_trust/upload.py` | Somebody's own bill on that page: read through Patram's API from inside the browser, without a server of ours |
| `scripts/check_document.py` | Your own bill, on a GPU or through the API |
| `scripts/smoke_test.py` | Is this computer ready? New bills through the whole command |
| `patram_trust/sense.py`, `patram_trust/anomalies.py`, `scripts/score_sense.py` | Does the document make sense? A warning beside the decisions, and how often it is wrong |
| `scripts/check_release.py` | Looks for keys, identity numbers and private bills in every file and commit |
| `patram_trust/` | The checks. Start with `decide.py` (GST invoices), `bill.py` (any receipt), `slip.py` (mandi slips), `paper.py` (is the paper wrong?) |
| `results/` | Patram's saved answers, the frozen rules with their fingerprints, and the published numbers |
| `tests/run_all.py` | All tests, about a minute |
| [docs/changes.md](docs/changes.md) | What we changed after the first scores, what it brought and what it cost |
| [docs/lab-notes.md](docs/lab-notes.md) | Every experiment, all files, how to generate the pages and run Patram again |
