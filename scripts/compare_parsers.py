"""How many labelled passages survive in the text of pypdf and of Docling, on the dev contracts.

Docling is not a dependency of the project. Run it apart (some minutes, no model provider):

    uv run --with docling==2.159.1 python scripts/compare_parsers.py results/parser_comparison.json
"""

import html
import json
import sys
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from contract_extraction_eval.config import load_settings
from contract_extraction_eval.data import download_pdfs, load_contracts, pdf_path
from contract_extraction_eval.extract import pdf_pages
from contract_extraction_eval.scoring import quote_in_text
from contract_extraction_eval.split import Split

settings = load_settings()
split = Split.model_validate_json(settings.split.path.read_text(encoding="utf-8"))
ids = {*split.dev_sample, *split.dev_rare}
contracts = [c for c in load_contracts(settings.dataset.raw_dir) if c.id in ids]
download_pdfs(settings.dataset, [c.id for c in contracts])

options = PdfPipelineOptions()
options.do_ocr = False
options.do_table_structure = True
converter = DocumentConverter(
    format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
)


def docling_text(path: Path) -> str:
    markdown = converter.convert(path).document.export_to_markdown()
    return html.unescape(markdown.replace("\\_", "_"))


pages = 0


def pypdf_text(path: Path) -> str:
    global pages  # noqa: PLW0603
    found = pdf_pages(path)
    pages += len(found)
    return "\n".join(found)


parsers = {}
for name, read in (("pypdf", pypdf_text), ("docling", docling_text)):
    spans = exact = letters = 0
    seconds = 0.0
    for contract in contracts:
        start = time.perf_counter()
        text = read(pdf_path(settings.dataset.raw_dir, contract.id))
        seconds += time.perf_counter() - start
        words = " ".join(text.split())
        for span in (s for label in contract.labels.values() for s in label.spans):
            spans += 1
            exact += " ".join(span.split()) in words
            letters += quote_in_text(span, text)
    parsers[name] = {
        "version": version(name),
        "labelled_spans": spans,
        "found_exact": exact,
        "found_letters_and_digits": letters,
        "seconds": round(seconds, 1),
    }
    print(name, parsers[name], flush=True)

report = {
    "dataset": settings.dataset.name,
    "dataset_revision": settings.dataset.revision,
    "date": datetime.now(UTC).date().isoformat(),
    "model": None,
    "set": "dev_sample + dev_rare",
    "contracts": len(contracts),
    "pages": pages,
    "settings": "Docling without OCR, with table structure, Markdown export with HTML entities "
    "decoded. Made with scripts/compare_parsers.py; Docling is not a dependency.",
    "parsers": parsers,
}
Path(sys.argv[1]).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
