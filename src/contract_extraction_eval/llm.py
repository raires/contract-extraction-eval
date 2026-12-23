"""OpenAI Responses API, with a disk cache and a spend cap."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import openai
from openai.types.responses import ResponseInputContentParam, ResponseInputParam
from pydantic import BaseModel

from contract_extraction_eval.config import ExtractionConfig, ModelConfig

# The user prompt: the contract text, or one PNG data URL per page.
Prompt = str | list[str]

IMAGE_DETAIL: Literal["high"] = "high"
# OpenAI documents 2,500 patches of 32 x 32 pixels and a multiplier of 1.2 for the sibling models,
# not for these two, so the reservation assumes far more.
WORST_TOKENS_PER_IMAGE = 5000


class LLMError(RuntimeError):
    """The call failed and a retry will not help."""


class RetryableError(LLMError):
    """Rate limit, server error or timeout."""


class BudgetExceededError(LLMError):
    pass


class Completion(BaseModel):
    text: str  # JSON, or empty when the model refused or ran out of tokens
    tokens_in: int
    tokens_out: int
    latency_s: float


# system prompt, user prompt, JSON schema -> completion
Call = Callable[[str, Prompt, dict[str, object]], Completion]


def _openai_input(user: Prompt) -> str | ResponseInputParam:
    if isinstance(user, str):
        return user
    images: list[ResponseInputContentParam] = [
        {"type": "input_image", "image_url": url, "detail": IMAGE_DETAIL} for url in user
    ]
    return [{"role": "user", "content": images}]


def openai_call(model: str, config: ExtractionConfig, client: openai.OpenAI | None = None) -> Call:
    # The key comes from OPENAI_API_KEY. Retries are ours, so that the cap sees each one.
    api = client or openai.OpenAI(timeout=config.timeout_s, max_retries=0)

    def call(system: str, user: Prompt, schema: dict[str, object]) -> Completion:
        start = time.perf_counter()
        try:
            response = api.responses.create(
                model=model,
                instructions=system,
                input=_openai_input(user),
                reasoning={"effort": config.effort},
                max_output_tokens=config.max_output_tokens,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "contract_fields",
                        "schema": schema,
                        "strict": True,
                    }
                },
                store=False,  # do not keep the response in the OpenAI account
            )
        except openai.APIConnectionError as e:  # includes timeouts
            raise RetryableError(f"openai: {e}") from e
        except openai.APIStatusError as e:
            busy = e.status_code == 429 and e.code != "insufficient_quota"
            error = RetryableError if busy or e.status_code >= 500 else LLMError
            raise error(f"openai {e.status_code}: {e.message}") from e
        usage = response.usage
        if usage is None:
            raise LLMError("openai returned no usage, so the cost is unknown")
        return Completion(
            text=response.output_text if response.status == "completed" else "",
            tokens_in=usage.input_tokens,
            tokens_out=usage.output_tokens,
            latency_s=time.perf_counter() - start,
        )

    return call


class CachedModel:
    """Each call that is not cached reserves its worst-case cost first, so that calls running
    at the same time cannot go over the cap together.

    shortcut: a call that times out is not in the ledger, though OpenAI may bill it; check the
    usage page if a run reports timeouts.
    """

    def __init__(self, call: Call, config: ExtractionConfig, model: ModelConfig) -> None:
        self._call = call
        self._config = config
        self._model = model
        self._lock = threading.Lock()
        self._reserved = 0.0

    def cost(self, completion: Completion) -> float:
        return self._model.cost(completion.tokens_in, completion.tokens_out)

    def spent(self) -> float:
        path = self._config.ledger_path
        return float(json.loads(path.read_text())["usd"]) if path.exists() else 0.0

    def complete(
        self, system: str, user: Prompt, schema: dict[str, object], attempt: int
    ) -> Completion:
        c = self._config
        sent = user if isinstance(user, str) else [IMAGE_DETAIL, *user]
        key = json.dumps(
            [self._model.model, c.effort, c.max_output_tokens, system, sent, schema, attempt]
        )
        path: Path = c.cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()}.json"
        if path.exists():
            return Completion.model_validate_json(path.read_text(encoding="utf-8"))
        # Two characters per token is far below English text, so this is an upper bound.
        text = len(system) + len(json.dumps(schema)) + (len(user) if isinstance(user, str) else 0)
        images = 0 if isinstance(user, str) else len(user) * WORST_TOKENS_PER_IMAGE
        worst = self._model.cost(text // 2 + images, c.max_output_tokens)
        for wait_s in (5, 20, None):
            try:
                return self._paid_call(system, user, schema, worst, path)
            except RetryableError:
                if wait_s is None:
                    raise
                time.sleep(wait_s)
        raise AssertionError("unreachable")

    def _paid_call(
        self, system: str, user: Prompt, schema: dict[str, object], worst: float, path: Path
    ) -> Completion:
        with self._lock:
            committed = self.spent() + self._reserved
            if committed + worst > self._config.spend_cap_usd:
                raise BudgetExceededError(f"spend cap: ${committed:.2f} spent or reserved")
            self._reserved += worst
        try:
            result = self._call(system, user, schema)
            with self._lock:
                ledger = self._config.ledger_path
                ledger.parent.mkdir(parents=True, exist_ok=True)
                ledger.write_text(json.dumps({"usd": self.spent() + self.cost(result)}))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(result.model_dump_json(), encoding="utf-8")
            return result
        finally:
            with self._lock:
                self._reserved -= worst
