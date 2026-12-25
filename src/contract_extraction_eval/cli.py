"""Command line: download, split, profile, run, rescore, compare."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

import typer

from contract_extraction_eval.compare import compare_models, compare_routes, text_coverage
from contract_extraction_eval.config import DEFAULT_CONFIG, Settings, load_settings
from contract_extraction_eval.data import Contract, download_pdfs, load_contracts, pdf_path
from contract_extraction_eval.data import download as run_download
from contract_extraction_eval.evaluate import (
    QUOTE_CHECK,
    error_list,
    make_report,
    run_all,
    saved_answers,
    score_all,
)
from contract_extraction_eval.extract import (
    IMAGE_DPI,
    PROMPT_VERSION,
    SYSTEM,
    ContractResult,
    extract,
    page_of,
    pdf_images,
    pdf_pages,
)
from contract_extraction_eval.llm import IMAGE_DETAIL, CachedModel, openai_call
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


RESULTS = Path("results")


def _load(
    settings: Settings, set_name: str
) -> tuple[list[Contract], dict[str, list[str]], dict[str, str]]:
    """The contracts of a set, with their PDF text by page and joined."""
    raw_dir = settings.dataset.raw_dir
    ids = Split.model_validate_json(settings.split.path.read_text(encoding="utf-8")).model_dump()
    by_id = {c.id: c for c in load_contracts(raw_dir)}
    contracts = [by_id[i] for i in ids[set_name]]
    download_pdfs(settings.dataset, ids[set_name])
    pages = {c.id: pdf_pages(pdf_path(raw_dir, c.id)) for c in contracts}
    return contracts, pages, {i: "\n".join(p) for i, p in pages.items()}


def _write(name: str, report: dict[str, object], errors: str) -> None:
    text = json.dumps(report, indent=1, ensure_ascii=False) + "\n"
    (RESULTS / f"{name}.json").write_text(text, encoding="utf-8")
    (RESULTS / f"{name}_errors.md").write_text(errors, encoding="utf-8")
    typer.echo(f"wrote {RESULTS / name}.json and {name}_errors.md")


@app.command()
def rescore(name: str, config: ConfigOpt = DEFAULT_CONFIG) -> None:
    """Score the saved answers of a run with the current scorer. No model is called."""
    old = _read(name)
    contracts, pages, texts = _load(load_settings(config), old["set"])
    nothing = {"tokens_in": 0, "tokens_out": 0, "usd": 0, "latency_s": 0}
    results = {
        i: ContractResult.model_validate(saved | nothing) for i, saved in old["extractions"].items()
    }
    for i, result in results.items():
        if result.fields:
            result.fields = {
                field: x.model_copy(update={"page": page_of(x.quote, pages[i])})
                for field, x in result.fields.items()
            }
    report = old | {
        "rescored_from": name,
        "quote_check": QUOTE_CHECK,
        "fields": score_all(contracts, results, texts),
        "extractions": saved_answers(results),
    }
    _write(f"{name}_rescored", report, error_list(contracts, results, texts))


def _read(name: str) -> dict[str, Any]:
    report: dict[str, Any] = json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))
    return report


@app.command()
def compare(config: ConfigOpt = DEFAULT_CONFIG) -> None:
    """Write route_comparison.json (dev) and final_comparison.json (test) from the saved runs."""
    s = load_settings(config)
    head = {
        "date": datetime.now(UTC).date().isoformat(),
        "model": [s.models[m].model for m in ("luna", "sol")],
        "dataset": s.dataset.name,
        "dataset_revision": s.dataset.revision,
        "quote_check": QUOTE_CHECK,
    }
    checks = {"strict": "", "loose": "_rescored"}
    routes, final = {}, {}
    for set_name in ("dev_sample", "dev_rare"):
        contracts, _, texts = _load(s, set_name)
        models = {
            m: compare_routes(
                contracts,
                texts,
                {
                    f"{route}_{check}": _read(f"{route}_v2_{m}_{set_name}{suffix}")
                    for route in ("text", "image")
                    for check, suffix in checks.items()
                },
            )
            for m in ("luna", "sol")
        }
        routes[set_name] = {"contracts": len(contracts), "models": models}
    for set_name in ("test_sample", "test_rare"):
        contracts, pages, texts = _load(s, set_name)
        runs = {m: _read(f"text_v2_{m}_{set_name}") for m in ("luna", "sol")}
        final[set_name] = {
            "contracts": len(contracts),
            "pdf_text": text_coverage(contracts, pages),
            "fields": compare_models(contracts, texts, runs),
        }
    route_settings = (
        "Prompt v2. strict: the check that ignored only white space, from the first scoring of "
        "each run. loose: the current check, from the *_rescored files. recall_change_95: image "
        "minus text with the current check, paired bootstrap by contract, 1000 draws."
    )
    final_settings = (
        "Text route, prompt v2. fully_right: scored contracts where the field has no error. "
        "without_the_field: scored contracts where null is right. sol_minus_luna_95: paired "
        "bootstrap by contract, 1000 draws. without_gwg: parties without the GWG Holdings "
        "contract, chosen after seeing the results."
    )
    for name, settings, sets in (
        ("route_comparison", route_settings, routes),
        ("final_comparison", final_settings, final),
    ):
        text = json.dumps(head | {"settings": settings, "sets": sets}, indent=1) + "\n"
        (RESULTS / f"{name}.json").write_text(text, encoding="utf-8")
        typer.echo(f"wrote {RESULTS / name}.json")


@app.command()
def run(
    model: str,
    set_name: Annotated[str, typer.Option("--set", help="A set in data/split.json")] = "dev_sample",
    route: Annotated[Literal["text", "image"], typer.Option(help="What the model sees")] = "text",
    pay: Annotated[bool, typer.Option("--pay", help="Call the model, not only estimate")] = False,
    final: Annotated[bool, typer.Option("--final", help="Allow a test set (last run)")] = False,
    config: ConfigOpt = DEFAULT_CONFIG,
) -> None:
    """Estimate the cost of a route and, with --pay, extract and score."""
    if set_name.startswith("test") and not final:
        raise typer.BadParameter("test sets are for the final comparison; pass --final")
    s = load_settings(config)
    sets = ("dev_sample", "dev_rare", "test_sample", "test_rare")
    for given, known in ((model, s.models), (set_name, sets)):
        if given not in known:
            raise typer.BadParameter(f"{given!r} is not one of: {', '.join(known)}")
    e, chosen = s.extraction, s.models[model]
    contracts, pages, texts = _load(s, set_name)
    images: dict[str, list[str]] = {}
    if route == "image":
        images = {c.id: pdf_images(pdf_path(s.dataset.raw_dir, c.id)) for c in contracts}
    # Pessimistic guess: 3 characters per token, 2,500 patches x 1.2 per page image, 3,000 tokens
    # of output with thinking.
    sizes = [
        len(images[i]) * 3000 if route == "image" else len(text) // 3 for i, text in texts.items()
    ]
    usd = sum(chosen.cost(size + len(SYSTEM) // 3 + 1000, 3000) for size in sizes)
    typer.echo(f"{len(contracts)} contracts, {chosen.model}: about ${usd:.2f}")
    if not pay:
        typer.echo("estimate only; pass --pay to call the model")
        return
    client = CachedModel(openai_call(chosen.model, e), e, chosen)

    def extract_one(contract: Contract) -> ContractResult:
        return extract(pages[contract.id], client, e.max_attempts, images.get(contract.id))

    name = f"{route}_{PROMPT_VERSION}_{model}_{set_name}"
    before = client.spent()
    try:
        results = run_all(contracts, extract_one, e.workers)
    finally:  # a run that fails half way has still cost money
        spent = client.spent()
        entry = {
            "date": datetime.now(UTC).date().isoformat(),
            "run": name,
            "model": chosen.model,
            "contracts": len(contracts),
            "usd": spent - before,
            "usd_total": spent,
        }
        with (RESULTS / "spend_log.jsonl").open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(entry) + "\n")
    seen = (
        f"page images, {IMAGE_DPI} dpi grayscale PNG, detail {IMAGE_DETAIL}"
        if route == "image"
        else "pypdf text"
    )
    report = make_report(contracts, results, texts, s, model, set_name, seen)
    _write(name, report, error_list(contracts, results, texts))
    typer.echo(f"this run ${spent - before:.2f}, all runs ${spent:.2f}")
