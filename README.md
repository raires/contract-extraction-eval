# contract-extraction-eval

**Question:** to turn contracts into validated JSON, when is a multimodal model worth its
price over OCR plus a text model, and for which fields?

**Answer:** on clean digital PDFs, for none of the seven fields tested. Page images cost more than
twice as much as the PDF text and found no more. The expensive model cost 17 times more than the cheap
one, with no measurable gain. The choice is PDF text plus the cheap model at about $0.002 per contract, with
a person checking four of the seven fields. Details under [Choice per field](#choice-per-field).

**On simulated scans,** where there is no text layer to read, OCR plus the cheap model did as well as page images within
the uncertainty of 40 contracts, and images cost 2.7 times more. Real scans were not tested. Details under
[OCR and simulated scans](#ocr-and-simulated-scans-on-dev-2027-01-01).

**Checked again on unseen contracts:** the cheap model later ran once on 226 test contracts that no model had read
here, with a pass rule committed beforehand. It did not pass: governing law precision fell from 0.99 to 0.94, and half
of those errors come from a gap in the scorer. The other five fields that could be measured held. Details under
[Second test](#second-test-on-unseen-contracts-2026-12-25).

Every pipeline is scored per field on [CUAD](https://www.atticusprojectai.org/cuad), a set
of commercial contracts labelled by legal experts, by The Atticus Project
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Files in `results/` quote short passages
of the contracts and show the labels in a normalized form. The contracts are public and may be in the
training data of the models compared.

## Run

```
uv sync
uv run contracteval download   # labels and texts, 44 MB, pinned revision and SHA-256
uv run contracteval split      # data/split.json
uv run contracteval profile    # results/dataset_profile.json
uv run contracteval run luna   # text route on dev: cost estimate only
uv run contracteval run luna --route image   # the same with page images
uv run --with rapidocr==3.10.1 --with onnxruntime==1.32.0 python scripts/ocr_pages.py   # OCR, free, several minutes
uv run contracteval run luna --route scan_ocr   # also ocr and scan_image
uv run contracteval run luna --pay   # calls OpenAI, key in OPENAI_API_KEY
uv run pytest
```

`route_comparison.json` and `final_comparison.json` use the first scorer. The command that builds them,
`uv run contracteval compare`, is in commit `f925a1e` and is no longer in the current code.

## Decisions (2026-12-22)

**Fields.** Seven, mixing typed and yes/no, common and rare. Contracts that have each field, from
`results/dataset_profile.json`:

| Field | All 510 | Redacted | Doubtful label | Dev sample (40) | Test sample (100) |
|---|---:|---:|---:|---:|---:|
| governing law | 432 | 2 | 6 | 36 | 85 |
| agreement date | 416 | 48 | 8 | 35 | 79 |
| expiration date | 307 | 21 | 87 | 27 | 71 |
| parties | 508 | 0 | 1 | 40 | 100 |
| cap on liability | 275 | 0 | 0 | 17 | 52 |
| termination for convenience | 183 | 0 | 0 | 14 | 41 |
| most favored nation | 28 | 0 | 0 | 1 | 7 |

**What counts as correct.** The same normalization runs on labels and on answers.

| Field | Rule |
|---|---|
| Dates | Same date. Two-digit years: 00-49 are 20xx, 50-99 are 19xx. "Perpetual" is a value |
| Governing law | Same set of places, after removing "State of", country suffixes and the like. "United States" next to a state is ignored |
| Parties | Precision and recall over names, without aliases, punctuation or suffixes such as "Inc." No fuzzy match |
| Yes/no | "Yes" is a value and "No" is `null`. Overlap with the labelled text is a separate count |

A value counts only if its quote is in the contract text: the same letters and
digits in the same order, ignoring case, spaces and punctuation. Otherwise it is treated as `null`
and counted as a rejected quote. The first runs used a check that ignored only spaces. Since the second test,
decimal points must also match and a quote needs at least 4 letters or digits.

**Doubtful labels**, settled before any model output:

- Labelled text but no usable answer: left out of the score and counted.
- An answer but no labelled text: the answer is kept.
- Redacted, like `[]/[]/2020`: the right answer is `null`; any value is counted as invented and
  also shown apart.
- Expiration dates that the contract does not spell out ("five years after..."): 161 of
  307. They are scored, and also counted apart.

**Split.** By company, fixed seed: 171 contracts in dev and 339 in test. Contracts that
share a filer or a party stay on one side; the largest such group has 5 contracts. Scoring uses
40 dev and 100 test contracts, to limit cost. Contracts with a most favored nation clause
outside the samples (7 dev, 13 test) are a separate set, never mixed into the main numbers.

## Text route on dev (2026-12-22)

These are dev numbers, after one round of corrections. What was
tried, what worked, what did not and the cost of each run are in `docs/experiments.md`.

**Parser: pypdf.** On 47 dev contracts (584 pages) its text kept 431 of 431 labelled
passages, comparing letters and digits only, in 6 s. Docling kept 428 in 381 s
(`results/parser_comparison.json`, repeatable with `scripts/compare_parsers.py`). No OCR is involved here, so a page
that is only an image is not read. In the test sample, 10 of 1,689 pages have no text: 7 are scanned
pages, 4 of them in one contract, and 3 are blank. The text still holds 939 of the 943 labelled passages.

**Models:** `gpt-6-luna` and `gpt-6.2-sol`, reasoning effort `medium`, OpenAI Responses API with
`store=false`. OpenAI still keeps abuse-monitoring logs for up to 30 days.

Dev sample, 40 contracts, prompt v2, with 95% bootstrap intervals
(`results/text_v2_*_dev_sample_rescored.json`). An interval of 1.00-1.00 only means that there were no errors to
resample, not that the model is certain.

| Field | Have it | Luna precision | Luna recall | Luna invented | Sol precision | Sol recall | Sol invented |
|---|---:|---:|---:|---:|---:|---:|---:|
| governing law | 36 | 1.00 (1.00-1.00) | 0.97 (0.91-1.00) | 0 | 1.00 (1.00-1.00) | 0.97 (0.91-1.00) | 0 |
| agreement date | 35 | 0.89 (0.77-0.97) | 0.89 (0.78-0.97) | 1 | 0.89 (0.77-0.97) | 0.89 (0.78-0.97) | 1 |
| expiration date | 27 | 0.81 (0.63-0.96) | 0.78 (0.61-0.93) | 4 | 0.80 (0.63-0.95) | 0.74 (0.57-0.91) | 4 |
| parties | 40 | 0.92 (0.85-0.97) | 0.90 (0.81-0.97) | 0 | 0.93 (0.86-0.99) | 0.91 (0.82-0.98) | 0 |
| cap on liability | 17 | 0.76 (0.57-0.95) | 0.94 (0.80-1.00) | 5 | 0.77 (0.60-0.93) | 1.00 (1.00-1.00) | 5 |
| termination for convenience | 14 | 0.79 (0.55-1.00) | 0.79 (0.55-1.00) | 3 | 0.85 (0.62-1.00) | 0.79 (0.55-1.00) | 2 |
| most favored nation | 1 | - | 0.00 (0.00-0.00) | 0 | 1.00 (1.00-1.00) | 1.00 (1.00-1.00) | 0 |

| | Luna | Sol |
|---|---:|---:|
| Cost per contract, USD | 0.0016 | 0.0258 |
| Latency p95, seconds | 14.8 | 7.1 |
| Quotes rejected | 0 | 0 |
| Outputs that did not fit the schema | 0 | 0 |

In the separate set of 7 contracts with a most favored nation clause, Luna found 5 and Sol 7.
The text runs cost $1.37 before the corrections and $1.39 after.

## Image route on dev (2026-12-23)

The same contracts, models, prompt and scoring, but the model sees each page as an image and no text:
grayscale PNG at 150 dpi, detail "high", `store=false`. The PDFs are clean digital pages, so this tests
reading a rendered page and not a scan. Precision / recall on the 40 contracts of the dev sample
(`results/route_comparison.json`).

| Field | Luna text | Luna image | Sol text | Sol image |
|---|---:|---:|---:|---:|
| governing law | 1.00 / 0.97 | 1.00 / 0.97 | 1.00 / 0.97 | 1.00 / 0.97 |
| agreement date | 0.89 / 0.89 | 0.89 / 0.89 | 0.89 / 0.89 | 0.89 / 0.89 |
| expiration date | 0.81 / 0.78 | 0.83 / 0.74 | 0.80 / 0.74 | 0.78 / 0.67 |
| parties | 0.92 / 0.90 | 0.94 / 0.82 | 0.93 / 0.91 | 0.91 / 0.88 |
| cap on liability | 0.76 / 0.94 | 0.76 / 0.94 | 0.77 / 1.00 | 0.80 / 0.94 |
| termination for convenience | 0.79 / 0.79 | 0.90 / 0.64 | 0.85 / 0.79 | 0.79 / 0.79 |
| most favored nation | - / 0.00 | - / 0.00 | 1.00 / 1.00 | 1.00 / 1.00 |

| | Luna text | Luna image | Sol text | Sol image |
|---|---:|---:|---:|---:|
| Cost per contract, USD | 0.0016 | 0.0035 | 0.0258 | 0.0614 |
| Latency p95, seconds | 14.8 | 15.1 | 7.1 | 10.2 |
| Quotes rejected | 0 | 5 | 0 | 3 |

On these clean PDFs, images did not beat text on recall in any field and cost more than twice as much.
No loss of recall is outside the 95% interval either, so the clear difference is the price. The image runs cost $3.45, which makes $6.21 in total.

## Final run on test (2026-12-23)

The text route on 100 contracts of the test sample. None had been sent to a model in this project before,
and prompt, models and scorer were fixed before the run. They changed later, for the
[second test](#second-test-on-unseen-contracts-2026-12-25). One caveat: the rules that clean
company names were written in milestone 1 from the labels of all 510 contracts, test included, before
any model output. The image route was not run on
test, because it showed no advantage on dev. 95% bootstrap intervals; `results/text_v2_*_test_*.json`
and `results/final_comparison.json`.

"Invented" counts the contracts where null is right and the model gave a value.

| Field | Have it | Luna precision | Luna recall | Luna invented | Sol precision | Sol recall | Sol invented | Contracts fully right, Luna / Sol |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| governing law | 85 | 0.99 (0.96-1.00) | 0.96 (0.92-1.00) | 0 of 14 | 0.99 (0.96-1.00) | 0.96 (0.92-1.00) | 0 of 14 | 96 / 96 of 99 |
| agreement date | 79 | 0.90 (0.83-0.95) | 0.97 (0.94-1.00) | 7 of 20 | 0.88 (0.82-0.94) | 0.96 (0.92-1.00) | 7 of 20 | 90 / 89 of 99 |
| expiration date | 71 | 0.87 (0.79-0.95) | 0.77 (0.68-0.87) | 5 of 15 | 0.86 (0.78-0.94) | 0.80 (0.71-0.89) | 6 of 15 | 65 / 66 of 86 |
| parties | 100 | 0.82 (0.63-0.95) | 0.90 (0.85-0.94) | - | 0.92 (0.88-0.97) | 0.91 (0.86-0.95) | - | 81 / 83 of 100 |
| cap on liability | 52 | 0.83 (0.72-0.92) | 0.96 (0.90-1.00) | 10 of 48 | 0.84 (0.75-0.93) | 0.94 (0.87-1.00) | 9 of 48 | 88 / 88 of 100 |
| termination for convenience | 41 | 0.91 (0.81-1.00) | 0.78 (0.65-0.90) | 3 of 59 | 0.92 (0.81-1.00) | 0.80 (0.68-0.92) | 3 of 59 | 88 / 89 of 100 |
| most favored nation | 7 | 1.00 (1.00-1.00) | 0.43 (0.00-0.86) | 0 of 93 | 0.67 (0.20-1.00) | 0.57 (0.17-1.00) | 2 of 93 | 96 / 95 of 100 |

| | Luna | Sol |
|---|---:|---:|
| Cost per contract, USD | 0.0018 | 0.0307 |
| Latency p95, seconds | 11.4 | 7.1 |
| Quotes rejected | 1 | 0 |
| Outputs that did not fit the schema | 0 | 0 |

- No field shows a difference between the models outside the paired 95% interval, and Sol costs
  17 times more per contract.
- The gap in parties precision comes mostly from one contract, GWG Holdings: Luna listed every trust in
  a schedule. Without it, precision is 0.92 for Luna and 0.93 for Sol.
- Most favored nation is weak in both. In the separate set of 13 contracts that have the clause, Luna
  found 8 and Sol 9. On dev, Sol had found all of them, so dev was too optimistic.

- In 7 of the 20 contracts where the agreement date should be null, both models gave one. Each of the 7 dates
  from Luna is written in the contract, often as an effective date, but CUAD does not count it.
- Luna got parties fully right in 81 of 100 contracts. Reading the other 19: in 12 the names differ only in form
  or the label is messy, 3 are blank templates, 2 list extra parties, 1 misses the party and 1 has a wrong name.
  In the templates, prompt v2 asks for null when a value is blank "even in part", so both models also
  dropped the party that was filled in.

## Second test on unseen contracts (2026-12-25)

After the first test, known limits of the scorer, the quote check and the prompt were fixed (prompt v3,
scorer 2). The same 100 contracts could not show whether that helped, because their errors had been read. So Luna
ran once on the 226 test contracts that no model had read here. Code, prompt, contracts and a pass rule
were committed first, in `e8b8a69`. The numbers are in `results/text_v3_luna_test_fresh.json`.

| Field | Have it | Precision, first test | Precision, second test | Recall, first test | Recall, second test | Invented |
|---|---:|---:|---:|---:|---:|---:|
| governing law | 191 | 0.99 | 0.94 (0.90-0.97) | 0.96 | 0.94 (0.90-0.97) | 0 of 32 |
| agreement date | 189 | 0.90 | 0.95 (0.92-0.98) | 0.97 | 0.97 (0.94-0.99) | 5 of 34 |
| expiration date | 140 | 0.87 | 0.89 (0.83-0.94) | 0.77 | 0.81 (0.73-0.87) | 9 of 48 |
| parties | 226 | 0.82 | 0.87 (0.82-0.91) | 0.90 | 0.88 (0.85-0.92) | - |
| cap on liability | 123 | 0.83 | 0.89 (0.84-0.94) | 0.96 | 0.95 (0.91-0.98) | 14 of 103 |
| termination for convenience | 80 | 0.91 | 0.89 (0.81-0.95) | 0.78 | 0.78 (0.68-0.86) | 8 of 146 |
| most favored nation | 0 | 1.00 | - | 0.43 | - | 1 of 226 |

Cost per contract was $0.0021 and p95 latency 12.8 s. Every output fitted the schema and 5 quotes were rejected.

**Luna did not pass the rule.** The rule failed if the whole 95% interval of a field was below the first test.
Governing law precision fell from 0.99 to 0.94. (Most favored nation also fails on paper, but no contract
here has the clause, so its precision can only be 0 or undefined.) Sol was to run only if Luna passed, so it has not run.

- **Governing law:** of the 12 errors, 6 are a gap in the scorer. It ignores "United States" next to a state but not
  "United States of America", and does not treat the two as the same place. This was found after the run, so it
  was **not** fixed and the 0.94 stands.
- **The other fields held**, and both agreement date and cap on liability have higher precision than in the first test.
  With different contracts, prompt and scorer, the cause cannot be separated.
- **Prompt v3:** no contract lost all its parties. In the first test, 3 blank templates did.
- **Parties** are fully right in 171 of 226 contracts. Many of the others are typos in the labels, such as "Pifzer".
- **Values not stated in their quote:** 13. Of these, 9 are right, as in "Italian Law" for Italy, so this is a reason to
  look and not proof of an error.
- **Not independent of everything before:** 33 of the 226 share a company with a contract of the first test, and the
  name rules of milestone 1 were written from the labels of all 510 contracts.
- **The scorer change hardly moves the first test.** On its 100 contracts, parties precision goes from 0.82 to 0.81 for Luna and
  stays at 0.92 for Sol (`results/text_v2_*_test_sample_rescored.json`). The first test above keeps its original scores.

## OCR and simulated scans on dev (2027-01-01)

Everything above reads the text layer of clean PDFs. This round tests OCR: Luna, prompt v3, on the 40 contracts of the dev
sample (434 pages). The plan and the rule were committed before the paid runs, in `223835b`. A simulated scan is the page
at 200 dpi in grayscale, tilted up to 1 degree, blurred, with noise and JPEG artefacts: an ordinary office scan, not a
bad one. OCR is RapidOCR, on a local computer. Precision / recall (`results/scan_comparison.json`):

| Field | PDF text | OCR, clean page | OCR, simulated scan | Image, simulated scan |
|---|---:|---:|---:|---:|
| governing law | 1.00 / 0.97 | 1.00 / 0.97 | 1.00 / 0.97 | 1.00 / 0.97 |
| agreement date | 0.89 / 0.89 | 0.89 / 0.89 | 0.91 / 0.89 | 0.89 / 0.91 |
| expiration date | 0.83 / 0.74 | 0.80 / 0.74 | 0.83 / 0.74 | 0.76 / 0.70 |
| parties | 0.90 / 0.89 | 0.88 / 0.88 | 0.88 / 0.85 | 0.91 / 0.83 |
| cap on liability | 0.77 / 1.00 | 0.71 / 1.00 | 0.76 / 0.94 | 0.73 / 0.94 |
| termination for convenience | 0.79 / 0.79 | 0.79 / 0.79 | 0.85 / 0.79 | 0.83 / 0.71 |
| most favored nation | 1.00 / 1.00 | - / 0.00 | 1.00 / 1.00 | - / 0.00 |

| | PDF text | OCR, clean page | OCR, simulated scan | Image, simulated scan |
|---|---:|---:|---:|---:|
| Cost per contract, USD | 0.0016 | 0.0013 | 0.0013 | 0.0034 |
| Model latency p95, seconds | 11.2 | 12.9 | 11.3 | 17.7 |
| Quotes rejected | 1 | 1 | 1 | 5 |

- **No field shows a difference** between OCR and images on the scans, or between OCR and the PDF text, by the rule set
  beforehand: a paired 95% interval that excludes zero, with and without the quote check. With 40 contracts only large
  differences would show.
- **So the cheaper route is preferred for scans like these:** OCR plus Luna. Images cost 2.7 times more.
- **The OCR itself lost little.** Of 366 labelled passages, the PDF text holds 358, the OCR of clean pages 358 and the OCR
  of the scans 350 (`results/ocr_quality.json`). The 8 that even the PDF text misses are shorter than the 4 letters
  or digits that the quote check asks for.
- **OCR is free here but slow:** about 5 seconds per page with two processor threads, not included in the latency above.
- **Limits:** the scans are simulated, the OCR engine is one, each run was made once, and the prompt had been tuned on
  these contracts. On a harsher setting, tried on one page, the OCR made many errors. That case was not measured.

## Choice per field

Decided by Rodrigo on 2026-12-23, from the first test, and confirmed on 2026-12-25, after the second. The percentages
below are from the first test.

Reading the errors of the second test gave no reason to change the fields that have no human review. None of the 12 in
governing law is a clear misreading. Of the 55 contracts where parties are not fully right, one is a clear miss by
Luna and two are debatable; the others come from label errors or from two forms of the same name. Rodrigo also decided
to stop there and not run Sol again, because the first test had shown no gain to confirm.

| Field | Pipeline |
|---|---|
| Governing law, agreement date, parties | Text + Luna |
| Cap on liability | Text + Luna, with a person checking each "yes": 17% of them were wrong |
| Expiration date | Text + Luna, with human review: 23% missed or wrong |
| Termination for convenience | Text + Luna, with human review: 22% missed |
| Most favored nation | Neither model alone; a person has to read the contract |

No mix of routes or models is justified by the numbers. On clean digital PDFs, page images were not worth
their price for any field. Sol makes sense only if latency matters more than cost. This table is for PDFs with a text layer.

The first test cost $3.83 and the second $0.47. The OCR round cost $0.24. The whole project cost $10.83.

## Known limits

- Some party labels are noisy: a few hold several names in one entry or have typos.
- Some labels look wrong. They are listed in `docs/experiments.md` and were not changed.
- Removing suffixes makes "X LLC" and "X Limited" the same party.
- Three governing law labels list something that is not a place, such as a UN convention.
- The scorer does not treat "United States of America" as "United States", and reads "Republic of China" (Taiwan)
  as China. Both were found in the second test and left alone, because every test contract has now been used.
  The 124 dev contracts that no model has read would be a weaker check: their labels helped write the scorer rules.
- The quote check counts values that their quote does not state, but does not reject them. For expiration dates and
  yes/no fields, code cannot tell whether the value follows from the quote.
- No real scan was tested, only simulated ones of ordinary quality, with one OCR engine.
- The errors were read and sorted into causes by Claude, the AI assistant used to build this project, and no second person
  reviewed that reading. The scores do not depend on it: code computes them from the labels.
- Each contract ran once per model, so variation between runs was not measured.

## License

The code is under the [MIT License](LICENSE). It does not cover the CUAD labels and contract
passages quoted in `results/` and `docs/`, which come from the Atticus Project under CC BY 4.0.
