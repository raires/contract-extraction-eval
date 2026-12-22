# contract-extraction-eval

Status: milestone 1 (data) done. No model has been run and there are no extraction results yet.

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
| Governing law | Same set of places, after removing "State of", country suffixes and the like |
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

## Known limits

- Some party labels are noisy: a few hold several names in one entry or have typos.
- Removing suffixes makes "X LLC" and "X Limited" the same party.
- Three governing law labels list something that is not a place, such as a UN convention.
- The quote check does not yet test that the value follows from the quote.
