# contract-extraction-eval

Status: the text route has been scored on dev; Rodrigo has read the errors
and prompt v2 is kept. No test results yet.

**Question:** to turn contracts into validated JSON, when is a multimodal model worth its
price over OCR plus a text model, and for which fields?

Every pipeline is scored per field on [CUAD](https://www.atticusprojectai.org/cuad), a set
of commercial contracts labelled by legal experts, by The Atticus Project (CC BY 4.0). The
contracts are public and may be in the training data of the models compared.

## Run

```
uv sync
uv run contracteval download   # labels and texts, 44 MB, pinned revision and SHA-256
uv run contracteval split      # data/split.json
uv run contracteval profile    # results/dataset_profile.json
uv run contracteval run luna   # text route on dev: cost estimate only
uv run contracteval run luna --pay   # calls OpenAI, key in OPENAI_API_KEY
uv run pytest
```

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
| Governing law | Same set of places, after removing "State of", country suffixes and the like . "United States" next to a state is ignored |
| Parties | Precision and recall over names, without aliases, punctuation or suffixes such as "Inc." No fuzzy match |
| Yes/no | "Yes" is a value and "No" is `null`. Overlap with the labelled text is a separate count |

A value counts only if its quote is in the contract text, ignoring white space. Otherwise it is
treated as `null` and counted as a rejected quote.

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

These are dev numbers, after one round of corrections. The test set has not been run. What was
tried, what worked, what did not and the cost of each run are in `docs/experiments.md`.

**Parser: pypdf.** On 47 dev contracts (584 pages) its text kept 431 of 431 labelled
passages, comparing letters and digits only, in 6 s. Docling kept 428 in 381 s
(`results/parser_comparison.json`). The PDFs have a text layer, so no OCR is involved.

**Models:** `gpt-6-luna` and `gpt-6.2-sol`, reasoning effort `medium`, OpenAI Responses API with
`store=false`. OpenAI still keeps abuse-monitoring logs for up to 30 days.

Dev sample, 40 contracts, prompt v2, with 95% bootstrap intervals
(`results/text_v2_*_dev_sample.json`). An interval of 1.00-1.00 only means that there were no errors to
resample, not that the model is certain.

| Field | Have it | Luna precision | Luna recall | Luna invented | Sol precision | Sol recall | Sol invented |
|---|---:|---:|---:|---:|---:|---:|---:|
| governing law | 36 | 1.00 (1.00-1.00) | 0.97 (0.91-1.00) | 0 | 1.00 (1.00-1.00) | 0.97 (0.91-1.00) | 0 |
| agreement date | 35 | 0.89 (0.77-0.97) | 0.89 (0.78-0.97) | 1 | 0.89 (0.77-0.97) | 0.89 (0.78-0.97) | 1 |
| expiration date | 27 | 0.81 (0.63-0.96) | 0.78 (0.61-0.93) | 4 | 0.80 (0.63-0.95) | 0.74 (0.57-0.91) | 4 |
| parties | 40 | 0.92 (0.84-0.97) | 0.85 (0.75-0.94) | 0 | 0.93 (0.86-0.99) | 0.91 (0.82-0.98) | 0 |
| cap on liability | 17 | 0.76 (0.57-0.95) | 0.94 (0.80-1.00) | 5 | 0.77 (0.60-0.93) | 1.00 (1.00-1.00) | 5 |
| termination for convenience | 14 | 0.79 (0.55-1.00) | 0.79 (0.55-1.00) | 3 | 0.85 (0.62-1.00) | 0.79 (0.55-1.00) | 2 |
| most favored nation | 1 | - | 0.00 (0.00-0.00) | 0 | 1.00 (1.00-1.00) | 1.00 (1.00-1.00) | 0 |

| | Luna | Sol |
|---|---:|---:|
| Cost per contract, USD | 0.0016 | 0.0258 |
| Latency p95, seconds | 14.8 | 7.1 |
| Quotes rejected | 2 | 0 |
| Outputs that did not fit the schema | 0 | 0 |

In the separate set of 7 contracts with a most favored nation clause, Luna found 5 and Sol 7.
Spend so far: $1.37 before the corrections and $1.39 after, $2.76 in total.

## Known limits

- Some party labels are noisy: a few hold several names in one entry or have typos.
- Some labels look wrong. They are listed in `docs/experiments.md` and were not changed.
- Removing suffixes makes "X LLC" and "X Limited" the same party.
- Three governing law labels list something that is not a place, such as a UN convention.
- The quote check does not yet test that the value follows from the quote.
