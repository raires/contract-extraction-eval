"""Score extracted fields against the labels, one field at a time."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from functools import lru_cache

from pydantic import BaseModel, ConfigDict

from contract_extraction_eval.data import Label
from contract_extraction_eval.normalize import YES_NO_FIELDS, FieldName, clean, normalize, stated_in


class Extraction(BaseModel):
    """What a pipeline returns for one field. Parties are separated by semicolons."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: str | None
    quote: str | None
    page: int | None = None


class FieldScore(BaseModel):
    """Counts for one field. For parties, tp/fp/fn count names; the rest count contracts."""

    contracts: int = 0  # scored; doubtful labels are not
    present: int = 0  # contracts that have the field
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0
    invented: int = 0  # contracts without the value where the model gave one
    redacted: int = 0
    redacted_filled: int = 0  # part of `invented`
    doubtful: int = 0
    quote_rejected: int = 0  # over all contracts, doubtful ones included
    not_in_quote: int = 0  # accepted values that a valid quote does not state; still scored
    computed: int = 0  # expiration dates the contract does not spell out
    computed_right: int = 0  # part of `tp`
    quote_overlap: int = 0  # yes/no only: right answers whose quote matches a labelled span

    def __add__(self, other: FieldScore) -> FieldScore:
        return FieldScore(**{k: v + getattr(other, k) for k, v in self})

    @property
    def precision(self) -> float | None:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> float | None:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None


MIN_QUOTE = 4  # letters and digits; a shorter quote is found in almost any contract


def quote_in_text(quote: str | None, text: str) -> bool:
    """The same letters and digits in the same order. Case, spaces and punctuation are ignored,
    except the point of a decimal number: "1.5" is not "15"."""
    letters = _letters_and_digits(quote or "")
    return len(letters) >= MIN_QUOTE and letters in _letters_and_digits(text)


@lru_cache(maxsize=4096)  # each contract is searched once per field, and once per page
def _letters_and_digits(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"(?!(?<=\d)\.(?=\d))[\W_]", "", text)


def spans_overlap(quote: str, spans: tuple[str, ...]) -> bool:
    """Word-level Jaccard of at least 0.5 with one labelled span."""
    words = set(re.findall(r"\w+", clean(quote)))
    for span in spans:
        other = set(re.findall(r"\w+", clean(span)))
        if words | other and len(words & other) / len(words | other) >= 0.5:
            return True
    return False


def score_field(
    field: FieldName,
    labels: Mapping[str, Label],
    extractions: Mapping[str, Extraction],
    texts: Mapping[str, str],
) -> FieldScore:
    """All mappings are keyed by contract id. `texts` is the text the quotes are checked in."""
    if labels.keys() != extractions.keys():
        raise ValueError(f"{field}: labels and extractions cover different contracts")
    s = FieldScore()
    for contract_id, label in labels.items():
        extraction = extractions[contract_id]
        got = normalize(field, extraction.value)
        if got and not quote_in_text(extraction.quote, texts[contract_id]):
            s.quote_rejected += 1
            got = frozenset()
        elif got and stated_in(field, got, extraction.quote or "") is False:
            s.not_in_quote += 1
        if label.status == "doubtful":
            s.doubtful += 1
            continue
        s.contracts += 1
        s.redacted += label.status == "redacted"
        if label.status != "present":
            s.tn += not got
            s.fp += len(got) if field == "parties" else bool(got)
            s.invented += bool(got)
            s.redacted_filled += bool(got) and label.status == "redacted"
            continue
        s.present += 1
        s.computed += label.computed
        if field == "parties":
            s.tp += len(got & label.value)
            s.fp += len(got - label.value)
            s.fn += len(label.value - got)
            continue
        right = got == label.value
        s.tp += right
        s.fp += bool(got) and not right
        s.fn += not right
        s.computed_right += right and label.computed
        if right and field in YES_NO_FIELDS:
            s.quote_overlap += spans_overlap(extraction.quote or "", label.spans)
    return s
