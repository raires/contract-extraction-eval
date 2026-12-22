# Experiment log

What was tried, what worked, what did not, and what it cost. Numbers come from `results/`; the
cost of each paid run is in `results/spend_log.jsonl`. All of it is on dev.

## Spend

| Stage | USD |
|---|---:|
| Before the corrections (prompt v1) | 1.37 |
| Scoring v1 again after fixing the scorer | 0.00 |
| After the corrections (prompt v2) | 1.39 |
| **Total** | **2.76** |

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
