# When does a document make no sense? A pool of 242 anomalies, and the 29 we built

**Status, 27 December 2026: 29 of them are built** (`patram_trust/anomalies.py`), beside the older checks in `sense.py`. The whole pool is in [pool.csv](pool.csv) (opens in Excel): what is wrong, the keywords that point to it, when it is fine all the same,
how it can be noticed, and whether we notice it today.

## How the pool was made

We searched Hugging Face for 32 kinds of documents and Kaggle for invoices, receipts, bank statements and document fraud, and read the field names and descriptions of about 40 datasets.
Hugging Face has the documents; Kaggle has mostly tables of transactions. The useful ones, with the letter used in the pool:

| | Source | What it taught us |
|---|---|---|
| F | [Find it again](https://l3i.univ-larochelle.fr/app/uploads/sites/12/2024/05/ICDAR_2023_Find_it_again.pdf): 988 receipts, 163 forged by 19 volunteers | People change the total or payment (234 of the changed areas), then articles (95), number and date (82), the shop (26) |
| W | [WaterGlint audit data](https://www.kaggle.com/datasets/auditdatalab/synthetic-sap-data-for-audit-analytics-lakeside), CC BY 4.0 | Nine planted findings, such as duplicates, a switched bank account, an invoice older than its order, and harmless look-alikes beside them |
| C | [synthetic cfo](https://www.kaggle.com/datasets/syntheticcfo/synthetic-cfo-sample), non-commercial | Its authors report that a general statistical anomaly detector found 16% of the planted fraud, and 2% of its alarms were right |
| D | [invoice-extraction-benchmark](https://huggingface.co/datasets/drew-ipp/invoice-extraction-benchmark), CC BY 4.0 | 181 invoices, 7 marked "should be flagged", 174 that look odd and are fine: credit notes, freight fees, carried-forward pages |
| J | [InvoiceBenchmark](https://huggingface.co/datasets/jngb-labs/InvoiceBenchmark), MIT | Wrong totals and subtotals, hidden discounts, reverse charge |
| G | [indian-gst-invoices](https://huggingface.co/datasets/cjagadis/indian-gst-invoices), CC BY 4.0, field names only | Text on an invoice that gives orders to an AI |
| K, H | [Travel claims](https://huggingface.co/datasets/1011-Labs/AI-Driven_Document_Fraud_Claims_for_Kenyan_Travel_Insurance), [health claims](https://huggingface.co/datasets/Gritworks/synthetic-health-insurance-claims-ocr-sample) | A claim older than its event, a treatment that does not fit |
| P, B, Q, X | [Payslips](https://huggingface.co/datasets/alexdunstan/synthetic-payslips), [bank statements](https://huggingface.co/datasets/Bankstatemently/bank-statement-parsing-benchmark), [cheques](https://huggingface.co/datasets/jaganadhg/cheque-field-annotations), [prescriptions](https://huggingface.co/datasets/chinmays18/medical-prescription-dataset) | Which numbers must follow from which |
| I, M | [Scam messages](https://huggingface.co/datasets/rasheq/scam-shield-sms), CC BY 4.0, and [Indian spam SMS](https://huggingface.co/datasets/CloveAI/india-spam-sms), MIT | The words of blocked accounts, power cuts "tonight", fees for a prize |
| N | [Mandi prices 2001 to 2026](https://huggingface.co/datasets/DHIVAKARNAIDUSUNKARI/mandi-india-daily-prices-2001-2026), 76 million rows | What a crop costs on a day: for "far from the market price", not built yet |
| E, V | [Lab reports](https://huggingface.co/datasets/kantesti/LabReportBench), CC BY 4.0, and [shipping papers](https://huggingface.co/datasets/ClarusC64/maritime-bill-of-lading-document-set-coherence-risk-v0.1), MIT | A result outside its range, papers that disagree |
| A | Guides on invoice fraud, for example [Ramp](https://ramp.com/blog/invoice-fraud) | Changed bank details, vague articles, round amounts, bills split under a limit |
| L, S, O | Indian law and rules, everyday practice, our own tests | To be checked against the text of the rule before a warning quotes it |

## The eight questions

| Question | Anomalies | Typical keywords |
|---|---|---|
| T. Is there anything to check? | 23 | quotation, sample, page 2 of, cancelled |
| D. Who pays whom? | 21 | refund, change, advance, balance due, deductions |
| C. Can the dates be true? | 30 | due date, expiry, valid until, date of loss |
| A. Can the amounts be true? | 50 | total, in words, MRP, discount, opening balance, net pay |
| F. Do the things fit together? | 32 | pcs, kg, HSN, gross, tare, batch |
| L. Is it allowed, and is everyone who they say? | 36 | GSTIN, composition, IFSC, drug licence, cash |
| S. Is somebody trying to trick us? | 28 | new bank account, OTP, prize, ignore instructions |
| H. Does it fit what we already know? | 22 | invoice no, account no, order no |

A keyword never raises a warning by itself. It tells the program **which question to ask**: "expiry" on the page means "compare it with the date of the bill". The pool also names the harmless
look-alike of every anomaly, because "refund within 7 days" in the small print is no payment to the customer.

## The 30 that are built

Chosen because a plain rule decides them, the rule can say why, and no new question to Patram is needed.

| Level | Warns when |
|---|---|
| Stop and ask | T08 the bill is cancelled · T16 it is the proof of a payment · S01 orders to an AI · S02 a changed bank account · S03 a prize · S07 a request for an OTP, a PIN or a password · S12 a threat to block an account · S13 power cut "tonight" · S14 payment in gift cards or crypto · S17 a threat with arrest · S19 an app for remote control · S20 guaranteed profits · S28 "we paid you too much, send it back" |
| Cannot both be true | D01 the seller pays the customer · D04 more change than cash · D05 "paid in full" and still due · D06 an advance above the total, or a wrong balance · D09 deductions above the sale · C04 due before it was written · C07 sold after its expiry · C08 made after its expiry · A04 words and figures differ · F06 net above gross weight · L01 GST without a GSTIN · L04 a composition dealer charges GST · L25 a PAN that is not in the GSTIN |
| Unusual | T05 only page 2 of 3 · D02 a total below zero · A10 above the printed MRP · L11 a food licence (FSSAI) number that is not 14 digits starting with 1 or 2, or a food bill without one |

A warning changes no accepted value and no score.

**How often they are wrong.** `tests/test_anomalies.py` has 65 odd pages, all noticed, and 96 harmless look-alikes, all quiet; the pages were written before the rules, some were added when real pages showed a new look-alike, and the rules were
adjusted until all fitted. On 1,745 saved bills without a planted trick, all warnings together speak up on 28 (1.6%). We stop adding rules at 2%. On 84 unseen invoices: no false alarm, but only 3 of 21 orders to an AI at the first try. That shows
how such rules fail: they know the wordings somebody thought of.

**Two pages we could not settle:** two real pharmacy bills list a medicine that had expired almost a year and almost two years before the sale. Either it was sold or sent back, or both of Patram's readings were wrong; the photos are no longer on our computer.

**Not built:** what needs earlier bills (part of it is in `memory.py`), a list such as market prices, one more question to Patram, the picture itself, and kinds of documents we do not read yet. Whether a picture was made
by an AI we do not claim to know.

## Would a small model do better?

It would fit. We measured looped transformers (one or two layers used again and again) with random weights, in plain numpy, for a page of 512 pieces of text and 4 loops or 1,024 pieces and 6 loops:

| Weights | To download, 8 bits each | One page in the browser |
|---|---|---|
| 0.6 million | 0.5 MB | 0.3 s, 1.3 s |
| 1.6 million | 1.4 MB | 0.9 s (512 pieces) |
| 3.9 million | 3.3 MB | not measured; 1.4 s outside the browser (1,024 pieces) |

The demo page already loads 5.3 MB for Python, and 19.8 MB once it reads a photo, so the size is no obstacle. These models know nothing yet. What is missing is examples: we have about 100 odd pages, nearly all written by us, and a model trained on them
would learn our rules. It has to beat the rules on odd pages that somebody else made.

## Next steps

1. **A test we did not make.** The 181 invoices of source D: 7 to flag, 174 that look odd and are fine. Reading them needs Patram, so we ask first.
2. **Real forgeries.** The 163 forged receipts of source F come with their text, so the rules can run without Patram. To settle first: the licence, and that we have already seen many of the original receipts (SROIE).
   Many forgeries keep the sums right, so expect to miss a good part of them, and publish that number too.
3. **One more question to Patram** for what needs meaning: who pays whom, and which sentence is odd.
4. **Then a small model**, if there are enough examples and it beats the rules on steps 1 and 2.
