# contract-extraction-eval

Compares ways of turning contracts into validated JSON, field by field, with quality and cost
side by side. The result is a decision on which pipeline to use for which field.

## Dataset facts (checked 2026-12-20)

- CUAD, CC BY 4.0: credit the Atticus Project. Labels are by legal experts.
- `theatticusproject/cuad` on Hugging Face has the contract PDFs and `CUAD_v1.json`.
- `theatticusproject/cuad-qa` has one row per question and contract: 22,450 train, 4,182 test.
- `master_clauses.csv` has, for 510 contracts and 41 categories, the clause and an answer in a
  unified form. 33 categories are yes/no. Some dates are redacted, blank or computed.

## Pipelines to compare

1. Parser or OCR to text, then a text model with structured output.
2. Page images straight to a multimodal model, with the same output schema.
3. The best mix by field, if the numbers justify one.

Same schema, same contracts and same scoring for all.

## Validation

- A Pydantic schema. An absent field is `null`, never a guess.
- Each value carries the quote that supports it, and code checks that the quote is in the
  contract text. A value without a valid quote is rejected and counted.
- Invalid output gets a limited number of retries. Report the rate.

## Metrics

- Precision and recall per field. Never only the overall average.
- Invented values: the field is absent from the contract and the model filled it.
- Quote check failures, cost per contract and p95 latency.

## Traps

- Many fields are absent from most contracts, so answering `null` everywhere can look good.
  Always show how many contracts have each field.
- The PDFs carry a text layer (every page in a sample of 25), so OCR is tested only in the routes `ocr` and
  `scan_ocr`, which render the pages first. The scans are simulated. Say in the README how it was done.
- A dev/test split must keep each contract, and contracts from the same company, on one side.
- The contracts are public and may be in the models' training data. Disclose it.

## Open decisions (Rodrigo)

None. The choice per field was made on 2026-12-23 and confirmed on 2026-12-25, after the second test, see
`README.md`. The same day Rodrigo decided to stop measuring and not run Sol again. On 2027-01-01 he reopened it for one
round, OCR and simulated scans, which is done.

Decided on 2026-12-22, see `README.md`: fields, what counts as correct, doubtful labels, split,
sample sizes, pypdf as the parser, and `gpt-6-luna` and `gpt-6.2-sol` through the OpenAI API with
`store=false`. The image route uses the same two models. On
2026-12-23: the quote check ignores case, spaces and punctuation.

## Milestones

1. **Data.** Done when the fields are chosen, the split is fixed and the scorer has tests.
2. **First pipeline.** Done when the text route is scored on dev and Rodrigo has read errors.
3. **Multimodal.** Done when both routes are compared per field, with cost.
4. **Answer.** Done when the final test run and the choice per field are in the README.

Read `docs/reference.md` before starting a milestone: data facts, commands, options and sources.

## How we work

- This is a portfolio and learning project. **Rodrigo makes the decisions**: metrics, models,
  trade-offs, what a failure means. Present the options with a recommendation and wait. Do not
  settle an item under "Open decisions" alone.
- Record each decision in `README.md`: what was compared, the numbers, the choice, the reason.
- Talk to Rodrigo in Brazilian Portuguese. Code, docs and commits are in English.
- Build one milestone at a time and stop at its "done when". No UI, deployment or framework
  before the milestone that needs it.

## Evaluation rules

- Choose prompts, thresholds and models on dev. Run test only for the final comparison, and
  disclose in the README any change made after seeing test results.
- Every reported number comes from a file in `results/` that records the model ID, settings,
  dataset version, date and number of items. Never type a number by hand or from memory.
- Report failures by category, not only the average. With few items, report the uncertainty.
- An LLM judge counts only after its agreement with human labels has been measured.

## Money and data

- Ask before any paid run, with an estimate. Cache paid calls and enforce a spend cap in code.
- Keys come from environment variables. Never commit keys, datasets, model weights or caches.
- Changing the visibility of the repository is Rodrigo's decision.

## Stack

Python 3.12, uv, ruff, mypy strict, pytest. Follow the conventions of the sibling project
`../eu-ai-compliance-rag` (`src/` layout, model names and prices in `config.toml`, a CLI, CI on
GitHub Actions) and look there before writing a provider, cache, spend cap, judge or tracing.

Commands (`python -m uv` if `uv` is not on PATH):

- `uv sync`, then `uv run contracteval download` (44 MB, free, into `data/raw/`).
- `uv run contracteval split` writes `data/split.json`; `uv run contracteval profile` writes
  `results/dataset_profile.json`. Neither calls a model.
- `uv run contracteval run luna|sol [--set dev_rare] [--route image|ocr|scan_ocr|scan_image]` prints a cost estimate; `--pay` calls OpenAI.
  Test sets also need `--final`. Run one at a time: the spend cap is safe only inside one process.
- The OCR routes need the text from `scripts/ocr_pages.py` (RapidOCR, free). `scripts/compare_scans.py` rebuilds
  `results/scan_comparison.json`.
- `uv run contracteval rescore NAME` scores saved answers again with the current scorer, for free.
- `results/route_comparison.json` and `results/final_comparison.json` are rebuilt at commit `f925a1e`, with scorer 1 and
  `uv run contracteval compare`. The command is no longer in the current code. `scripts/compare_parsers.py` rebuilds the parser comparison.
- Record every experiment in `docs/experiments.md`: what worked, what did not, corrections and
  spend before and after. Paid runs add themselves to `results/spend_log.jsonl`.
- Checks: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`,
  `uv run pytest`. The tests on the real CUAD files are skipped before the download.
