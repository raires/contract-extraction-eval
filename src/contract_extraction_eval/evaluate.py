"""Score a route on a set of contracts and list the errors to read."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from contract_extraction_eval.config import Settings
from contract_extraction_eval.data import Contract
from contract_extraction_eval.extract import PROMPT_VERSION, ContractResult
from contract_extraction_eval.normalize import FIELDS, FieldName, normalize
from contract_extraction_eval.scoring import Extraction, FieldScore, quote_in_text, score_field

# Result files without this entry were scored with a check that ignored only white space.
QUOTE_CHECK = "letters, digits and decimal points, in order; at least 4"
# 2 since 2026-12-25: names with parentheses, "party" in a name, blank lines, the quote check above.
# Files without this entry are version 1; the code for it is at commit f925a1e.
SCORER = 2
NOTHING = Extraction(value=None, quote=None)


def total(scores: list[FieldScore]) -> FieldScore:
    return sum(scores, FieldScore())


def interval(
    scores: list[FieldScore], metric: Callable[[FieldScore], float | None], draws: int = 1000
) -> tuple[float, float] | None:
    """95% bootstrap interval, resampling contracts."""
    rng = random.Random(0)
    values = [metric(total(rng.choices(scores, k=len(scores)))) for _ in range(draws)]
    known = sorted(v for v in values if v is not None)
    if not known:
        return None
    return known[int(0.025 * len(known))], known[math.ceil(0.975 * len(known)) - 1]


def percentile(values: list[float], share: float) -> float:
    return sorted(values)[math.ceil(share * len(values)) - 1]


def run_all(
    contracts: list[Contract], extract_one: Callable[[Contract], ContractResult], workers: int
) -> dict[str, ContractResult]:
    with ThreadPoolExecutor(workers) as pool:
        results = pool.map(extract_one, contracts)
        return dict(zip((c.id for c in contracts), results, strict=True))


def _answer(result: ContractResult, field: FieldName) -> Extraction:
    return result.fields[field] if result.fields else NOTHING


def score_all(
    contracts: list[Contract], results: dict[str, ContractResult], texts: dict[str, str]
) -> dict[str, object]:
    fields: dict[str, object] = {}
    for field in FIELDS:
        scores = [
            score_field(
                field, {c.id: c.labels[field]}, {c.id: _answer(results[c.id], field)}, texts
            )
            for c in contracts
        ]
        score = total(scores)
        fields[field] = score.model_dump() | {
            "precision": score.precision,
            "precision_95": interval(scores, lambda s: s.precision),
            "recall": score.recall,
            "recall_95": interval(scores, lambda s: s.recall),
        }
    return fields


def make_report(
    contracts: list[Contract],
    results: dict[str, ContractResult],
    texts: dict[str, str],
    settings: Settings,
    model_name: str,
    set_name: str,
    route: str = "pypdf text",
) -> dict[str, object]:
    done = list(results.values())
    return {
        "route": route,
        "prompt": PROMPT_VERSION,
        "model": settings.models[model_name].model,
        "quote_check": QUOTE_CHECK,
        "scorer": SCORER,
        "provider": "openai responses, store=false",
        "settings": settings.extraction.model_dump(
            mode="json", include={"effort", "max_output_tokens", "max_attempts"}
        ),
        "dataset": settings.dataset.name,
        "dataset_revision": settings.dataset.revision,
        "date": datetime.now(UTC).date().isoformat(),
        "set": set_name,
        "contracts": len(contracts),
        "schema_retries": sum(r.attempts - 1 for r in done),
        "contracts_without_valid_output": sum(r.fields is None for r in done),
        "usd_total": sum(r.usd for r in done),
        "usd_per_contract": sum(r.usd for r in done) / len(done),
        "tokens_in": sum(r.tokens_in for r in done),
        "tokens_out": sum(r.tokens_out for r in done),
        "latency_s_p50": percentile([r.latency_s for r in done], 0.5),
        "latency_s_p95": percentile([r.latency_s for r in done], 0.95),
        "fields": score_all(contracts, results, texts),
        "extractions": saved_answers(results),
    }


def saved_answers(results: dict[str, ContractResult]) -> dict[str, object]:
    return {
        i: r.model_dump(mode="json", include={"fields", "attempts"}) for i, r in results.items()
    }


def error_list(
    contracts: list[Contract], results: dict[str, ContractResult], texts: dict[str, str]
) -> str:
    """Every scored answer that is not fully right, with the evidence from both sides."""
    lines = ["# Errors to read", ""]
    for field in FIELDS:
        lines += ["---", "", f"## {field.replace('_', ' ')}", ""]
        before = len(lines)
        for c in contracts:
            label, answer = c.labels[field], _answer(results[c.id], field)
            got = normalize(field, answer.value)
            rejected = bool(got) and not quote_in_text(answer.quote, texts[c.id])
            if label.status == "doubtful" or (got == label.value and not rejected):
                continue
            if rejected:
                kind = "quote rejected"
            elif not got:
                kind = "missed"
            else:
                kind = "wrong" if label.status == "present" else "invented"
            expected = "; ".join(sorted(label.value)) or f"null ({label.status})"
            computed = ", computed" if label.computed else ""
            lines += [
                f"- **{kind}** {c.id}",
                f"  - label: {expected}{computed}",
                f"  - model: {answer.value}",
                f"  - model quote (page {answer.page}): {_quoted(answer.quote or '')}",
                f"  - labelled text: {_quoted(*label.spans)}",
            ]
        if len(lines) == before:
            lines.append("No errors in this field.")
        lines.append("")
    return "\n".join(lines)


def _quoted(*passages: str, size: int = 400) -> str:
    """Each passage in its own quotes: CUAD passages can stop in the middle of a sentence."""
    texts = [" ".join(p.split()) for p in passages if p.strip()]
    return " | ".join(f"“{t[:size]}{' [...]' if len(t) > size else ''}”" for t in texts) or "(none)"
