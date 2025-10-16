"""ProjectPlanner: creates solution proposals for tickets using an LLM.

This service is a thin wrapper around an LLM (OpenAI) that formulates a
suggested solution / action plan given a ticket title and description.
It reads the API key from OPENAI_API_KEY environment variable. In tests the
propose_solution method should be monkeypatched to avoid external calls.
"""

from __future__ import annotations

from typing import Optional
import os
import logging

logger = logging.getLogger(__name__)

try:
    import openai
except Exception:  # pragma: no cover - if openai not installed, we'll fallback
    openai = None


class ProjectPlanner:
    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4"):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model
        if openai and self.api_key:
            openai.api_key = self.api_key

    def propose_solution(self, title: str, description: str = "", tags: Optional[list] = None) -> str:
        """Return a suggested solution/action plan as text.

        If OpenAI is not configured, returns a deterministic stub.
        """
        prompt = self._build_prompt(title, description, tags)
        if not openai or not self.api_key:
            logger.info("OpenAI not configured; returning stub proposal")
            return self._stub_response(title, description)

        try:
            resp = openai.ChatCompletion.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a pragmatic engineering planner. Produce concise action plans."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=512,
                temperature=0.2,
            )
            content = resp["choices"][0]["message"]["content"]
            return content.strip()
        except Exception:
            logger.exception("LLM call failed; returning stub response")
            return self._stub_response(title, description)

    def _build_prompt(self, title: str, description: str, tags: Optional[list]) -> str:
        parts = [f"Title: {title}", f"Description: {description or '(no description)'}"]
        if tags:
            parts.append(f"Tags: {', '.join(tags)}")
        parts.append("Produce a short actionable plan (3-6 steps) to resolve or investigate the issue. Keep it practical and mention any tests or safety checks.")
        return "\n\n".join(parts)

    def _stub_response(self, title: str, description: str) -> str:
        return (
            f"Proposed solution for '{title}':\n"
            "1) Investigate root cause and reproduce locally.\n"
            "2) Implement a minimal fix with backwards compatibility.\n"
            "3) Add unit/integration tests covering the regression.\n"
            "4) Create PR and request review.\n\n"
            "Notes: ensure logging and error handling are included."
        )
