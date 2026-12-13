"""AI client. Two implementations with the SAME interface (Strategy pattern):

  StubLLM   - default, no network, no key, deterministic (good for tests)
  GeminiLLM - real Gemini, only if the env var GEMINI_API_KEY is set

AI only PROPOSES. The workflow checks its output before anything is published.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Protocol

from engine import StepError, TransientError

from .text import iso_dates, urls, words


class LLM(Protocol):
    name: str

    def draft_update(self, card: dict[str, Any], page_text: str) -> dict[str, Any]: ...

    def select_card(self, question: str, candidates: list[dict[str, Any]]) -> str | None: ...


class StubLLM:
    """Fake AI with simple rules. `flaky_calls` = how many first calls fail (to show retry)."""

    name = "stub"

    def __init__(self, flaky_calls: int = 0) -> None:
        self.flaky_calls = flaky_calls

    def _maybe_fail(self) -> None:
        if self.flaky_calls > 0:
            self.flaky_calls -= 1
            raise TransientError("stub AI: simulated 503 Service Unavailable")

    def draft_update(self, card: dict[str, Any], page_text: str) -> dict[str, Any]:
        self._maybe_fail()
        lines = [line.strip() for line in page_text.splitlines() if line.strip()]
        body = [line for line in lines if not line.startswith("#")]
        dates = iso_dates(page_text)
        return {
            "answer": " ".join(body[:2]),
            "valid_until": max(dates) if dates else None,
            "source_urls": urls(page_text) or card["source_urls"],
        }

    def select_card(self, question: str, candidates: list[dict[str, Any]]) -> str | None:
        self._maybe_fail()
        best = max(candidates, key=lambda c: c["score"], default=None)
        # "I don't know" is a valid answer: refuse if the match is weak.
        if best is None or best["score"] < 0.4 or not words(question):
            return None
        return best["intent_id"]


class GeminiLLM:
    """Real Gemini via REST (no extra library). Key comes ONLY from the environment."""

    name = "gemini"
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash", timeout: float = 30) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def _ask_json(self, prompt: str) -> dict[str, Any]:
        body = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
        }).encode()
        request = urllib.request.Request(
            self.URL.format(model=self.model),
            data=body,
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as error:
            if error.code in (429, 500, 502, 503, 504):
                raise TransientError(f"Gemini HTTP {error.code}") from None
            raise StepError(f"Gemini HTTP {error.code}") from None
        except (urllib.error.URLError, TimeoutError) as error:
            raise TransientError(f"Gemini network error: {error}") from None
        try:
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
            result = json.loads(text)
        except (KeyError, IndexError, json.JSONDecodeError):
            raise StepError("Gemini returned no valid JSON") from None
        if not isinstance(result, dict):
            raise StepError("Gemini JSON is not an object")
        return result

    def draft_update(self, card: dict[str, Any], page_text: str) -> dict[str, Any]:
        prompt = (
            "You update an FAQ card for university students. Use ONLY the source page.\n"
            'Return JSON: {"answer": str, "valid_until": "YYYY-MM-DD" or null, "source_urls": [str]}.\n'
            f"Current card:\n{json.dumps(card, ensure_ascii=False)}\n\nSource page:\n{page_text}"
        )
        result = self._ask_json(prompt)
        if not isinstance(result.get("answer"), str) or not isinstance(result.get("source_urls"), list):
            raise StepError("Gemini draft has wrong fields")
        return result

    def select_card(self, question: str, candidates: list[dict[str, Any]]) -> str | None:
        options = [{"intent_id": c["intent_id"], "title": c["title"]} for c in candidates]
        prompt = (
            "Pick the card that answers the student's question, or null if none fits.\n"
            'Return JSON: {"intent_id": str or null}.\n'
            f"Question: {question}\nCards: {json.dumps(options, ensure_ascii=False)}"
        )
        chosen = self._ask_json(prompt).get("intent_id")
        # Never trust an id the model invented.
        return chosen if chosen in {c["intent_id"] for c in candidates} else None


def make_llm(flaky_calls: int = 0) -> LLM:
    key = os.environ.get("GEMINI_API_KEY")
    if key:
        return GeminiLLM(key, os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"))
    return StubLLM(flaky_calls)
