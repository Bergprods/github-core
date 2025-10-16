import sys
from pathlib import Path

# ensure project root is on sys.path for test discovery
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.agent import Agent


def test_agent_runs():
    a = Agent({"action": "labeled", "label": {"name": "test"}})
    out = a.run()
    assert "labeled 'test'" in out
