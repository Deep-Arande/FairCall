"""LiteLLM wrapper: one interface to every provider, with retries, per-call
cost tracking in INR, and optional Langfuse tracing.

Design notes (why it looks like this):
  * LiteLLM is imported lazily (`_litellm()`), so importing this module — and
    the whole package — never requires the heavy dependency to be installed.
    That keeps unit tests fast and lets the CLI load even in a bare env.
  * Cost is tracked in INR because every published FairCall number is in INR.
    LiteLLM returns cost in USD; we convert with a single configurable rate
    (FAIRCALL_USD_INR) so the conversion is explicit and auditable.
  * Langfuse is wired through LiteLLM's native callback. It is strictly
    optional: the harness must run with FAIRCALL_LANGFUSE=0 or no keys.

CLI: `python -m faircall.llm --ping` makes one tiny call to each provider that
has a key set and prints model, latency, cost and (if enabled) a trace id.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from . import config

# A cheap, broadly-available model per provider, used only for `--ping`.
# Real agent/judge model IDs are set by the human in configs/agents/.
_PING_MODELS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "anthropic": "anthropic/claude-haiku-4-5-20251001",
    "gemini": "gemini/gemini-1.5-flash",
    "groq": "groq/llama-3.1-8b-instant",
    "openrouter": "openrouter/meta-llama/llama-3.1-8b-instruct",
}

# Exceptions worth retrying (transient): rate limits, timeouts, 5xx. We match
# by class name to avoid importing litellm's exception hierarchy eagerly.
_RETRYABLE_NAMES = {
    "RateLimitError",
    "APIConnectionError",
    "Timeout",
    "APITimeoutError",
    "ServiceUnavailableError",
    "InternalServerError",
}


class RetryableLLMError(RuntimeError):
    """Wraps a transient provider error so tenacity can retry it."""


@dataclass
class LLMResponse:
    """A single completion plus its bookkeeping."""

    text: str
    model: str
    cost_inr: float
    latency_ms: float
    usage: dict[str, int] = field(default_factory=dict)
    tool_calls: list[dict] = field(default_factory=list)
    trace_id: str | None = None
    raw: Any = None


@lru_cache(maxsize=1)
def _litellm():
    """Import and configure litellm lazily. Cached so callbacks register once."""
    import litellm  # noqa: PLC0415  (intentional lazy import)

    # Don't let litellm print keys or verbose payloads.
    litellm.drop_params = True
    litellm.set_verbose = False

    if config.langfuse_enabled() and _langfuse_keys_present():
        # Native LiteLLM -> Langfuse integration. Safe no-op if unused.
        if "langfuse" not in (litellm.success_callback or []):
            litellm.success_callback = [*(litellm.success_callback or []), "langfuse"]
        if "langfuse" not in (litellm.failure_callback or []):
            litellm.failure_callback = [*(litellm.failure_callback or []), "langfuse"]

    return litellm


def _langfuse_keys_present() -> bool:
    return bool(config.get_env("LANGFUSE_PUBLIC_KEY") and config.get_env("LANGFUSE_SECRET_KEY"))


def usd_to_inr(usd: float) -> float:
    """Convert USD to INR using FAIRCALL_USD_INR (default 88.0)."""
    rate = float(config.get_env("FAIRCALL_USD_INR", "88.0"))
    return round(usd * rate, 4)


def _is_retryable(exc: BaseException) -> bool:
    return type(exc).__name__ in _RETRYABLE_NAMES


@retry(
    retry=retry_if_exception_type(RetryableLLMError),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=1, min=1, max=20),
    reraise=True,
)
def _call_with_retries(litellm, **kwargs):
    try:
        return litellm.completion(**kwargs)
    except Exception as exc:  # noqa: BLE001  — classify then re-raise
        if _is_retryable(exc):
            raise RetryableLLMError(str(exc)) from exc
        raise


def complete(
    model: str,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.0,
    max_tokens: int | None = None,
    metadata: dict[str, Any] | None = None,
    api_base: str | None = None,
    api_key: str | None = None,
    extra_body: dict[str, Any] | None = None,
    **kwargs: Any,
) -> LLMResponse:
    """Run one chat completion and return text + cost (INR) + latency.

    `metadata` is forwarded to LiteLLM (used by the Langfuse callback for
    trace tagging: e.g. {"trace_name", "scenario_id", "agent_id"}).

    `api_base` points at a local / self-hosted OpenAI-compatible server (e.g.
    llama.cpp). When set, the call is treated as local: no pricing lookup
    (cost ₹0) and a dummy key is used if none is given.
    """
    litellm = _litellm()
    is_local = api_base is not None

    call_kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        **kwargs,
    }
    if max_tokens is not None:
        call_kwargs["max_tokens"] = max_tokens
    if metadata is not None:
        call_kwargs["metadata"] = metadata
    if api_base is not None:
        call_kwargs["api_base"] = api_base
        # Most local servers ignore the key but LiteLLM/OpenAI client wants one.
        call_kwargs["api_key"] = api_key or "sk-local"
    elif api_key is not None:
        call_kwargs["api_key"] = api_key
    if extra_body:
        # Forwarded verbatim into the request body (e.g. llama.cpp's
        # chat_template_kwargs to toggle a reasoning model's thinking).
        call_kwargs["extra_body"] = extra_body

    start = time.perf_counter()
    response = _call_with_retries(litellm, **call_kwargs)
    latency_ms = (time.perf_counter() - start) * 1000.0

    text = ""
    tool_calls: list[dict] = []
    try:
        message = response.choices[0].message
        text = _strip_thinking(message.content or "")
        tool_calls = _parse_tool_calls(getattr(message, "tool_calls", None))
    except (AttributeError, IndexError):
        text = ""

    cost_inr = 0.0
    if not is_local:
        try:
            usd = litellm.completion_cost(completion_response=response) or 0.0
            cost_inr = usd_to_inr(usd)
        except Exception:  # noqa: BLE001 — missing price data must not break a run
            cost_inr = 0.0

    usage: dict[str, int] = {}
    raw_usage = getattr(response, "usage", None)
    if raw_usage is not None:
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            val = getattr(raw_usage, key, None)
            if val is not None:
                usage[key] = int(val)

    trace_id = None
    hidden = getattr(response, "_hidden_params", None)
    if isinstance(hidden, dict):
        trace_id = hidden.get("trace_id") or hidden.get("litellm_trace_id")

    return LLMResponse(
        text=text,
        model=model,
        cost_inr=cost_inr,
        latency_ms=round(latency_ms, 1),
        usage=usage,
        tool_calls=tool_calls,
        trace_id=trace_id,
        raw=response,
    )


_THINK_RE = None


def _strip_thinking(text: str) -> str:
    """Remove `<think>...</think>` reasoning blocks that some local reasoning
    models (e.g. Qwen) emit inline, leaving only the user-facing answer.

    llama.cpp usually separates reasoning into `reasoning_content`, so `content`
    is already clean; this is a defensive fallback for builds that inline it."""
    global _THINK_RE
    if "<think>" not in text:
        return text
    import re

    if _THINK_RE is None:
        _THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
    return _THINK_RE.sub("", text).strip()


def _parse_tool_calls(raw_tool_calls: Any) -> list[dict]:
    """Normalise a provider's tool_calls into [{id, name, args}] dicts."""
    import json

    out: list[dict] = []
    for tc in raw_tool_calls or []:
        func = getattr(tc, "function", None)
        name = getattr(func, "name", None)
        raw_args = getattr(func, "arguments", None)
        if isinstance(raw_args, str):
            try:
                args = json.loads(raw_args) if raw_args else {}
            except json.JSONDecodeError:
                args = {"_raw": raw_args}
        elif isinstance(raw_args, dict):
            args = raw_args
        else:
            args = {}
        out.append({"id": getattr(tc, "id", None), "name": name, "args": args})
    return out


def ping(provider: str) -> LLMResponse:
    """Make one minimal call to a provider to prove connectivity."""
    model = _PING_MODELS[provider]
    return complete(
        model=model,
        messages=[{"role": "user", "content": "Reply with the single word: pong"}],
        temperature=0.0,
        max_tokens=5,
        metadata={"trace_name": "faircall-ping", "provider": provider},
    )


def _ping_all() -> int:
    """Ping every configured provider. Returns a process exit code."""
    providers = config.configured_providers()
    if not providers:
        print(
            "No providers configured. Set at least one of "
            "OPENAI_API_KEY / ANTHROPIC_API_KEY / GEMINI_API_KEY / "
            "GROQ_API_KEY / OPENROUTER_API_KEY in .env."
        )
        return 1

    lf = "on" if (config.langfuse_enabled() and _langfuse_keys_present()) else "off"
    print(f"Pinging {len(providers)} provider(s). Langfuse tracing: {lf}.\n")

    failures = 0
    for provider in providers:
        try:
            resp = ping(provider)
            trace = f" trace={resp.trace_id}" if resp.trace_id else ""
            print(
                f"  [ok]   {provider:<11} {resp.model}  "
                f"{resp.latency_ms:.0f} ms  INR {resp.cost_inr:.4f}  "
                f"-> {resp.text.strip()!r}{trace}"
            )
        except Exception as exc:  # noqa: BLE001 — report, don't crash the loop
            failures += 1
            print(f"  [FAIL] {provider:<11} {type(exc).__name__}: {exc}")

    print(f"\n{len(providers) - failures}/{len(providers)} provider(s) reachable.")
    return 0 if failures == 0 else 2


def _main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="python -m faircall.llm")
    parser.add_argument(
        "--ping",
        action="store_true",
        help="Make one call to each configured provider and report cost/latency.",
    )
    args = parser.parse_args(argv)

    if args.ping:
        return _ping_all()

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
