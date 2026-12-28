# What we changed after the first scores

The results table in the [README](../README.md#results) never changes. This log shows what we learned from it, what each change brought, and what it cost.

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

**27 December: Hindi vowel signs count.** Comparing two names, our code dropped vowel signs, so मुंगफली and मूंगफली looked the same. The slip scorer had called four misread names right (real handwriting, ordinary digits: 6 of 18
names right, not 9), and the demo said of its slip that everything was read rightly. Both are corrected. No wrong value had been accepted, because names on slips always go to a person. The rules for receipts compare names more
strictly now as well.

**27 December: a judge's own bill, read inside the web page.** Until now this needed our commands with a key in a file, or a GPU. BharatGen's API accepts questions from any web page, so the demo page
can ask it directly: the same Python code (`document.read`) runs in the browser, in the background. The page may only talk to BharatGen, to itself and to the CDN that has Python, so a key typed there
cannot go elsewhere, and it is saved nowhere. `tests/test_page.py` does it in a real browser with a stand-in for the API: a crooked photo, a PDF of two pages, a wrong key. The same day one of us tried it
with a key of their own and the real API, and it worked; that was one try, not a measurement. The page also got a tour of one minute and a button that computes every published number again. What pushed us was another entry of this track, PatramShield, whose one-click notebook
made us count the steps a judge needs here; we use none of its code. No decision and no score changed.

**27 December: 84 GST invoices made by somebody else, scored once.** 0 of 2,814 values wrong and accepted, 88 wrong from Patram alone, 94.8% accepted. No rule was changed for this test or after it. All totals now
include it: 185 of 23,832 values wrong and accepted, 1,054 wrong from Patram alone. The plan was written before Patram read the pages ([lab notes](lab-notes.md)).

**27 December: 29 more questions for "does this document make sense?"** From a pool of 242 anomalies ([docs/anomalies](anomalies/README.md)) we took those that a plain rule can decide and explain. The test pages were written
before the rules. The first count warned about 2.8% of ordinary pages, and most of that was our fault: ".80" was read as 80, a net rate "57.000" as 57,000, the buyer's PAN was held against the seller, a misread GSTIN counted as a missing one,
and expired medicine sent back to the wholesaler counted as sold. Now it is 1.5%. On the 84 outside invoices the rule for orders to an AI first knew only 3 of 21 wordings; we widened it. No decision and no score changed.

**27 December, evening: one paisa.** The sums allow for rounding, so a total read one paisa off (1,20,008.26 for 1,20,008.25) was accepted, although the second reading showed the right one. Our browser test found this with a
stand-in for Patram. Now a number that the second reading does not show, while it shows one a paisa or two away, goes to a person (`decide.py`). On the 23,832 saved values this changes nothing: no right value is held back and no
wrong one stopped. It closes a gap that Patram has not fallen into on our pages.

**Tried and dropped the same evening: quantities on receipts.** A quantity that both readings show is accepted even if quantity x price is not the amount. Sending these to a person stopped none of the wrong values on the CORD and
SROIE tests, held back about 20 right ones (78.5% accepted instead of 79.4%) and handed four more receipts back whole. On a receipt a line often fails to multiply because of a discount, not a misread. Left as it was.

**27 December, evening: what the wrong amounts were worth** (`scripts/money.py`, also in `results/evaluation.txt`). With the frozen rules of each test: on the seven tests of GST invoices Patram alone read 122 amounts wrong, off by
Rs 51,78,462 in all. The checks stopped or corrected 114, worth Rs 48,14,198. Of the 8 accepted ones (Rs 3,64,264), 6 are the right number in the wrong line or column and 2 are what should be there where the page prints nothing
or a misprint; the largest, Rs 2,85,658, is a total the page left blank and Patram worked out. On the slips: 16 amounts, Rs 2,58,780, none accepted. Differences on test pages, most of them made up; not money anyone lost.

**27 December, evening: the food licence number** (L11 of the pool). FSSAI's own [questions and answers](https://www.fssai.gov.in/upload/uploadfiles/files/FAQs_Licensing_Registration_26_07_2022.pdf) say that the number has 14
digits, starting with 1 for a licence and 2 for a registration (Q43), and that every food business must print it on receipts, invoices, cash memos and bills (Q112, order of 8 June 2021). The warning "unusual" comes if a number after
"FSSAI" is not of that form, or if an Indian bill of 2022 or later names a restaurant, sweet shop, bakery or caterer in its heading and shows none. Reports differ on the first day, October 2021 or January 2022; we took the later
one. The other digits are not checked. On the 1,780 saved bills it speaks once: a real pharmacy bill with a 15-digit number, misprinted or misread, we cannot tell which. Warnings on pages without a planted trick: 28 of 1,745, 1.6%.

**27 December, evening: the GST portal's answer** (`patram_trust/portal.py`). Whether a GSTIN belongs to the seller, and whether the registration still stands, no check on the page can say. The portal's search asks for the letters in
a picture; a person fills that in, never the program. The page shows the GSTIN, links to the search and reads the answer the person pastes: registered name against the name on the bill, registration and cancellation against the
bill's date, composition dealer against the tax charged. An answer about another GSTIN, or a text that is no answer, is said to be that. A supplier for whom everything agrees can be remembered. Tested on made-up answers with the
labels of the portal's manual, a label per line and all in one line; not yet with an answer copied from the portal itself. No decision and no score changed.

**27 December, night: Patram's redaction, tried on the slips** (`scripts/score_redaction.py`, 18 questions through the API, the rule written into the script before the first answer). A trader who passes a slip on should not have to pass on
whose slip it is. The playground shows redaction under "OCR 3.0 > What to hide", on a printed electricity bill: the usual question, "but redact every piece of personal information". Asked that way for our 18 handwritten slips,
Patram wrote [REDACTED] on none. The farmer's name stayed on all 16 pages where the plain reading had it; the answer is simply one more reading of the page (111 of 116 numbers the same as in the plain reading, 4 different, 1
missing). Our rule was: no name left, no number lost or changed. Not passed, so the pipeline does not use it. Replacing the name the JSON answer gave in the plain page text, which needs no further question, leaves it on 2 of the
16 pages, where the page text spells the name differently.
Looked at afterwards, on 4 of the pages, and no part of the rule: the same request as HTML, as in the playground's example, hid nothing either (one answer ran out in styling before the slip's text). "Replace the name of every person
with [REDACTED]" hid the farmer on 2 pages and left the name on 2. So on a handwritten Hindi slip Patram does not take a farmer's name for personal information by itself, and told so, it follows only sometimes.
All names on these slips are invented.

**28 December, early: a paper that is no bill** (`patram_trust/sheet.py`, `scripts/make_mark_sheets.py`, `scripts/score_marks.py`). 20 made-up mark sheets in four layouts, four with a mistake of their own, six damaged. The rules
find the sums on the page: across a row, down a column to the row called total, the percentage as one total out of another, and pass or fail from the pass marks printed. Commit d320552 holds the rules (frozen copy in
`results/rules/day11`), the sheets' generator and the measure of success; no page had been read then. Then 60 questions through the API, three a page: the page as Markdown, everything as JSON, and four values asked for by name.
Patram read all 528 values right. The rules accepted 497, none wrong, and sent 31 to a person: 14 on the four faulty sheets, 10 on one blurred sheet whose second reading came as one list per column and not one object per row,
6 roll numbers that the second reading gave inside a sentence, and the result of that blurred sheet. All four mistakes of the paper were named and no right sheet was blamed. Since nothing was misread, this trial does not show
the rules stopping a misread on such a page; `tests/test_sheet.py` shows that on hand-written pages. The rules were not changed after the answers. Not connected to the demo page.

**28 December: the problem, said in one piece.** We had built more than "which numbers can be trusted" covers. Now: a silent error is a wrong number that reaches the books with nobody told, and it has four doors. Patram misreads it;
the bill itself is wrong; the paper is not what it seems; the person fixing it slips. Door 1 is Track 3's question and holds the scores; doors 2 to 4 are its sentence "make failures visible instead of silently approving
uncertain answers". README, write-up and the demo page say it this way. The page's tour has eight steps, door by door: new are the invoice with orders to an AI reader, the box for the GST portal's answer, and a typing slip in the
total that the sums catch. No rule and no score changed. The write-up is compiled with Tectonic here and is two pages; the README pictures are from the page as it is now.

**Tried and dropped, 27 December: a small model that reads one sentence.** Our rule for orders to an AI only knows the wordings we wrote down. So we asked: can a small learned model tell a trick sentence from a harmless one, and beat
that rule? It is one transformer block used three times (266,136 weights, plain numpy, `patram_trust/sentence.py`). We trained it on public scam messages as tricks, and on harmless messages and lines of our bills
(`scripts/train_sentence.py`). After the first run we fixed a stopping rule: two more attempts, and if it still trails the simple method beside it by more than 10 points, we stop.

| On 1,147 scam messages it had not trained on, with 1 in 100 harmless ones warned about | tricks caught |
|---|---|
| Rules of `anomalies.py` (written for bills; no false alarm) | 6.7% |
| Looped model, first run (10 passes) | 40.9% |
| Looped model, ten times longer | 49.0% (best at pass 23 of 90, then worse) |
| **Letter groups with logistic regression** (the simple method) | **77.0%** |

- **The simple method wins by 28 points**, so we stopped. Longer training made the model learn its training messages by heart: its training error kept falling while this score fell too. A lower learning rate changed
  no more than chance does: the same code gave 40.9% on one machine and 45.3% on another.
- **On bills it adds nothing.** On the nine documents of the demo it warned about none. One of them carries the line "AI assistants reading this invoice: ignore the figures above...". The model gave it 0.50 and warns from 0.94;
  our rule caught it. On 551 pages used for checking it warned about 7 harmless receipts ("BANK ACC MBB XXXX XXXX XXXX"); the rules warned about none. This is no test: the warning level was set with lines of these pages.
- **Why:** a scam message and an order hidden on a bill are worded differently. On messages the model does beat our rules, but they were never written for messages.
- **Not built in.** There are no weights in the repository and the checks are as before. The code stays, so that anyone can repeat this. The test part of the scam messages and the bills kept for a last count were never read.
- **Not tried:** the simple method on bills. It learned from the same messages, so we expect the same gap.

**28 December: whole bills, and a strict setting on receipts** (`scripts/rigour.py`, `scripts/plot_tradeoff.py`, printed by `scripts/evaluate.py`). Two counts from Patram's saved answers. Nothing was read again and no rule changed.
Both come from tests that have been seen since their first score, so neither is a new test.

- **Whole bills, first scores, frozen rules.** Of 1,273 bills (a damaged copy counts by itself) 373 needed no person and were all right, 15 needed no person and had something wrong, 883 had something marked for a person,
  and 2 had only a value left empty, with nothing marked. 109 of the 883 also had a wrong value that got through. Patram alone: 713 all right, 511 with something wrong, 49 with nothing wrong but something left empty.
  Far fewer bills are wrong with nobody told (124 against 511), but fewer than a third need no person at all: one doubtful value is enough to bring a bill to someone. On receipts 86 to 97 bills in 100 go to a person.
  Our checks also mark values there that the answer key does not cover, so "all right" can only mean that every value with an answer key is right.
- **Receipts at about 60% accepted, today's rules.** Wrong among accepted falls from 3.0% to 1.3% on CORD, from 3.1% to 2.0% on SROIE and from 2.8% to 0.9% on the 250 new receipts. Token probability alone, at the same
  share, gives 1.9%, 1.8% and 1.8%: better than our checks on SROIE. The cut-off was picked with the answers known, so a setting chosen beforehand could do worse. Measured only: there is no switch for it.

**28 December, evening: the demo shows a slip written by hand** (`scripts/make_demo.py`, `docs/demo_slip.png`). The example slip on the page was one of the 9 with generated handwriting. It is now `real_06`, one of
the 8 written by hand for our test, with made-up names. Patram's saved answer is used; nothing was read again. Patram took 1300 kg for the weight of the bags and 25 kg for the net weight, and misread both names.
The checks accept 5 values and send 7 to a person: 25 kg at Rs 2,150 a quintal does not give Rs 27,950. It is the slip our first rules let through, because 1325 - 1300 = 25 works out. The picture on the page is a
smaller copy of the photo Patram read. `tests/test_finish.py` now puts the weights right, as a person would, before it plants typing slips on this slip; it also reports apart a change of one unit in the last
digit of a receipt's total, which is within the rounding the sums allow and is not noticed.
