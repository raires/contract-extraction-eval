"""Typed configuration loaded from `config.toml`."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from contract_extraction_eval.normalize import FieldName

DEFAULT_CONFIG = Path("config.toml")


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DatasetConfig(_Frozen):
    name: str
    revision: str
    raw_dir: Path
    files: dict[str, str]  # file name -> SHA-256


class SplitConfig(_Frozen):
    path: Path
    seed: int
    dev_share: float
    dev_sample: int
    test_sample: int
    test_fresh_sample: int
    rare_field: FieldName


class ExtractionConfig(_Frozen):
    effort: Literal["low", "medium", "high"]
    max_output_tokens: int
    max_attempts: int
    workers: int
    timeout_s: float
    cache_dir: Path
    ledger_path: Path
    spend_cap_usd: float


class ModelConfig(_Frozen):
    model: str
    usd_in: float
    usd_out: float
    long_prompt_tokens: int
    long_usd_in: float
    long_usd_out: float

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        """List price in USD, with no cache or batch discount."""
        long = tokens_in > self.long_prompt_tokens
        usd_in, usd_out = (
            (self.long_usd_in, self.long_usd_out) if long else (self.usd_in, self.usd_out)
        )
        return (tokens_in * usd_in + tokens_out * usd_out) / 1_000_000


class Settings(_Frozen):
    dataset: DatasetConfig
    split: SplitConfig
    extraction: ExtractionConfig
    models: dict[str, ModelConfig]


def load_settings(path: Path = DEFAULT_CONFIG) -> Settings:
    return Settings.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
