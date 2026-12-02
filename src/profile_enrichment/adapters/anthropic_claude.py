"""Real adapter for Claude Haiku (Anthropic API), used for company classification.

Reads ANTHROPIC_API_KEY (and optional ANTHROPIC_MODEL) from env. Never used in tests.
"""
from __future__ import annotations

import os
from typing import Optional

DEFAULT_MODEL = "claude-haiku-4-5-20251001"  # production value


class ClaudeHaikuLLM:  # pragma: no cover - needs a network and a key
    """Send one system prompt + user message, return the text reply."""

    def __init__(self, model: Optional[str] = None) -> None:
        import anthropic

        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = model or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        msg = self._client.messages.create(
            model=self._model, max_tokens=4000, temperature=0, system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(getattr(b, "text", "") for b in msg.content)
