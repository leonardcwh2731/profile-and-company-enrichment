"""LLM adapters. The mock is the default so the demo and tests need no keys."""
from __future__ import annotations

import json
import os
import re
from typing import List, Optional, Protocol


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


# Keyword rules the mock uses to imitate a classifier. Example values, simplified.
_MOCK_RULES = (
    (r"\bagency\b|creative shop|brand consultancy", "advertising_marketing", "agency", "B2B"),
    (r"marketplace|connects .* with", "technology", "marketplace", "B2C"),
    (r"subscription software|saas|platform for (teams|businesses)", "technology", "saas", "B2B"),
    (r"skincare|apparel|footwear|coffee|sells? .* (online|direct)", "consumer_goods", "dtc", "B2C"),
    (r"production company|film studio|post-production|video studio", "media_entertainment",
     "services_firm", "B2B"),
    (r"clinic|dental practice|law firm", "health_medical", "local_business", "B2C"),
    (r"manufactur|wholesale|distribut", "manufacturing_industrial", "manufacturer", "B2B"),
    (r"bank|insurer|university|hospital system", "financial_services", "institution", "B2C"),
    (r"consulting|advisory firm|research firm", "professional_services", "services_firm", "B2B"),
)


class MockLLM:
    """Deterministic stand-in: answers the classification prompt with keyword rules.

    It reads the same numbered lines a real model would see and returns JSON in the
    same shape, so the parsing and caching code is exercised for real.
    """

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        items: List[dict] = []
        for line in user.splitlines():
            parts = [x.strip() for x in line.split("|")]
            if len(parts) < 4 or not parts[0].isdigit():
                continue
            text = " ".join(parts[1:]).lower()
            item = {"i": int(parts[0]), "industry": "other", "model": "other", "audience": None}
            for pattern, industry, model, audience in _MOCK_RULES:
                if re.search(pattern, text):
                    item.update(industry=industry, model=model, audience=audience)
                    break
            items.append(item)
        return "Here is the classification.\n" + json.dumps({"items": items})


class AnthropicLLM:  # pragma: no cover - needs a network and a key
    """Real adapter. Used only when ANTHROPIC_API_KEY is set and `anthropic` is installed."""

    def __init__(self, model: Optional[str] = None) -> None:
        import anthropic

        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = model or os.environ.get("ANTHROPIC_MODEL") or "claude-haiku-4-5"
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        msg = self._client.messages.create(
            model=self._model, max_tokens=2000, temperature=0, system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(getattr(b, "text", "") for b in msg.content)


def default_llm() -> LLM:
    """The Anthropic adapter when a key is set and the SDK is installed, else the mock."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return AnthropicLLM()
        except ImportError:
            pass
    return MockLLM()
