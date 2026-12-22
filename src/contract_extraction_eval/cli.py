"""Command line: download, split, profile."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from contract_extraction_eval.config import DEFAULT_CONFIG, load_settings
from contract_extraction_eval.data import download as run_download
from contract_extraction_eval.data import load_contracts
from contract_extraction_eval.normalize import FIELDS
from contract_extraction_eval.split import Split, company_groups, make_split

app = typer.Typer(no_args_is_help=True, add_completion=False)
ConfigOpt = Annotated[Path, typer.Option("--config", help="Path to config.toml")]


@app.command()
def download(config: ConfigOpt = DEFAULT_CONFIG) -> None:
    """Fetch the CUAD labels and texts at the pinned revision."""
    run_download(load_settings(config).dataset)


@app.command()
def split(config: ConfigOpt = DEFAULT_CONFIG) -> None:
    """Write the dev/test split; the same data and seed always give the same file."""
    s = load_settings(config)
    result = make_split(load_contracts(s.dataset.raw_dir), s.split, s.dataset.revision)
    s.split.path.write_text(result.model_dump_json(indent=1) + "\n", encoding="utf-8")
    typer.echo(f"dev {len(result.dev)}, test {len(result.test)}")


@app.command()
def profile(
    config: ConfigOpt = DEFAULT_CONFIG, out: Path = Path("results/dataset_profile.json")
) -> None:
    """Count label statuses per field in each set. No model is called."""
    s = load_settings(config)
    contracts = load_contracts(s.dataset.raw_dir)
    parts = Split.model_validate_json(s.split.path.read_text(encoding="utf-8"))
    ids = {"all": [c.id for c in contracts]} | parts.model_dump(
        exclude={"dataset_revision", "seed"}
    )
    by_id = {c.id: c for c in contracts}
    groups = Counter(len(g) for g in company_groups(contracts))
    sets = {}
    for name, members in ids.items():
        fields = {}
        for f in FIELDS:
            labels = [by_id[i].labels[f] for i in members]
            counts = Counter[str](label.status for label in labels)
            fields[f] = dict(sorted(counts.items()))
            if f == "expiration_date":
                fields[f]["computed"] = sum(label.computed for label in labels)
        chars = sum(len(by_id[i].text) for i in members)
        sets[name] = {"contracts": len(members), "characters": chars, "fields": fields}
    report = {
        "model": None,
        "dataset": s.dataset.name,
        "dataset_revision": s.dataset.revision,
        "date": datetime.now(UTC).date().isoformat(),
        "seed": s.split.seed,
        "company_groups": {str(size): n for size, n in sorted(groups.items())},
        "sets": sets,
    }
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    typer.echo(f"wrote {out}")
