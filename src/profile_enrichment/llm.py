"""LLM interface and reply parsing. Adapters live in `profile_enrichment.adapters`."""
from __future__ import annotations

import json
import os
from typing import Optional, Protocol


class LLM(Protocol):
    """Anything that turns a system prompt and a user message into text."""

    def complete(self, system: str, user: str) -> str:  # pragma: no cover - interface
        ...


def extract_json_object(text: str) -> Optional[dict]:
    """Return the LAST complete JSON object in a model reply, or None.

    A model sometimes answers, reconsiders, and answers again. A greedy `{.*}` regex
    would span both answers and fail to parse; decoding each candidate and keeping the
    last top-level one returns the answer the model settled on.
    """
    decoder = json.JSONDecoder()
    found: Optional[dict] = None
    i = 0
    while True:
        start = text.find("{", i)
        if start < 0:
            return found
        try:
            obj, end = decoder.raw_decode(text, start)
        except ValueError:
            i = start + 1
            continue
        if isinstance(obj, dict):
            found = obj
        i = end


def default_llm() -> LLM:
    """Claude Haiku when ANTHROPIC_API_KEY is set and `anthropic` is installed, else the mock."""
    from profile_enrichment.adapters.mock import MockLLM

    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            from profile_enrichment.adapters.anthropic_claude import ClaudeHaikuLLM

            return ClaudeHaikuLLM()
        except ImportError:
            pass
    return MockLLM()
