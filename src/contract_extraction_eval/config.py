"""Typed configuration loaded from `config.toml`."""

from __future__ import annotations

import tomllib
from pathlib import Path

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
    rare_field: FieldName


class Settings(_Frozen):
    dataset: DatasetConfig
    split: SplitConfig


def load_settings(path: Path = DEFAULT_CONFIG) -> Settings:
    return Settings.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
