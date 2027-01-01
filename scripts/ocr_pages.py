"""Read the dev sample with OCR, from clean page images and from simulated scans.

RapidOCR is not a dependency of the project. Run it apart (no model provider, no cost):

    uv run --with rapidocr==3.10.1 --with onnxruntime==1.32.0 python scripts/ocr_pages.py

The text goes to `cache/ocr/`, where the routes `ocr` and `scan_ocr` read it. Finished contracts
are skipped. `results/ocr_quality.json` says how many labelled passages survive.
"""

import json
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import numpy as np
from rapidocr import RapidOCR

from contract_extraction_eval.config import load_settings
from contract_extraction_eval.data import download_pdfs, load_contracts, ocr_path, pdf_path
from contract_extraction_eval.extract import SCAN_DPI, SCAN_SETTINGS, pdf_pages, render, scan
from contract_extraction_eval.scoring import quote_in_text
from contract_extraction_eval.split import Split

WORKERS = 4
THREADS = 2  # per worker, to leave the computer usable


def read(job: tuple[str, str, Path, Path]) -> None:
    kind, contract_id, pdf, out = job
    engine = RapidOCR(
        params={
            "Global.log_level": "error",
            "Global.max_side_len": 4000,  # the default of 2,000 would shrink the pages
            "EngineConfig.onnxruntime.intra_op_num_threads": THREADS,
        }
    )
    start = time.perf_counter()
    images = render(pdf, SCAN_DPI) if kind == "ocr" else scan(pdf)
    pages = ["\n".join(engine(np.asarray(image.convert("RGB"))).txts or ()) for image in images]
    seconds = round(time.perf_counter() - start, 1)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"pages": pages, "seconds": seconds}), encoding="utf-8")
    print(f"{kind} {contract_id[:50]}: {len(pages)} pages, {seconds} s", flush=True)


def main() -> None:
    settings = load_settings()
    split = Split.model_validate_json(settings.split.path.read_text(encoding="utf-8"))
    contracts = [
        c for c in load_contracts(settings.dataset.raw_dir) if c.id in set(split.dev_sample)
    ]
    download_pdfs(settings.dataset, [c.id for c in contracts])
    raw, cache = settings.dataset.raw_dir, settings.extraction.cache_dir
    jobs = [
        (kind, c.id, pdf_path(raw, c.id), ocr_path(cache, kind, c.id))
        for kind in ("ocr", "scan_ocr")
        for c in contracts
    ]
    with ProcessPoolExecutor(WORKERS) as pool:
        list(pool.map(read, [job for job in jobs if not job[3].exists()]))

    texts = {"pypdf": {c.id: "\n".join(pdf_pages(pdf_path(raw, c.id))) for c in contracts}}
    seconds = {}
    pages = 0
    for kind in ("ocr", "scan_ocr"):
        saved = {
            c.id: json.loads(ocr_path(cache, kind, c.id).read_text(encoding="utf-8"))
            for c in contracts
        }
        texts[kind] = {i: "\n".join(x["pages"]) for i, x in saved.items()}
        seconds[kind] = round(sum(x["seconds"] for x in saved.values()), 1)
        pages = sum(len(x["pages"]) for x in saved.values())
    spans = [(c.id, s) for c in contracts for label in c.labels.values() for s in label.spans]
    report = {
        "dataset": settings.dataset.name,
        "dataset_revision": settings.dataset.revision,
        "date": datetime.now(UTC).date().isoformat(),
        "model": None,
        "ocr": f"rapidocr {version('rapidocr')}, default PP-OCRv6 models, {SCAN_DPI} dpi",
        "scan": SCAN_SETTINGS,
        "set": "dev_sample",
        "contracts": len(contracts),
        "pages": pages,
        "labelled_spans": len(spans),
        "labelled_spans_found": {
            kind: sum(quote_in_text(s, text[i]) for i, s in spans) for kind, text in texts.items()
        },
        "processor_seconds": seconds,
    }
    Path("results/ocr_quality.json").write_text(
        json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
