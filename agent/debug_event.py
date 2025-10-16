"""Debug helper to print event keys and derived branch name.

This is used by the CI debug step instead of an inline heredoc to keep YAML
files clean and avoid linter issues in editors.
"""
import json
import sys
from pathlib import Path
from .services.branch_service import BranchService


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    if not path:
        print("No event path provided")
        return
    p = Path(path)
    if not p.exists():
        print(f"Event file not found: {path}")
        return
    ev = json.loads(p.read_text())
    print("Event keys:", sorted(list(ev.keys())))
    issue = ev.get("issue")
    if isinstance(issue, dict):
        print("Issue title:", issue.get("title"))
        print("Issue number:", issue.get("number"))
    label = ev.get("label")
    if isinstance(label, dict):
        print("Label name:", label.get("name"))
    svc = BranchService(event=ev)
    print("Determined branch (dry-run):", svc._determine_branch_name())


if __name__ == "__main__":
    main()
