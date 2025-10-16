"""Entrypoint for the agent.

Usage: python -m agent.main <github_event_path>
If no path is provided, runs in manual mode.
"""

import json
import sys
import logging
from pathlib import Path
from .agent import Agent
from .branch_agent import run_branch_agent

# Ensure logging from agents is visible in GitHub Actions logs
import logging
logging.basicConfig(level=logging.INFO)


def main(event_path: str | None):
    event = {}
    if event_path:
        p = Path(event_path)
        if p.exists():
            with p.open("r", encoding="utf-8") as f:
                event = json.load(f)

    agent = Agent(event)
    result = agent.run()
    print(result)
    # also run branch orchestrator and print result (idempotent if nothing to do)
    print(run_branch_agent(event))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
