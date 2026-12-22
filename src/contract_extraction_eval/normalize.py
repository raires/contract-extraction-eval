"""Canonical form of each field, applied the same way to labels and to model answers.

Every value becomes a set of strings, so that one comparison serves all fields.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Literal, get_args

FieldName = Literal[
    "governing_law",
    "agreement_date",
    "expiration_date",
    "parties",
    "cap_on_liability",
    "termination_for_convenience",
    "most_favored_nation",
]
FIELDS: tuple[FieldName, ...] = get_args(FieldName)
DATE_FIELDS: frozenset[FieldName] = frozenset({"agreement_date", "expiration_date"})
YES_NO_FIELDS: frozenset[FieldName] = frozenset(
    {"cap_on_liability", "termination_for_convenience", "most_favored_nation"}
)

PERPETUAL = "perpetual"
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")

_COUNTRY_SUFFIX = re.compile(
    r",\s*(canada|australia|united kingdom|uk|united states|united states of america|usa)$"
)
_PLACE_PREFIX = re.compile(
    r"^(the )?((state|commonwealth|province|federal republic|people's republic|republic) of )?"
)
_PLACE_ALIASES = {"massachussets": "massachusetts", "prc": "china"}

_ALSO_KNOWN = re.compile(
    r"[\s,]+(d/b/a|dba|f/k/a|fka|a/k/a|aka|formerly known as|a division of|doing business as)\s.*$",
    re.IGNORECASE,
)
_TAIL = re.compile(
    r"[\s,]+(and|or|together with|including|on behalf of) (all of )?(its|his|her|itself)\b.*$",
    re.IGNORECASE,
)
_QUOTED = re.compile(r"[\"“”]([^\"“”]+)[\"“”]")
_BARE_ALIAS = re.compile(r"(?<=\S)\s*[\"“][^\"“”]*[\"”]\s*$")
_ABOUT_PARTIES = re.compile(
    r"\b(party|parties|collectively|individually|together with|referred to)\b", re.IGNORECASE
)
# "and" is what is left of "& Co."
_SUFFIXES = frozenset(
    {"inc", "incorporated", "corp", "corporation", "co", "company", "llc", "ltd", "limited", "lp"}
    | {"llp", "plc", "gmbh", "ag", "nv", "bv", "sa", "srl", "spa", "pte", "gie", "and"}
)
# Blank templates name a party by its role only.
_NOT_A_NAME = frozenset(
    {"", "an individual", "customer", "distributor", "franchisee", "supplier", "you"}
)


def clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("‘", "'")
    return " ".join(text.split()).casefold()


def parse_date(text: str) -> date | None:
    """ISO or month/day/year. Two-digit years: 00-49 are 20xx, 50-99 are 19xx."""
    text = text.strip()
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text):
        year, month, day = (int(g) for g in m.groups())
    elif m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})", text):
        month, day, year = (int(g) for g in m.groups())
        if len(m[3]) == 2:
            year += 2000 if year < 50 else 1900
        if month > 12:  # one label is day first, 31/01/2025: no other reading is possible
            month, day = day, month
    else:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def date_is_written(day: date, text: str) -> bool:
    """Whether the text spells this date out, as opposed to it having to be computed."""
    month = _MONTHS[day.month - 1] + r"[a-z]*\.?"
    d, y = rf"0?{day.day}(?:st|nd|rd|th)?", rf"{day.year}"
    numeric = rf"0?{day.month}[/.-]0?{day.day}[/.-](?:{y}|{y[2:]})"
    patterns = (
        rf"\b{month}\s*{d}\s*,?\s*{y}\b",
        rf"\b{d}\s*(?:day\s+of\s+)?{month}\s*,?\s*{y}\b",
        rf"\b{numeric}\b",
        rf"\b{day.isoformat()}\b",
    )
    return any(re.search(p, clean(text)) for p in patterns)


def _dates(text: str) -> frozenset[str]:
    if clean(text) == PERPETUAL:
        return frozenset({PERPETUAL})
    day = parse_date(text)
    # An unreadable date stays as text: it is a wrong answer, not a missing one.
    return frozenset({day.isoformat() if day else clean(text)})


def _places(text: str) -> frozenset[str]:
    places: set[str] = set()
    for part in clean(text).split(";"):
        for piece in re.split(r",| and ", _COUNTRY_SUFFIX.sub("", part.strip())):
            name = _PLACE_PREFIX.sub("", piece.strip(" ."))
            places.add(_PLACE_ALIASES.get(name, name))
    if "england" in places:  # one jurisdiction, labelled three ways
        places.discard("wales")
    if len(places) > 1:  # "the laws of California and the United States" means California
        places.discard("united states")
    return frozenset(places - {""})


def _company(name: str) -> str:
    name = re.sub(r"[.']", "", clean(_ALSO_KNOWN.sub("", name)))
    words = re.sub(r"[^\w]+", " ", name.replace("&", " and ")).split()
    if words[-3:] == ["sp", "z", "oo"]:  # Polish limited company
        del words[-3:]
    if len(words) > 1 and words[0] == "the":
        words.pop(0)
    while len(words) > 1 and words[-1] in _SUFFIXES:
        words.pop()
    return " ".join(words)


def _drop_parentheses(text: str) -> str:
    """Remove aliases. A list that is wrapped in parentheses as a whole keeps its content."""
    text = text.strip()
    if text.startswith("(") and text.endswith(")"):
        depth = 0
        for i, char in enumerate(text):
            depth += (char == "(") - (char == ")")
            if depth == 0:
                if i == len(text) - 1:
                    text = text[1:-1]
                break
    while (shorter := re.sub(r"\([^()]*\)", " ", text)) != text:
        text = shorter
    return text.replace("(", " ").replace(")", " ")


def _companies(text: str) -> frozenset[str]:
    aliases = {_company(a) for a in _QUOTED.findall(text)}
    parts = [
        _TAIL.sub("", _BARE_ALIAS.sub("", part.strip()))
        for part in _drop_parentheses(text).split(";")
    ]
    parts = [part for part in parts if not _ABOUT_PARTIES.search(part)]
    names = {_company(part) for part in parts}

    def repeats_others(part: str) -> bool:
        # Labels end with segments like `NVOS and HGF (the "Parties")`.
        pieces = [_company(p) for p in re.split(r",| and ", part) if p.strip()]
        known = (aliases | names) - {_company(part), ""}
        pieces = [p for p in pieces if p not in _SUFFIXES]
        return len(pieces) > 1 and all(any(k.startswith(p) for k in known) for p in pieces if p)

    return frozenset({_company(p) for p in parts if not repeats_others(p)} - _NOT_A_NAME)


def normalize(field: FieldName, text: str | None) -> frozenset[str]:
    """The canonical value; an empty set means the contract does not have the field."""
    if text is None or not text.strip():
        return frozenset()
    if field in YES_NO_FIELDS:
        return frozenset() if clean(text) == "no" else frozenset({clean(text)})
    if field in DATE_FIELDS:
        return _dates(text)
    return _places(text) if field == "governing_law" else _companies(text)
