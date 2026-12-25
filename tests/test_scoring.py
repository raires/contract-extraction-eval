import pytest

from contract_extraction_eval.data import make_label
from contract_extraction_eval.scoring import Extraction, FieldScore, quote_in_text, score_field

TEXT = (
    "This Agreement is governed by the laws of  New York.\nDated May 8, 2014 by A Inc. and B Ltd."
)
LAW = "governed by the laws of New York"


def score(field, answer, value, quote=LAW, spans=("some span",)):
    label = make_label(field, answer, spans)
    return score_field(
        field, {"c": label}, {"c": Extraction(value=value, quote=quote)}, {"c": TEXT}
    )


# The five cases of the scoring table in docs/reference.md.
@pytest.mark.parametrize(
    ("answer", "spans", "value", "expected"),
    [
        ("New York", ("x",), "State of New York", {"present": 1, "tp": 1}),
        ("New York", ("x",), "Texas", {"present": 1, "fp": 1, "fn": 1, "not_in_quote": 1}),
        ("New York", ("x",), None, {"present": 1, "fn": 1}),
        ("", (), "Texas", {"fp": 1, "invented": 1, "not_in_quote": 1}),
        ("", (), None, {"tn": 1}),
    ],
)
def test_scoring_table(answer, spans, value, expected):
    assert score("governing_law", answer, value, spans=spans) == FieldScore(contracts=1, **expected)


def test_value_without_a_valid_quote_is_rejected_and_counted():
    for quote in ("governed by the laws of Texas", "", None):
        got = score("governing_law", "New York", "New York", quote)
        assert got == FieldScore(contracts=1, present=1, fn=1, quote_rejected=1)


def test_quote_ignores_case_spaces_and_punctuation():
    assert quote_in_text("New York. Dated", TEXT)
    assert quote_in_text("laws of new york; dated May 8 2014", TEXT)
    assert quote_in_text(
        "acme\u037e zed", "Acme; Zed"
    )  # the Greek question mark looks like a semicolon
    assert not quote_in_text("laws of York", TEXT)  # a skipped word
    assert not quote_in_text("May 9, 2014", TEXT)
    assert not quote_in_text(" ... ", TEXT)


def test_quote_keeps_decimal_points_and_needs_a_minimum_length():
    assert quote_in_text("a fee of 1.5 percent", "a fee of 1.5 percent.")
    assert not quote_in_text("a fee of 1.5 percent", "a fee of 15 percent")
    assert quote_in_text("dated 5.8.2014.", "Dated 5.8.2014")
    assert not quote_in_text("by A", TEXT)


def test_value_that_the_quote_does_not_state_is_counted_but_scored():
    got = score("governing_law", "New York", "New York", "This Agreement is governed by")
    assert (got.tp, got.quote_rejected, got.not_in_quote) == (1, 0, 1)


def test_doubtful_label_is_left_out():
    assert score("governing_law", "", "Texas") == FieldScore(doubtful=1, not_in_quote=1)


def test_redacted_date_expects_null():
    assert score("agreement_date", "[]/[]/2020", None) == FieldScore(contracts=1, tn=1, redacted=1)
    assert score("agreement_date", "[]/[]/2020", "2020-05-08") == FieldScore(
        contracts=1, fp=1, invented=1, redacted=1, redacted_filled=1, not_in_quote=1
    )


def test_computed_expiration_is_counted_apart():
    spans = ("five years after the effective date",)
    got = score("expiration_date", "5/8/19", "2019-05-08", spans=spans)
    assert (got.tp, got.computed, got.computed_right) == (1, 1, 1)
    got = score("expiration_date", "5/8/19", "2019-05-08", spans=("until May 8, 2019",))
    assert (got.tp, got.computed) == (1, 0)


def test_parties_count_names():
    got = score("parties", 'A Inc. ("A"); B Ltd.', "A Incorporated; C LLC")
    assert (got.tp, got.fp, got.fn, got.present) == (1, 1, 1, 1)
    assert got.precision == got.recall == 0.5


def test_yes_no_reports_overlap_with_the_labelled_span():
    assert score("cap_on_liability", "Yes", "Yes", spans=(LAW,)).quote_overlap == 1
    far = score("cap_on_liability", "Yes", "Yes", spans=("liability is capped",))
    assert (far.tp, far.quote_overlap) == (1, 0)
    assert score("cap_on_liability", "No", "No", None, ()) == FieldScore(contracts=1, tn=1)


def test_null_everywhere_has_no_precision_and_zero_recall():
    got = score("cap_on_liability", "Yes", None, None)
    assert got.precision is None and got.recall == 0


def test_missing_contract_is_an_error():
    with pytest.raises(ValueError, match="different contracts"):
        score_field("parties", {"c": make_label("parties", "A", ("A",))}, {}, {"c": TEXT})
