"""Environment / settings loading for FairCall.

Loads `.env` once (if present) and exposes small helpers so the rest of the
codebase never reads os.environ directly. Keys are never logged or printed.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the repo root if it exists. Values already in the real
# environment take precedence (override=False).
_REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_REPO_ROOT / ".env", override=False)


def get_env(name: str, default: str | None = None) -> str | None:
    """Return an environment variable, or `default` if unset/empty."""
    value = os.environ.get(name)
    return value if value else default


def require_env(name: str) -> str:
    """Return an environment variable or raise a clear error if missing."""
    value = get_env(name)
    if not value:
        raise RuntimeError(
            f"Required environment variable {name!r} is not set. "
            "Copy .env.example to .env and fill it in."
        )
    return value


def langfuse_enabled() -> bool:
    """Whether Langfuse tracing is on. Default on; FAIRCALL_LANGFUSE=0 disables."""
    return get_env("FAIRCALL_LANGFUSE", "1") != "0"


@lru_cache(maxsize=1)
def configured_providers() -> dict[str, str]:
    """Map of provider name -> the env var that gates it, for providers that
    currently have a key set. Used by `faircall.llm --ping`."""
    candidates = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "gemini": "GEMINI_API_KEY",
        "groq": "GROQ_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
    }
    return {prov: var for prov, var in candidates.items() if get_env(var)}


def repo_root() -> Path:
    return _REPO_ROOT
