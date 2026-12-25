from contract_extraction_eval.compare import compare_models, paired_change, text_coverage
from contract_extraction_eval.data import Contract, make_label
from contract_extraction_eval.normalize import FIELDS
from contract_extraction_eval.scoring import FieldScore

RIGHT, MISSED = FieldScore(contracts=1, present=1, tp=1), FieldScore(contracts=1, present=1, fn=1)


def recall(score):
    return score.recall


def test_paired_change_has_the_sign_of_after_minus_before():
    assert paired_change([MISSED] * 5, [RIGHT] * 5, recall) == (1.0, 1.0)
    assert paired_change([RIGHT, MISSED], [RIGHT, MISSED], recall) == (0.0, 0.0)


def test_paired_change_is_none_with_too_few_cases():
    absent = FieldScore(contracts=1, tn=1)
    assert paired_change([RIGHT, absent], [RIGHT, absent], recall) is None


def contract(name, law):
    labels = {f: make_label(f, "", ()) for f in FIELDS}
    labels["governing_law"] = make_label("governing_law", law, (f"laws of {law}",) if law else ())
    return Contract(name, "", labels)


def run_of(*laws):
    empty = {"value": None, "quote": None}
    return {
        "extractions": {
            str(i): {
                "fields": dict.fromkeys(FIELDS, empty)
                | {"governing_law": {"value": law, "quote": law}}
            }
            for i, law in enumerate(laws)
        }
    }


def test_compare_models_and_text_coverage():
    contracts = [contract("0", "Ohio"), contract("1", "Texas"), contract("2", "")]
    pages = {"0": ["laws of Ohio", " "], "1": ["Texas"], "2": ["Ohio"]}
    texts = {i: "\n".join(p) for i, p in pages.items()}
    runs = {"luna": run_of("Ohio", "Texas", "Ohio"), "sol": run_of("Ohio", None, None)}
    law = compare_models(contracts, texts, runs)["governing_law"]
    assert (law["scored"], law["without_the_field"]) == (3, 1)
    assert law["fully_right"] == {"luna": 2, "sol": 2}
    assert text_coverage(contracts, pages) == {
        "pages": 4,
        "pages_without_text": 1,
        "labelled_spans": 2,
        "labelled_spans_in_text": 1,
    }
