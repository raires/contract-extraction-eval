# Reference: contract-extraction-eval

Material to build from. Numbers were measured on the CUAD v1 files on 2026-12-20.

## What to understand first

| Concept | Be able to explain |
|---|---|
| Precision and recall per field | Which one hurts more when a termination clause is missed |
| Structured output | Why valid JSON can still hold a false value |
| Grounding | How a supporting quote catches an invented value |
| Normalization | Why "8th day of May 2014" and "5/8/2014" must score as equal |
| OCR or multimodal | What each one loses: layout, tables, small print, cost |
| Class imbalance | Why 97% accuracy can mean the model found nothing |

## Files

In <https://huggingface.co/datasets/theatticusproject/cuad>, under `CUAD_v1/`:

| File | Use |
|---|---|
| `master_clauses.csv` | **Start here.** 510 contracts, UTF-8. For each of 41 categories: the clause text and an answer in a unified form |
| `CUAD_v1.json` | Contract text with the position of each labelled span |
| `full_contract_pdf/` | The PDFs (input to the pipelines) |
| `CUAD v1 ReadMe _ Datasheet/CUAD_v1_README.txt` | Definition of each category |

Read `master_clauses.csv` by column name. The names vary: most end in `-Answer`, but one is
`Notice Period To Terminate Renewal- Answer`.

Contract length in characters: p50 33,425, p90 122,688, max 338,211.

## Fields

33 categories are Yes/No. The other 8 are the typed ones: document name, parties, agreement
date, effective date, expiration date, renewal term, notice period and governing law.

Contracts, out of 510, that have at least one labelled span:

| Field | Contracts | | Field | Contracts |
|---|---:|---|---|---:|
| Document name | 510 | | Cap on liability | 275 |
| Parties | 509 | | Termination for convenience | 183 |
| Agreement date | 470 | | Exclusivity | 180 |
| Governing law | 437 | | Renewal term | 176 |
| Expiration date | 413 | | Non-compete | 119 |
| Effective date | 390 | | Uncapped liability | 111 |
| Anti-assignment | 374 | | Most favored nation | 28 |
| | | | Source code escrow | 13 |

### Problems in the answers

| Field | Full date | Redacted, like `[]/[]/2020` | Perpetual | Other | Blank |
|---|---:|---:|---:|---:|---:|
| Agreement date | 416 | 49 | - | 0 | 45 |
| Effective date | 323 | 35 | - | 1 | 151 |
| Expiration date | 241 | 21 | 66 | 1 | 181 |

- One date is day first (`31/01/2025`), against the documented format.
- Years often have two digits (`3/20/20`, `1/1/98`): set the century rule in the scorer.
- Blank does not always mean absent. The expiration date has a labelled span in 413 contracts
  but an answer in 329. Contract by contract, 86 have a span and no answer, and 2 have an
  answer and no span. How they are scored is in the README.
- Some answers are computed: "five years after the effective date" becomes a date. That tests
  reasoning, not only extraction, and the quote will not contain the value.
- Party answers include aliases, such as `("Distributor")`. Remove them before comparing.

## Do the PDFs test OCR?

Not as they are. In a random sample of 25 PDFs, **every page had a text layer**. To compare OCR
with multimodal models fairly, render pages to images, or add scan noise to a subset. Keep plain
text extraction as a third, very cheap route: it may win.

## Proposed output

```python
class Field(BaseModel):
    value: str | None  # normalized; None when the contract does not have it
    quote: str | None  # exact text from the contract; required when value is set
    page: int | None
```

Checks, in order: the shape is valid, the quote is in the contract (ignoring case, spaces and punctuation),
the value follows from the quote.

## Scoring

| Contract has it | Model returns | Counts as |
|---|---|---|
| yes | right value | true positive |
| yes | wrong value | false positive and false negative |
| yes | null | false negative |
| no | a value | false positive (invented) |
| no | null | true negative: report it, but outside precision and recall |

Write the scorer and its tests before any model call, with the cases above as the first tests.

## Decisions to make

| Decision | Options | Recommendation |
|---|---|---|
| Fields | 5 to 8 of 41 | governing law, agreement date, expiration date, parties, cap on liability, termination for convenience, most favored nation: typed and yes/no, common and rare |
| Parser | pypdf text, Docling, an OCR engine | pypdf: it kept every labelled passage on dev, see `results/parser_comparison.json` |
| Long contracts | whole contract, or only the relevant parts | whole contract first; retrieval only if cost or errors ask for it |
| Split | random or by company | by company |
| Rare fields | same sample or extra contracts | add contracts that have them, and report it as a separate set |

## Questions an interviewer may ask

1. Which field is worst, and why?
2. When is the multimodal route worth its price?
3. How many values were invented, and how did you catch them?
4. What did you do when the label itself was doubtful?
5. Which fields would you still send to a person, and how do you pick them?

## Sources

- CUAD, by The Atticus Project, CC BY 4.0: <https://www.atticusprojectai.org/cuad>
- Paper: <https://arxiv.org/abs/2103.06268>
- Docling: <https://docling-project.github.io/docling/>
