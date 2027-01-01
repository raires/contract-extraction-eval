# Experiment log

What was tried, what worked, what did not, and what it cost. Numbers come from `results/`; the
cost of each paid run is in `results/spend_log.jsonl`. Rounds 1 to 3 and 6 are on dev, rounds 4 and 5 on test.

## Spend

| Stage | USD |
|---|---:|
| Before the corrections (prompt v1) | 1.37 |
| Scoring v1 again after fixing the scorer | 0.00 |
| After the corrections (prompt v2) | 1.39 |
| Image route (prompt v2) | 3.45 |
| Final run on test, text route | 3.83 |
| Prompt v3 on dev, Luna | 0.08 |
| Second test on unseen contracts, Luna | 0.47 |
| OCR and simulated scans, Luna | 0.24 |
| **Total** | **10.83** |

| Run | Model | Contracts | USD | Running total |
|---|---|---:|---:|---:|
| text_v1_luna_dev_rare | gpt-6-luna | 7 | 0.0153 | 0.0153 |
| text_v1_luna_dev_sample | gpt-6-luna | 40 | 0.0595 | 0.0748 |
| text_v1_sol_dev_rare | gpt-6.2-sol | 7 | 0.2734 | 0.3482 |
| text_v1_sol_dev_sample | gpt-6.2-sol | 40 | 1.0246 | 1.3728 |
| text_v2_luna_dev_rare | gpt-6-luna | 7 | 0.0174 | 1.3902 |
| text_v2_luna_dev_sample | gpt-6-luna | 40 | 0.0651 | 1.4552 |
| text_v2_sol_dev_rare | gpt-6.2-sol | 7 | 0.2731 | 1.7284 |
| text_v2_sol_dev_sample | gpt-6.2-sol | 40 | 1.0336 | 2.7620 |
| image_v2_luna_dev_rare | gpt-6-luna | 7 | 0.0438 | 2.8058 |
| image_v2_luna_dev_sample | gpt-6-luna | 40 | 0.1381 | 2.9439 |
| image_v2_sol_dev_rare | gpt-6.2-sol | 7 | 0.8104 | 3.7543 |
| image_v2_sol_dev_sample | gpt-6.2-sol | 40 | 2.4576 | 6.2119 |
| text_v2_luna_test_rare | gpt-6-luna | 13 | 0.0320 | 6.2439 |
| text_v2_luna_test_sample | gpt-6-luna | 100 | 0.1845 | 6.4283 |
| text_v2_sol_test_rare | gpt-6.2-sol | 13 | 0.5429 | 6.9712 |
| text_v2_sol_test_sample | gpt-6.2-sol | 100 | 3.0725 | 10.0437 |
| text_v3_luna_dev_rare | gpt-6-luna | 7 | 0.0162 | 10.0598 |
| text_v3_luna_dev_sample | gpt-6-luna | 40 | 0.0649 | 10.1248 |
| text_v3_luna_test_fresh, stopped | gpt-6-luna | 226 | 0.3105 | 10.4353 |
| text_v3_luna_test_fresh, finished | gpt-6-luna | 226 | 0.1560 | 10.5913 |
| ocr_v3_luna_dev_sample | gpt-6-luna | 40 | 0.0523 | 10.6436 |
| scan_ocr_v3_luna_dev_sample | gpt-6-luna | 40 | 0.0505 | 10.6941 |
| scan_image_v3_luna_dev_sample | gpt-6-luna | 40 | 0.1362 | 10.8303 |

Sol accounts for $9.49 of the total and Luna for $1.34. OpenAI lists a batch mode at half price. It was not
used; it would suit runs that do not measure latency.

Cost is computed from the tokens OpenAI reported, at standard prices, not read from an invoice.

## Round 1: prompt v1

Reading the errors showed four causes:

| Cause | Example | Correction |
|---|---|---|
| Prompt: "cap on liability" was too narrow | CUAD also labels exclusions of indirect damages and sole remedies | Definition widened |
| Prompt: non-renewal read as termination | "written notice at least 65 days prior to the end of the Initial Term" | Excluded in the definition |
| Scorer: too strict | "PRC" was not China; "SP. z o.o." and "a division of ..." counted as part of the name; "California; United States" was not California | Normalization fixed |
| Model: Luna edited quotes | "by and between Magenta Therapeutics, Inc. ... and Bachem" | Stronger instruction |

Before changing the prompt, the wider definition of the cap was checked on the labels of all 171 dev
contracts: 59 contracts that exclude indirect damages have the label and 2 do not.

## Round 2: prompt v2

Precision / recall on the dev sample (40 contracts). "v1 rescored" is the same v1 answers with the
corrected scorer, so it separates the effect of the scorer from the effect of the prompt.

| Field | Luna v1 | Luna v1 rescored | Luna v2 | Sol v1 | Sol v1 rescored | Sol v2 |
|---|---:|---:|---:|---:|---:|---:|
| governing law | 0.94 / 0.92 | 1.00 / 0.97 | 1.00 / 0.97 | 0.97 / 0.94 | 1.00 / 0.97 | 1.00 / 0.97 |
| agreement date | 0.88 / 0.86 | 0.88 / 0.86 | 0.89 / 0.89 | 0.89 / 0.89 | 0.89 / 0.89 | 0.89 / 0.89 |
| expiration date | 0.84 / 0.78 | 0.84 / 0.78 | 0.81 / 0.78 | 0.80 / 0.74 | 0.80 / 0.74 | 0.80 / 0.74 |
| parties | 0.89 / 0.83 | 0.92 / 0.85 | 0.92 / 0.85 | 0.89 / 0.88 | 0.91 / 0.90 | 0.93 / 0.91 |
| cap on liability | 1.00 / 0.41 | 1.00 / 0.41 | 0.76 / 0.94 | 0.92 / 0.71 | 0.92 / 0.71 | 0.77 / 1.00 |
| termination for convenience | 0.62 / 0.71 | 0.62 / 0.71 | 0.79 / 0.79 | 0.65 / 0.79 | 0.65 / 0.79 | 0.85 / 0.79 |
| most favored nation | 1.00 / 1.00 | 1.00 / 1.00 | - / 0.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

**Worked**

- Cap on liability: recall went from 0.41 to 0.94 (Luna) and from 0.71 to 1.00 (Sol).
- Termination for convenience: invented answers fell from 6 to 3 (Luna) and from 6 to 2 (Sol).
- Scorer: governing law precision reached 1.00 for both models at no cost.
- Quotes rejected for Luna fell from 7 to 2. Sol had none in either round.

**Did not work, or got worse**

- Cap on liability: the wider definition also invites false positives. Invented answers rose from
  0 to 5 (Luna) and from 1 to 5 (Sol), and precision fell.
- Most favored nation: Luna found 7 of 7 clauses in the extra set with v1 and 5 with v2, and lost the only
  one in the sample. Its definition did not change, so this is either a side effect of the longer
  prompt or variation between runs. Sol found all of them both times.
- Expiration date did not improve. No change was aimed at it, and it stays the weakest typed field.

**Decision (Rodrigo, 2026-12-22):** keep prompt v2 and stop tuning the text route on these contracts.

Each contract ran once per prompt, so variation between runs has not been measured.

## Round 3: image route

### Setup

- Each PDF page is rendered with PDFium as a grayscale PNG at 150 dpi (1240 x 1755 pixels) and sent
  with detail "high" and `store=false`. The prompt is v2 except for one sentence, which says that the
  contract arrives as images. Schema, contracts and scoring are the same as in the text route.
- Quotes are still checked against the PDF text, so a reading error in an image can reject a quote.
- The dev PDFs are clean digital pages, all A4. This tests reading a rendered page, not a scan.
- OpenAI documents the image token formula for sibling models, but not for these two. The estimate
  assumes the same formula: 2,145 patches x 1.2 = 2,574 tokens per page. The first paid run
  measured about 2,566, and the whole round cost what was estimated.
- The token counting endpoint was not used: the documentation does not say whether it is free.

### Result

Precision / recall on the dev sample, 40 contracts (`results/route_comparison.json`). "Image, first
check" is the score before the correction below. The text columns use the corrected check.

| Field | Luna text | Luna image, first check | Luna image | Sol text | Sol image, first check | Sol image |
|---|---:|---:|---:|---:|---:|---:|
| governing law | 1.00 / 0.97 | 1.00 / 0.94 | 1.00 / 0.97 | 1.00 / 0.97 | 1.00 / 0.97 | 1.00 / 0.97 |
| agreement date | 0.89 / 0.89 | 0.88 / 0.86 | 0.89 / 0.89 | 0.89 / 0.89 | 0.89 / 0.89 | 0.89 / 0.89 |
| expiration date | 0.81 / 0.78 | 0.83 / 0.74 | 0.83 / 0.74 | 0.80 / 0.74 | 0.78 / 0.67 | 0.78 / 0.67 |
| parties | 0.92 / 0.90 | 0.95 / 0.64 | 0.94 / 0.82 | 0.93 / 0.91 | 0.95 / 0.78 | 0.91 / 0.88 |
| cap on liability | 0.76 / 0.94 | 0.80 / 0.94 | 0.76 / 0.94 | 0.77 / 1.00 | 0.79 / 0.88 | 0.80 / 0.94 |
| termination for convenience | 0.79 / 0.79 | 0.89 / 0.57 | 0.90 / 0.64 | 0.85 / 0.79 | 0.77 / 0.71 | 0.79 / 0.79 |
| most favored nation | - / 0.00 | - / 0.00 | - / 0.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

| | Luna text | Luna image | Sol text | Sol image |
|---|---:|---:|---:|---:|
| Cost per contract, USD | 0.0016 | 0.0035 | 0.0258 | 0.0614 |
| Latency p95, seconds | 14.8 | 15.1 | 7.1 | 10.2 |
| Quotes rejected, first check | 2 | 17 | 0 | 10 |
| Quotes rejected, corrected check | 0 | 5 | 0 | 3 |

**Correction (Rodrigo, 2026-12-23), cost 0.00.** The first check ignored only white space. In the
image route the model adds or drops a comma, changes a capital letter, or types a normal semicolon
where the PDF has a look-alike character, and right answers were rejected. The check now compares
letters and digits in order, for both routes, and the saved answers were scored again. Accents and
Chinese characters still have to match. Rounds 1 and 2 above keep the scores of the first check.

**Worked**

- Images and the strict schema work together. Every answer fitted the schema at the first attempt.
- The corrected check raised the recall of parties in the image route from 0.64 to 0.82 (Luna) and
  from 0.78 to 0.88 (Sol).
- On governing law and agreement date, both routes have the same recall.

**Did not work**

- Images did not beat text on recall in any field, and cost more than twice as much.
- The losses are not proven either. In parties, the paired 95% interval of the change in recall is
  -0.21 to 0.01 for Luna and -0.09 to 0.00 for Sol.

**Not done:** another image run with a new prompt, about $3.45. The route showed no advantage to build on.

## Round 4: final run on test

The full table is in `README.md`. Estimate 4.36, real cost 3.83.

**Worked**

- Every answer fitted the schema at the first attempt, and only 1 quote was rejected in 200 answers of the test sample.
- Governing law, agreement date and cap on liability kept a recall of 0.94 or more in both models.

**Did not work**

- No field shows a difference between the models outside the paired 95% interval, and Sol costs
  17 times more per contract.
- The gap in parties precision comes mostly from one contract, GWG Holdings: Luna listed every trust in
  a schedule. Without it, precision is 0.92 for Luna and 0.93 for Sol.
- Most favored nation is weak in both. In the separate set of 13 contracts that have the clause, Luna
  found 8 and Sol 9. On dev, Sol had found all of them, so dev was too optimistic.
- Agreement date: each model gave a date for 7 contracts without a labelled one. In most of them the
  contract states an effective date or a signing date that CUAD does not count.

No change was made after seeing these results.

**Review (2026-12-25), cost 0.00.** Every saved run was scored again and the published numbers came out the
same. The comparison files, first made with scripts outside the repository, now come from
`contracteval compare` (commit `f925a1e`). `scripts/compare_parsers.py` repeats the parser comparison: same passage counts, but
10.7 s and 525.0 s on a busy machine, so the first timing was kept. The README gained the caveats that were missing: how many contracts lack each
field, pages without text, test labels used to write the name rules, and limits of the scorer.

**Decision (Rodrigo, 2026-12-23):** the text route with Luna, with human review where `README.md` says so.

## Round 5: fixes, then a second test on unseen contracts

### Plan, written and committed before the run

Known limits of the scorer, the quote check and the prompt were fixed (Rodrigo, 2026-12-25). Scoring the
same 100 contracts again would prove nothing, because their errors had been read. The new measurement uses
the 226 test contracts that were never sent to a model (`test_fresh` in `data/split.json`).

| Fix | Before | Now |
|---|---|---|
| Scorer | "Dialog (UK) Ltd." lost "UK" | Parentheses inside a name are kept |
| Scorer | A company with "party" in its name was dropped | Dropped only in phrases about the parties |
| Scorer | A blank line in a label counted as a party | Ignored |
| Quote check | "1.5" matched "15" | Decimal points have to match |
| Quote check | Any length | At least 4 letters and digits |
| Quote check | Did not look at the value | Counts values that their quote does not state (`not_in_quote`), for governing law, agreement date and parties. They are still scored |
| Prompt v3 | One blank party name removed all the parties | Only the blank one is left out |

- The rules were written from dev labels. The problems themselves were known from all the labels and, for the
  prompt, from errors of the first test.
- One Luna run on dev checked prompt v3. No field got clearly worse, and nothing was tuned after it.
- Code, prompt and sets are frozen in the commit that adds this text. Luna runs once on the 226 contracts.
- **Rule for Sol:** it runs only if Luna holds up, which means that in no field the whole 95% interval of
  precision or recall is below the value of the first test, and that at most 5% of the outputs are invalid.
- Sol gets a fixed random sample of 75 of the 226 (`test_fresh_sample`), because 100 would pass the spend
  cap of $14. Both models are compared on those 75.
- 33 of the 226 share a company with a contract of the first test.
- No contract of the 226 has a most favored nation clause, since all of those were already used. For that
  field the run only shows invented values.

### Result

The table is in `README.md`. Luna did not pass the rule, because of governing law precision, so Sol did not run.

- **Worked:** the other fields held, and prompt v3 no longer drops every party of a blank template.
- **Did not work:** the scorer had one more gap, "United States of America". It caused 6 of the 12 governing law errors.
- **The rule had a flaw:** most favored nation could only fail or be undefined, since no contract has the clause. Governing law
  fails without it, so the outcome is the same.
- **Interruption:** Windows ran short of memory and the run was stopped part way. It was finished from the cache with the same
  code, and no saved answer was asked for twice. Up to 4 calls in progress may have been billed by OpenAI without being counted here,
  less than $0.05.

No change was made to the scorer, the prompt or the numbers after seeing these results.

**Decision (Rodrigo, 2026-12-25):** keep the choice per field, do not run Sol on `test_fresh_sample`, and stop measuring
here. The version of `contracteval compare` that needed that run was removed.

## Round 6: OCR and simulated scans

### Plan, written and committed before the paid runs

The project asks about OCR, but rounds 1 to 5 read the text layer of the PDFs, so no OCR was tested. This round
closes that gap (Rodrigo, 2027-01-01). It reopens the decision to stop measuring for this one question only.

| Run | What the model sees |
|---|---|
| `ocr` | RapidOCR text of clean page images |
| `scan_ocr` | RapidOCR text of simulated scans |
| `scan_image` | The same simulated scans, as images |

- **Contracts and model:** the 40 contracts of the dev sample, Luna, prompt v3, scorer 2, `store=false`, one run
  each. Dev, because every test contract is used. The prompt was tuned on these contracts through the PDF text.
- **Simulated scan:** each page at 200 dpi in grayscale, tilted up to 1 degree, blurred (0.8 px), 15% noise, JPEG
  quality 40. It was set by eye on one page, before any model call. A harsher version (1.5 degrees, 1 px, 30%)
  was tried on the same page and dropped, because it looked worse than an ordinary office scan. The OCR made many
  errors on it, so this round says nothing about very bad scans.
- **Resolution:** OCR reads 200 dpi and the model sees 150 dpi, the limit used in round 3. Each route gets its usual input.
- **OCR:** RapidOCR 3.10.1 with its default models, on this computer, at no cost. No other engine was tried.
- **Quote check:** in the OCR routes a quote is searched in the OCR text, which is all a real pipeline would have. In
  the image route it is searched in the PDF text, as in round 3, which a real scan would not have. The checks are
  not equal, so everything is scored twice, with and without the check.
- **Rule:** the routes differ in a field only if the paired 95% interval of the change excludes zero both with and
  without the quote check. Otherwise the cheaper route is preferred. Seven fields and two metrics are compared, so one
  difference alone can be chance.
- **Money:** estimate $0.27, approved up to $0.40. The cap in `config.toml` is lowered to $10.99 for this.
- Nothing is changed or repeated after seeing the results, whatever they are. Sol does not run.

### Result

Estimate 0.27, real cost 0.24. The table with the quote check is in `README.md`. Without it, precision / recall are:

| Field | PDF text | OCR, clean page | OCR, simulated scan | Image, simulated scan |
|---|---:|---:|---:|---:|
| governing law | 1.00 / 0.97 | 1.00 / 0.97 | 1.00 / 0.97 | 1.00 / 0.97 |
| agreement date | 0.89 / 0.89 | 0.89 / 0.89 | 0.91 / 0.89 | 0.89 / 0.91 |
| expiration date | 0.80 / 0.74 | 0.80 / 0.74 | 0.83 / 0.74 | 0.77 / 0.74 |
| parties | 0.90 / 0.89 | 0.88 / 0.88 | 0.89 / 0.88 | 0.90 / 0.89 |
| cap on liability | 0.77 / 1.00 | 0.68 / 1.00 | 0.76 / 0.94 | 0.71 / 1.00 |
| termination for convenience | 0.79 / 0.79 | 0.79 / 0.79 | 0.85 / 0.79 | 0.83 / 0.71 |
| most favored nation | 1.00 / 1.00 | - / 0.00 | 1.00 / 1.00 | - / 0.00 |

**Worked**

- OCR plus Luna is level with the PDF text, on clean pages and on the scans. Every output fitted the schema at the first attempt.
- OCR kept 358 of 366 labelled passages on clean pages, as many as the PDF text, and 350 on the scans.

**Did not work, or is not shown**

- Images had no advantage on the scans and cost 2.7 times more. No difference passes the rule in any field, in either
  direction, so this does not prove that the routes are equal.
- Cap on liability has more invented answers with OCR of clean pages (8) than with OCR of scans (5), although the scans
  are harder to read. Worse input cannot explain that, so it shows how much single runs vary.
- Most favored nation has one contract in this sample, so it says nothing.
- One contract gave the same OCR text in both versions. Its saved answer was used twice, and the cost per contract counts it
  in both runs; the spend log counts it once.

No change was made to the code that scores, the prompt or the scan after seeing these results. The choice per field stays.


## Labels that look wrong

Checked in the contract text. The labels were **not** changed: fixing them only where a model
disagreed would inflate the scores.

| Contract | Field | Label | Contract text |
|---|---|---|---|
| FTE Networks, 2016 | parties | "FRE Networks" | "FTE Networks, Inc." |
| Gridiron BioNutrients, 2017 | parties | "Northern America Chapter" | "Northern California Chapter" |
| Pacificap Entertainment, 2005 | governing law | California | No governing law clause; California is only the place of arbitration |
| Chaparral Resources, 2000 | agreement date | 2000-01-03 | That is the date of a power of attorney; the contract is headed January 31, 2000 |
| WorldWide Strategies, 2005 | agreement date | redacted, "200_" | The cover says September 14, 2005 |
| Fulucai Productions, 2013 | expiration date | none | "2 years Commencing: November 15, 2012" |
