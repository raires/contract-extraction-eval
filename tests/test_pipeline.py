"""Both routes with a fake model: no test here calls OpenAI."""

import base64
import io
import json

import httpx2 as httpx
import openai
import pytest
from PIL import Image
from pypdf import PdfWriter
from typer.testing import CliRunner

from contract_extraction_eval import cli
from contract_extraction_eval.config import load_settings
from contract_extraction_eval.data import Contract, make_label
from contract_extraction_eval.evaluate import error_list, make_report, percentile, run_all
from contract_extraction_eval.extract import (
    IMAGE_SYSTEM,
    SCHEMA,
    SYSTEM,
    extract,
    pdf_images,
    scan_images,
)
from contract_extraction_eval.llm import (
    BudgetExceededError,
    CachedModel,
    Completion,
    LLMError,
    RetryableError,
    openai_call,
)
from contract_extraction_eval.normalize import FIELDS

SETTINGS = load_settings()
DEV = json.loads(SETTINGS.split.path.read_text(encoding="utf-8"))["dev_sample"]
PAGES = ["Agreement of A Inc. and B Ltd.", "Governed by the laws of\nTexas."]
LAW = {"value": "Texas", "quote": "Governed by the laws of Texas."}


def answer(**values):
    empty = {"value": None, "quote": None}
    return json.dumps({f: values.get(f, empty) for f in FIELDS})


class FakeCall:
    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.calls = 0

    def __call__(self, system, user, schema):
        self.calls += 1
        self.last = (system, user)
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return Completion(text=out, tokens_in=200_000, tokens_out=0, latency_s=2)


@pytest.fixture
def config(tmp_path):
    return SETTINGS.extraction.model_copy(
        update={
            "cache_dir": tmp_path / "llm",
            "ledger_path": tmp_path / "spend.json",
            "spend_cap_usd": 100.0,
        }
    )


def client(call, config):
    return CachedModel(call, config, SETTINGS.models["sol"])


def test_extract_finds_the_page_and_adds_cost(config):
    result = extract(PAGES, client(FakeCall(answer(governing_law=LAW)), config), 3)
    assert result.fields["governing_law"].page == 2
    assert result.fields["parties"].value is None
    assert (result.attempts, result.usd, result.latency_s) == (1, 0.4, 2)


def test_image_route_sends_images_and_checks_quotes_in_the_text(config):
    call = FakeCall(answer(governing_law=LAW))
    result = extract(PAGES, client(call, config), 3, ["data:1", "data:2"])
    assert call.last == (IMAGE_SYSTEM, ["data:1", "data:2"])
    assert result.fields["governing_law"].page == 2
    assert IMAGE_SYSTEM != SYSTEM and "one image per page" in IMAGE_SYSTEM


def test_image_cost_is_reserved_by_page(config):
    model = client(FakeCall(answer()), config.model_copy(update={"spend_cap_usd": 0.5}))
    with pytest.raises(BudgetExceededError):  # 40 pages x 5,000 tokens x $2 per million = $0.40
        extract(PAGES, model, 3, ["data:x"] * 40)


def test_pages_become_png_images(tmp_path):
    path = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(595, 842)
    writer.add_blank_page(595, 842)
    writer.write(path)
    images = pdf_images(path)
    assert len(images) == 2
    png = base64.b64decode(images[0].removeprefix("data:image/png;base64,"))
    assert Image.open(io.BytesIO(png)).size == (1240, 1755)


def test_scan_is_repeatable_and_differs_by_page(tmp_path):
    path = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(595, 842)
    writer.add_blank_page(595, 842)
    writer.write(path)
    first, second = scan_images(path)
    assert [first, second] == scan_images(path) and first != second
    jpeg = base64.b64decode(first.removeprefix("data:image/jpeg;base64,"))
    assert Image.open(io.BytesIO(jpeg)).size == (1240, 1754)


def test_invalid_output_is_retried_then_given_up(config):
    good = extract(PAGES, client(FakeCall("null", answer()), config), 3)
    assert good.attempts == 2 and good.fields
    bad = extract(["other"], client(FakeCall("null", "{}"), config), 2)
    assert bad.attempts == 2 and bad.fields is None


def test_cached_call_is_not_repeated(config):
    call = FakeCall(answer())
    first = extract(PAGES, client(call, config), 3)
    assert extract(PAGES, client(call, config), 3) == first
    assert call.calls == 1


def test_spend_cap_counts_the_worst_case_of_the_next_call(config):
    call = FakeCall(answer(), answer())
    model = client(call, config.model_copy(update={"spend_cap_usd": 0.5}))
    extract(PAGES, model, 3)  # reserves about $0.16, costs $0.40
    assert model.spent() == 0.4
    with pytest.raises(BudgetExceededError):
        extract(["another contract"], model, 3)
    assert call.calls == 1


def test_rate_limit_is_retried(config, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _: None)
    call = FakeCall(RetryableError("429"), answer())
    assert extract(PAGES, client(call, config), 3).attempts == 1
    assert call.calls == 2


def api_answering(status_code, body, sent):
    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(status_code, json=body)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    api = openai.OpenAI(api_key="fake", http_client=http, max_retries=0)
    return openai_call("gpt-x", SETTINGS.extraction, api)


def response_body(status="completed"):
    text = {"type": "output_text", "text": "{}", "annotations": []}
    message = {"type": "message", "id": "m", "role": "assistant", "status": status}
    return {
        "id": "r", "object": "response", "created_at": 0, "model": "gpt-x", "status": status,
        "output": [message | {"content": [text]}],
        "usage": {"input_tokens": 7, "output_tokens": 3, "total_tokens": 10},
    }  # fmt: skip


def test_request_is_not_stored_and_uses_the_strict_schema():
    sent = []
    got = api_answering(200, response_body(), sent)("sys", "contract", SCHEMA)
    assert (got.text, got.tokens_in, got.tokens_out) == ("{}", 7, 3)
    assert sent[0]["store"] is False
    assert sent[0]["text"]["format"]["strict"] is True
    assert sent[0]["reasoning"] == {"effort": "medium"}


def test_images_go_in_page_order_and_are_not_stored():
    sent = []
    api_answering(200, response_body(), sent)("sys", ["data:1", "data:2"], SCHEMA)
    content = sent[0]["input"][0]["content"]
    assert [(x["type"], x["image_url"], x["detail"]) for x in content] == [
        ("input_image", "data:1", "high"),
        ("input_image", "data:2", "high"),
    ]
    assert sent[0]["store"] is False


def test_cut_answer_is_invalid_output():
    assert api_answering(200, response_body("incomplete"), [])("s", "u", SCHEMA).text == ""


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (429, "rate_limit_exceeded", True),
        (500, None, True),
        (429, "insufficient_quota", False),
        (400, None, False),
    ],
)
def test_api_errors(status, code, retryable):
    with pytest.raises(LLMError) as caught:
        api_answering(status, {"error": {"message": "x", "code": code}}, [])("s", "u", SCHEMA)
    assert isinstance(caught.value, RetryableError) is retryable


def test_schema_meets_the_strict_rules():
    objects = [SCHEMA, *SCHEMA["$defs"].values()]
    assert all(o["additionalProperties"] is False for o in objects)
    assert all(set(o["required"]) == set(o["properties"]) for o in objects)


def test_long_prompts_cost_more():
    luna = SETTINGS.models["luna"]
    assert luna.cost(272_000, 0) == pytest.approx(0.0272)
    assert luna.cost(300_000, 1000) == pytest.approx(0.06075)


def test_test_sets_are_refused_before_any_work(monkeypatch):
    def fail(*args):
        raise AssertionError("must not be reached")

    monkeypatch.setattr(cli, "load_settings", fail)
    result = CliRunner().invoke(cli.app, ["run", "luna", "--set", "test_sample", "--pay"])
    assert result.exit_code == 2


@pytest.mark.parametrize("args", [["foo"], ["luna", "--set", "foo"], ["luna", "--set", "seed"]])
def test_unknown_names_are_refused(args):
    result = CliRunner().invoke(cli.app, ["run", *args])
    assert result.exit_code == 2 and "is not one of" in result.output


def test_ocr_route_needs_the_ocr_text_first(monkeypatch, tmp_path):
    extraction = SETTINGS.extraction.model_copy(update={"cache_dir": tmp_path / "llm"})
    settings = SETTINGS.model_copy(update={"extraction": extraction})
    monkeypatch.setattr(cli, "load_settings", lambda _: settings)
    monkeypatch.setattr(cli, "load_contracts", lambda _: [Contract(i, "", {}) for i in DEV])
    monkeypatch.setattr(cli, "download_pdfs", lambda *_: None)
    args = ["run", "luna", "--route", "scan_ocr", "--pay"]
    result = CliRunner().invoke(cli.app, args)
    assert result.exit_code == 2 and "ocr_pages.py" in result.output


def test_percentile():
    assert percentile([float(n) for n in range(1, 101)], 0.95) == 95
    assert percentile([3.0], 0.5) == 3


def test_report_and_error_list(config):
    labels = {f: make_label(f, "", ()) for f in FIELDS}
    labels["governing_law"] = make_label("governing_law", "Ohio", ("laws of Ohio",))
    contract = Contract("c", "text", labels)
    model = client(FakeCall(answer(governing_law=LAW)), config)
    results = run_all([contract], lambda _: extract(PAGES, model, 3), 1)
    texts = {"c": "\n".join(PAGES)}
    report = make_report([contract], results, texts, SETTINGS, "sol", "dev_sample")
    law = report["fields"]["governing_law"]
    assert (law["fp"], law["fn"], law["recall_95"]) == (1, 1, (0.0, 0.0))
    assert json.loads(json.dumps(report))["usd_per_contract"] == 0.4
    errors = error_list([contract], results, texts)
    assert errors.count("**wrong** c") == 1 and "label: ohio" in errors
    assert errors.count("No errors in this field.") == len(FIELDS) - 1
    assert "labelled text: “laws of Ohio”" in errors
