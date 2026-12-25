from pathlib import Path

import pytest

from contract_extraction_eval.config import SplitConfig
from contract_extraction_eval.data import Contract, make_label
from contract_extraction_eval.normalize import FIELDS
from contract_extraction_eval.split import company_groups, filer, make_split

CONFIG = SplitConfig(
    path=Path("unused"),
    seed=1,
    dev_share=0.3333,
    dev_sample=5,
    test_sample=10,
    test_fresh_sample=3,
    rare_field="most_favored_nation",
)


def contract(name, parties, rare="No"):
    labels = {f: make_label(f, "", ()) for f in FIELDS}
    labels["parties"] = make_label("parties", parties, (parties,))
    labels["most_favored_nation"] = make_label("most_favored_nation", rare, ())
    return Contract(name, "text", labels)


def test_filer():
    assert filer("BELLRINGBRANDS,INC_02_07_2020-EX-10.18") == "bellringbrands"
    assert filer("BellringBrandsInc_20190920_S-1_EX-10.12") == "bellringbrands"


def test_groups_join_through_filer_and_party():
    contracts = [
        contract("AcmeInc_20200101_x", "Foo Inc.; Bar LLC"),
        contract("ACME_01_01_2021-y", "Baz"),
        contract("Other_20200101_z", "Bar Ltd."),  # shares Bar with the first
        contract("Alone_20200101_w", "Qux"),
    ]
    assert sorted(len(g) for g in company_groups(contracts)) == [1, 3]


@pytest.fixture
def contracts():
    return [
        contract(f"F{i}x_20200101_{i}", f"Party{i // 2}", "Yes" if i % 5 == 0 else "No")
        for i in range(60)
    ]


def test_split_covers_all_once_and_keeps_companies_together(contracts):
    split = make_split(contracts, CONFIG, "rev")
    assert sorted(split.dev + split.test) == sorted(c.id for c in contracts)
    for group in company_groups(contracts):
        assert len({c.id in split.dev for c in group}) == 1
    assert len(split.dev) == 20


def test_split_does_not_depend_on_input_order(contracts):
    assert make_split(contracts, CONFIG, "r") == make_split(contracts[::-1], CONFIG, "r")


def test_rare_set_is_outside_the_sample(contracts):
    split = make_split(contracts, CONFIG, "rev")
    rare = {c.id for c in contracts if c.labels["most_favored_nation"].status == "present"}
    assert set(split.test_rare) == (rare & set(split.test)) - set(split.test_sample)
    assert set(split.test_sample) <= set(split.test) and len(split.test_sample) == 10
    used = set(split.test_sample) | set(split.test_rare)
    assert set(split.test_fresh) == set(split.test) - used and not rare & set(split.test_fresh)
    assert set(split.test_fresh_sample) <= set(split.test_fresh)
    assert len(split.test_fresh_sample) == 3
