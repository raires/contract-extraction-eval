"""Download CUAD and read its labels for the chosen fields."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from contract_extraction_eval.config import DatasetConfig
from contract_extraction_eval.normalize import (
    DATE_FIELDS,
    FIELDS,
    PERPETUAL,
    FieldName,
    clean,
    date_is_written,
    normalize,
)

CATEGORY: dict[FieldName, str] = {
    "governing_law": "Governing Law",
    "agreement_date": "Agreement Date",
    "expiration_date": "Expiration Date",
    "parties": "Parties",
    "cap_on_liability": "Cap On Liability",
    "termination_for_convenience": "Termination For Convenience",
    "most_favored_nation": "Most Favored Nation",
}

# present: has a value. absent: null is right. redacted: null is right, the contract hides it.
# doubtful: the label cannot be trusted, so the field is left out of the score.
Status = Literal["present", "absent", "redacted", "doubtful"]


@dataclass(frozen=True)
class Label:
    status: Status
    value: frozenset[str]
    spans: tuple[str, ...]
    computed: bool = False  # expiration date that the labelled text does not spell out


@dataclass(frozen=True)
class Contract:
    id: str  # title in CUAD_v1.json
    text: str
    labels: dict[FieldName, Label]


def download(config: DatasetConfig) -> None:
    config.raw_dir.mkdir(parents=True, exist_ok=True)
    base = f"https://huggingface.co/datasets/{config.name}/resolve/{config.revision}/CUAD_v1"
    for name, sha in config.files.items():
        target = config.raw_dir / name
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == sha:
            continue
        with urllib.request.urlopen(f"{base}/{name}", timeout=120) as response:
            content: bytes = response.read()
        if hashlib.sha256(content).hexdigest() != sha:
            raise ValueError(f"{name}: SHA-256 differs from config.toml")
        target.write_bytes(content)


def pdf_path(raw_dir: Path, contract_id: str) -> Path:
    return raw_dir / "pdf" / f"{contract_id.strip()}.pdf"


def ocr_path(cache_dir: Path, kind: str, contract_id: str) -> Path:
    """Text by page, written by `scripts/ocr_pages.py`."""
    return cache_dir.parent / "ocr" / kind / f"{contract_id.strip()}.json"


def download_pdfs(config: DatasetConfig, contract_ids: list[str]) -> None:
    missing = [i for i in contract_ids if not pdf_path(config.raw_dir, i).exists()]
    if not missing:
        return
    host = "https://huggingface.co"
    listing_url = f"{host}/api/datasets/{config.name}/revision/{config.revision}"
    with urllib.request.urlopen(listing_url, timeout=60) as response:
        names = [s["rfilename"] for s in json.load(response)["siblings"]]
    remote = {_key(n.rsplit("/", 1)[-1]): n for n in names if n.lower().endswith(".pdf")}

    def fetch(contract_id: str) -> None:
        # One file name is longer than its title, so fall back to a unique prefix match.
        key = _key(contract_id)
        found = [key] if key in remote else [k for k in remote if k.startswith(key)]
        if len(found) != 1:
            raise ValueError(f"{contract_id}: {len(found)} PDFs match")
        path = urllib.parse.quote(remote[found[0]])
        url = f"{host}/datasets/{config.name}/resolve/{config.revision}/{path}"
        with urllib.request.urlopen(url, timeout=60) as response:
            content: bytes = response.read()
        pdf_path(config.raw_dir, contract_id).write_bytes(content)

    (config.raw_dir / "pdf").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, missing))


def make_label(field: FieldName, answer: str, spans: tuple[str, ...]) -> Label:
    answer = answer.strip()
    if not answer:
        return Label("doubtful" if spans else "absent", frozenset(), spans)
    if field in DATE_FIELDS and ";" in answer:  # two answers for one date
        return Label("doubtful", frozenset(), spans)
    if field != "parties" and re.search(r"\[[\s*]*\]", answer):
        return Label("redacted", frozenset(), spans)
    value = normalize(field, answer)
    if not value:  # a yes/no field answered "No", or parties with no real name
        return Label("absent" if clean(answer) == "no" else "doubtful", value, spans)
    computed = False
    if field in DATE_FIELDS and value != {PERPETUAL}:
        day = date.fromisoformat(next(iter(value)))  # raises on a label we cannot read
        computed = field == "expiration_date" and not date_is_written(day, " | ".join(spans))
    return Label("present", value, spans, computed)


def _key(name: str) -> str:
    # The CSV has file names (one ends in `.PDF'`); the JSON has titles.
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\.pdf'?$", "", name.strip().lower()))


def load_contracts(raw_dir: Path) -> list[Contract]:
    with (raw_dir / "master_clauses.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = {_key(row["Filename"]): row for row in csv.DictReader(f)}
    documents = json.loads((raw_dir / "CUAD_v1.json").read_text(encoding="utf-8"))["data"]
    if {_key(d["title"]) for d in documents} != rows.keys() or len(documents) != len(rows):
        raise ValueError("master_clauses.csv and CUAD_v1.json do not list the same contracts")
    contracts = []
    for document in documents:
        paragraph = document["paragraphs"][0]
        spans = {
            qa["id"].rsplit("__", 1)[1]: tuple(a["text"] for a in qa["answers"])
            for qa in paragraph["qas"]
        }
        row = rows[_key(document["title"])]
        labels = {
            f: make_label(f, row[f"{CATEGORY[f]}-Answer"], spans[CATEGORY[f]]) for f in FIELDS
        }
        contracts.append(Contract(document["title"], paragraph["context"], labels))
    return contracts
