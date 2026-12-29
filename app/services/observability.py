"""LangSmith observability configuration without exposing secrets."""

from __future__ import annotations

import os
from typing import Any, Dict

from dotenv import load_dotenv

try:
    from langsmith import traceable  # type: ignore
except Exception:  # pragma: no cover
    def traceable(*args, **kwargs):
        def _decorator(fn):
            return fn
        return _decorator


def configure_langsmith() -> Dict[str, Any]:
    """
    Load LangSmith settings from environment variables and return a sanitized summary.
    Never logs or returns the API key value.
    """
    load_dotenv()

    tracing_raw = os.getenv("LANGSMITH_TRACING", "false").strip().lower()
    tracing_enabled = tracing_raw in ("true", "1", "yes")
    api_key = os.getenv("LANGSMITH_API_KEY", "").strip()
    project = os.getenv("LANGSMITH_PROJECT", "shramii-voice-agent").strip() or "shramii-voice-agent"
    endpoint = os.getenv("LANGSMITH_ENDPOINT", "").strip()

    # Keep LangChain/LangSmith env vars aligned when tracing is active
    if tracing_enabled and api_key:
        os.environ.setdefault("LANGSMITH_TRACING", "true")
        os.environ.setdefault("LANGSMITH_PROJECT", project)

    return {
        "tracing_enabled": tracing_enabled and bool(api_key),
        "tracing_requested": tracing_enabled,
        "api_key_configured": bool(api_key),
        "project": project,
        "endpoint": endpoint,
    }


__all__ = ["configure_langsmith", "traceable"]
