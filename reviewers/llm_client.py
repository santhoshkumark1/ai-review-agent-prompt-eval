"""Small provider-neutral LLM client.

The reviewer only needs "send a system prompt + user message, get text + token counts back", so that is the
whole interface. Claude (Anthropic) is the default provider; OpenAI is supported with the same interface.
API keys come only from environment variables. Keys and document text are never logged.

`FakeClient` returns scripted responses. It exists ONLY for tests and offline demos; results produced with it
are labelled "offline-fake" and are never reported as model scores.
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import Protocol

log = logging.getLogger("ai_review_agent.llm")

# USD per 1M tokens (input, output). Anthropic prices from the official model table (checked 2026-12-14).
# OpenAI prices change often, so they are read from env vars instead of being hard-coded here.
ANTHROPIC_PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-5"


class LLMError(RuntimeError):
    """A call failed after retries (network, rate limit, auth, refusal ...). Message is safe to show users."""


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    model: str
    cost_usd: float


class LLMClient(Protocol):
    name: str
    model: str

    def complete(self, system: str, user: str, max_tokens: int = 16000) -> LLMResponse: ...


def _cost(prices: tuple[float, float] | None, inp: int, out: int) -> float:
    if not prices:
        return 0.0
    return inp / 1e6 * prices[0] + out / 1e6 * prices[1]


class AnthropicClient:
    name = "anthropic"

    def __init__(self, model: str | None = None, effort: str | None = None, timeout_s: float = 120.0, max_retries: int = 3):
        import anthropic  # imported lazily so tests and the deterministic path don't need network setup

        self._anthropic = anthropic
        self.model = model or os.getenv("LLM_MODEL", DEFAULT_ANTHROPIC_MODEL)
        self.effort = effort or os.getenv("LLM_EFFORT", "low")
        # The SDK retries 429/5xx/connection errors with exponential backoff; we only set how many times.
        self._client = anthropic.Anthropic(timeout=timeout_s, max_retries=max_retries)

    def complete(self, system: str, user: str, max_tokens: int = 16000) -> LLMResponse:
        a = self._anthropic
        t0 = time.perf_counter()
        try:
            msg = self._client.beta.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": self.effort},
                # If a safety classifier declines, the API re-runs the request on a fallback model in the same call.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except a.AuthenticationError as e:
            raise LLMError("Anthropic authentication failed: check ANTHROPIC_API_KEY") from e
        except a.RateLimitError as e:
            raise LLMError("Anthropic rate limit hit after retries") from e
        except a.BadRequestError as e:
            raise LLMError(f"Anthropic rejected the request ({e.status_code})") from e
        except a.APIStatusError as e:
            raise LLMError(f"Anthropic API error ({e.status_code})") from e
        except a.APIConnectionError as e:
            raise LLMError("Could not reach the Anthropic API") from e
        latency = time.perf_counter() - t0
        if msg.stop_reason == "refusal":
            raise LLMError("The model declined this request")
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        u = msg.usage
        log.info("anthropic call model=%s in=%s out=%s latency=%.2fs stop=%s", self.model, u.input_tokens, u.output_tokens,
                 latency, msg.stop_reason)
        return LLMResponse(text, u.input_tokens, u.output_tokens, latency, self.model,
                           _cost(ANTHROPIC_PRICES.get(self.model), u.input_tokens, u.output_tokens))


class OpenAIClient:
    name = "openai"

    def __init__(self, model: str | None = None, timeout_s: float = 120.0, max_retries: int = 3):
        import openai

        self._openai = openai
        self.model = model or os.getenv("OPENAI_MODEL", "")
        if not self.model:
            raise LLMError("Set OPENAI_MODEL to use the OpenAI provider")
        pin, pout = os.getenv("OPENAI_INPUT_PRICE_PER_MTOK"), os.getenv("OPENAI_OUTPUT_PRICE_PER_MTOK")
        self.prices = (float(pin), float(pout)) if pin and pout else None
        self._client = openai.OpenAI(timeout=timeout_s, max_retries=max_retries)

    def complete(self, system: str, user: str, max_tokens: int = 16000) -> LLMResponse:
        o = self._openai
        t0 = time.perf_counter()
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                max_completion_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            )
        except o.AuthenticationError as e:
            raise LLMError("OpenAI authentication failed: check OPENAI_API_KEY") from e
        except o.RateLimitError as e:
            raise LLMError("OpenAI rate limit hit after retries") from e
        except o.APIStatusError as e:
            raise LLMError(f"OpenAI API error ({e.status_code})") from e
        except o.APIConnectionError as e:
            raise LLMError("Could not reach the OpenAI API") from e
        latency = time.perf_counter() - t0
        text = resp.choices[0].message.content or ""
        inp, out = resp.usage.prompt_tokens, resp.usage.completion_tokens
        log.info("openai call model=%s in=%s out=%s latency=%.2fs", self.model, inp, out, latency)
        return LLMResponse(text, inp, out, latency, self.model, _cost(self.prices, inp, out))


class FakeClient:
    """Scripted responses for tests. Each item is a string to return or an Exception to raise."""

    name = "offline-fake"

    def __init__(self, responses: list[str | Exception] | None = None, model: str = "offline-fake"):
        self.responses = list(responses or [])
        self.model = model
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str, max_tokens: int = 16000) -> LLMResponse:
        self.calls.append((system, user))
        item = self.responses.pop(0) if self.responses else '{"findings": []}'
        if isinstance(item, Exception):
            raise item
        return LLMResponse(item, len(system + user) // 4, len(item) // 4, 0.0, self.model, 0.0)


def get_client(provider: str | None = None) -> LLMClient:
    provider = (provider or os.getenv("LLM_PROVIDER", "anthropic")).lower()
    if provider == "anthropic":
        return AnthropicClient()
    if provider == "openai":
        return OpenAIClient()
    raise LLMError(f"Unknown LLM_PROVIDER '{provider}' (use anthropic or openai)")


def llm_available(provider: str | None = None) -> bool:
    """True when credentials for the chosen provider are present in the environment."""
    provider = (provider or os.getenv("LLM_PROVIDER", "anthropic")).lower()
    if provider == "openai":
        return bool(os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_MODEL"))
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))
