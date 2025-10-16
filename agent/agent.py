"""Simple agent implementation (stub).

This agent reads the incoming GitHub event and returns a short summary.
Later we will add OpenAI calls, GitHub PR creation and patch application.
"""

from typing import Any


class Agent:
    def __init__(self, event: dict[str, Any] | None = None):
        self.event = event or {}

    def run(self) -> str:
        # Very small analysis: check if this was an issue labeled event
        ev = self.event or {}
        action = ev.get("action")
        label = None
        if "label" in ev:
            label = ev["label"].get("name")

        if action == "labeled" and label:
            return f"Agent: issue labeled '{label}' detected"

        return "Agent: manual run or unsupported event"
