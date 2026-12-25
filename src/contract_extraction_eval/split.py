"""Fixed dev/test split that keeps contracts of the same company on one side."""

from __future__ import annotations

import random
import re
from collections import defaultdict

from pydantic import BaseModel, ConfigDict

from contract_extraction_eval.config import SplitConfig
from contract_extraction_eval.data import Contract


class Split(BaseModel):
    """Contract ids. `*_rare` are outside the samples and are reported as a separate set.
    `test_fresh` is the rest of test, none of it with the rare field."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_revision: str
    seed: int
    dev: list[str]
    test: list[str]
    dev_sample: list[str]
    test_sample: list[str]
    dev_rare: list[str]
    test_rare: list[str]
    test_fresh: list[str]
    test_fresh_sample: list[str]


def filer(contract_id: str) -> str:
    """Company that filed the contract: what comes before the date in the title."""
    name = re.split(r"_\d{2}_\d{2}_\d{4}|_\d{8}", contract_id)[0]
    name = re.sub(r"[^a-z0-9]", "", name.lower())
    return re.sub(r"(inc|corp|corporation|co|company|llc|ltd|limited|lp|plc)$", "", name) or name


def company_groups(contracts: list[Contract]) -> list[list[Contract]]:
    """Connected components of contracts that share a filer or a party."""
    parent = list(range(len(contracts)))

    def root(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    first_seen: dict[str, int] = {}
    for i, contract in enumerate(contracts):
        parties = (p.replace(" ", "") for p in contract.labels["parties"].value)
        for company in (filer(contract.id), *parties):
            parent[root(i)] = root(first_seen.setdefault(company, i))
    groups: defaultdict[int, list[Contract]] = defaultdict(list)
    for i, contract in enumerate(contracts):
        groups[root(i)].append(contract)
    return list(groups.values())


def make_split(contracts: list[Contract], config: SplitConfig, revision: str) -> Split:
    rng = random.Random(config.seed)
    groups = company_groups(sorted(contracts, key=lambda c: c.id))
    rng.shuffle(groups)
    dev: list[Contract] = []
    test: list[Contract] = []
    for group in groups:
        (dev if len(dev) < config.dev_share * len(contracts) else test).extend(group)

    def pick(side: list[Contract], size: int) -> tuple[list[str], list[str]]:
        sample = {c.id for c in rng.sample(side, size)}
        rare = [c.id for c in side if c.labels[config.rare_field].status == "present"]
        return sorted(sample), sorted(set(rare) - sample)

    dev_sample, dev_rare = pick(dev, config.dev_sample)
    test_sample, test_rare = pick(test, config.test_sample)
    test_fresh = sorted({c.id for c in test} - {*test_sample, *test_rare})
    return Split(
        dataset_revision=revision,
        seed=config.seed,
        dev=sorted(c.id for c in dev),
        test=sorted(c.id for c in test),
        dev_sample=dev_sample,
        test_sample=test_sample,
        dev_rare=dev_rare,
        test_rare=test_rare,
        test_fresh=test_fresh,
        test_fresh_sample=sorted(rng.sample(test_fresh, config.test_fresh_sample)),
    )
