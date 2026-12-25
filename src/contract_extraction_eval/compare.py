"""Compare finished runs: text with images on dev, and Luna with Sol on test. No model is called."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

from contract_extraction_eval.data import Contract
from contract_extraction_eval.evaluate import total
from contract_extraction_eval.normalize import FIELDS, FieldName
from contract_extraction_eval.scoring import Extraction, FieldScore, quote_in_text, score_field

Report = dict[str, Any]  # a file written by `run` or `rescore`
Metric = Callable[[FieldScore], float | None]

# Left out of one extra parties score, chosen after seeing the test results.
OUTLIER = "GWG HOLDINGS"


def paired_change(
    before: list[FieldScore], after: list[FieldScore], metric: Metric, draws: int = 1000
) -> tuple[float, float] | None:
    """95% bootstrap interval of after minus before, resampling contracts.

    None when some draw leaves the metric undefined: the cases are too few.
    """
    rng = random.Random(0)
    changes = []
    for _ in range(draws):
        picked = rng.choices(range(len(before)), k=len(before))
        a, b = (metric(total([side[i] for i in picked])) for side in (before, after))
        if a is None or b is None:
            return None
        changes.append(b - a)
    changes.sort()
    return changes[int(0.025 * draws)], changes[int(0.975 * draws) - 1]


def contract_scores(
    contracts: list[Contract], texts: dict[str, str], report: Report, field: FieldName
) -> list[FieldScore]:
    answers = report["extractions"]
    return [
        score_field(
            field,
            {c.id: c.labels[field]},
            {c.id: Extraction(**answers[c.id]["fields"][field])},
            texts,
        )
        for c in contracts
    ]


def compare_routes(
    contracts: list[Contract], texts: dict[str, str], runs: dict[str, Report]
) -> dict[str, object]:
    """`runs` has text_strict, text_loose, image_strict and image_loose, of one model."""
    counts = ("precision", "recall", "invented", "quote_rejected")
    fields: dict[str, object] = {}
    for field in FIELDS:
        text, image = (
            contract_scores(contracts, texts, runs[f"{route}_loose"], field)
            for route in ("text", "image")
        )
        fields[field] = {
            name: {k: run["fields"][field][k] for k in counts} for name, run in runs.items()
        } | {"recall_change_95": paired_change(text, image, lambda s: s.recall)}
    return fields


def compare_models(
    contracts: list[Contract], texts: dict[str, str], runs: dict[str, Report]
) -> dict[str, object]:
    """`runs` has luna and sol."""
    fields: dict[str, object] = {}
    for field in FIELDS:
        scores = {m: contract_scores(contracts, texts, run, field) for m, run in runs.items()}
        luna, sol = scores["luna"], scores["sol"]
        whole = total(luna)
        row: dict[str, object] = {
            "scored": whole.contracts,
            "without_the_field": whole.contracts - whole.present,
            "fully_right": {
                m: sum(bool(s.contracts) and not s.fp and not s.fn for s in x)
                for m, x in scores.items()
            },
            "precision_sol_minus_luna_95": paired_change(luna, sol, lambda s: s.precision),
            "recall_sol_minus_luna_95": paired_change(luna, sol, lambda s: s.recall),
        }
        kept = [i for i, c in enumerate(contracts) if not c.id.startswith(OUTLIER)]
        if field == "parties" and len(kept) < len(contracts):
            rest = {m: total([x[i] for i in kept]) for m, x in scores.items()}
            row["without_gwg"] = {
                m: {"precision": s.precision, "recall": s.recall} for m, s in rest.items()
            }
        fields[field] = row
    return fields


def text_coverage(contracts: list[Contract], pages: dict[str, list[str]]) -> dict[str, int]:
    """How much of a set the PDF text layer holds."""
    texts = {i: "\n".join(p) for i, p in pages.items()}
    spans = [(s, texts[c.id]) for c in contracts for x in c.labels.values() for s in x.spans]
    return {
        "pages": sum(len(p) for p in pages.values()),
        "pages_without_text": sum(not page.strip() for p in pages.values() for page in p),
        "labelled_spans": len(spans),
        "labelled_spans_in_text": sum(quote_in_text(s, text) for s, text in spans),
    }
