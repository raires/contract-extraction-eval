"""Checks on the real CUAD files; skipped when `contracteval download` has not been run."""

import pytest

from contract_extraction_eval.config import load_settings
from contract_extraction_eval.data import load_contracts
from contract_extraction_eval.normalize import FIELDS
from contract_extraction_eval.scoring import Extraction, score_field
from contract_extraction_eval.split import Split, make_split

SETTINGS = load_settings()
pytestmark = pytest.mark.skipif(
    not all((SETTINGS.dataset.raw_dir / f).exists() for f in SETTINGS.dataset.files),
    reason="CUAD not downloaded",
)


@pytest.fixture(scope="module")
def contracts():
    return load_contracts(SETTINGS.dataset.raw_dir)


def test_committed_split_is_what_the_code_makes(contracts):
    saved = Split.model_validate_json(SETTINGS.split.path.read_text(encoding="utf-8"))
    assert make_split(contracts, SETTINGS.split, SETTINGS.dataset.revision) == saved


def test_right_answers_score_perfectly_and_null_scores_zero_recall(contracts):
    texts = {c.id: "quote" for c in contracts}
    for field in FIELDS:
        labels = {c.id: c.labels[field] for c in contracts}
        right = {
            i: Extraction(value="; ".join(sorted(x.value)) or None, quote="quote")
            for i, x in labels.items()
        }
        score = score_field(field, labels, right, texts)
        assert (score.precision, score.recall) == (1.0, 1.0), field
        assert score.contracts + score.doubtful == 510
        nothing = {i: Extraction(value=None, quote=None) for i in labels}
        assert score_field(field, labels, nothing, texts).recall == 0
