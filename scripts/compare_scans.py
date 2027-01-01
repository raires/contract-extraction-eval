"""Compare the routes of round 6 on the dev sample. No model is called.

uv run python scripts/compare_scans.py

Needs the OCR text of `scripts/ocr_pages.py`. Writes `results/scan_comparison.json`.
"""

import json
import random
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from contract_extraction_eval.cli import _load
from contract_extraction_eval.config import load_settings
from contract_extraction_eval.data import Contract
from contract_extraction_eval.evaluate import SCORER, total
from contract_extraction_eval.normalize import FIELDS, FieldName
from contract_extraction_eval.scoring import Extraction, FieldScore, score_field

SET = "dev_sample"
RUNS = {  # the image run on clean pages has prompt v2, the others v3
    "text": f"text_v3_luna_{SET}",
    "image": f"image_v2_luna_{SET}",
    "ocr": f"ocr_v3_luna_{SET}",
    "scan_ocr": f"scan_ocr_v3_luna_{SET}",
    "scan_image": f"scan_image_v3_luna_{SET}",
}
PAIRS = [("text", "ocr"), ("text", "scan_ocr"), ("scan_ocr", "scan_image"), ("image", "scan_image")]
METRICS: dict[str, Callable[[FieldScore], float | None]] = {
    "precision": lambda s: s.precision,
    "recall": lambda s: s.recall,
}
DRAWS = 1000


def paired_change(
    before: list[FieldScore], after: list[FieldScore], metric: Callable[[FieldScore], float | None]
) -> tuple[float, float] | None:
    """95% bootstrap interval of after minus before, resampling contracts.

    None when some draw leaves the metric undefined: the cases are too few.
    """
    rng = random.Random(0)
    changes = []
    for _ in range(DRAWS):
        picked = rng.choices(range(len(before)), k=len(before))
        a, b = (metric(total([side[i] for i in picked])) for side in (before, after))
        if a is None or b is None:
            return None
        changes.append(b - a)
    changes.sort()
    return changes[int(0.025 * DRAWS)], changes[int(0.975 * DRAWS) - 1]


def one(field: FieldName, c: Contract, answer: Extraction, text: str, check: bool) -> FieldScore:
    # Without the check, the quote is looked for in itself. It still needs 4 letters or digits.
    where = text if check else (answer.quote or "")
    return score_field(field, {c.id: c.labels[field]}, {c.id: answer}, {c.id: where})


settings = load_settings()
reports = {
    route: json.loads(Path(f"results/{name}.json").read_text(encoding="utf-8"))
    for route, name in RUNS.items()
}
loaded = {route: _load(settings, SET, route) for route in RUNS}
contracts = loaded["text"][0]
comparison: dict[str, object] = {}
for check in (True, False):
    rows = {}
    for field in FIELDS:
        scores = {
            route: [
                one(
                    field,
                    c,
                    Extraction(**reports[route]["extractions"][c.id]["fields"][field]),
                    loaded[route][2][c.id],
                    check,
                )
                for c in contracts
            ]
            for route in RUNS
        }
        rows[field] = {
            route: {name: metric(total(x)) for name, metric in METRICS.items()}
            | {"invented": total(x).invented, "quote_rejected": total(x).quote_rejected}
            for route, x in scores.items()
        } | {
            f"{after}_minus_{before}_95": {
                name: paired_change(scores[before], scores[after], metric)
                for name, metric in METRICS.items()
            }
            for before, after in PAIRS
        }
    comparison["with_quote_check" if check else "without_quote_check"] = rows

keys = (
    *("route", "prompt", "model", "date", "usd_total", "usd_per_contract", "latency_s_p95"),
    *("schema_retries", "contracts_without_valid_output"),
)
report = {
    "set": SET,
    "contracts": len(contracts),
    "dataset": settings.dataset.name,
    "dataset_revision": settings.dataset.revision,
    "date": datetime.now(UTC).date().isoformat(),
    "scorer": SCORER,
    "runs": {r: {"file": RUNS[r]} | {k: x[k] for k in keys} for r, x in reports.items()},
    "fields": comparison,
}
Path("results/scan_comparison.json").write_text(
    json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n"
)
for check, rows in comparison.items():
    print(check)
    for field, row in rows.items():  # type: ignore[attr-defined]
        cells = [
            f"{r}: {row[r]['precision'] or 0:.2f}/{row[r]['recall'] or 0:.2f}"
            f" i{row[r]['invented']} q{row[r]['quote_rejected']}"
            for r in RUNS
        ]
        print(f"  {field:28}", " | ".join(cells))
        for before, after in PAIRS:
            print("     ", after, "-", before, row[f"{after}_minus_{before}_95"])
