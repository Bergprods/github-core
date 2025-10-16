"""CLI entry to create a GitHub Projects v2 project via GraphQL.

Usage:
  python -m agent.create_project_v2 --title "My V2 Project" --description "desc" [--owner bergprods]
"""
from __future__ import annotations

import argparse
import json
from typing import Optional

from .services.project_service import ProjectService


def main():
    parser = argparse.ArgumentParser(description="Create a Projects v2 board via GraphQL")
    parser.add_argument("--title", required=True)
    parser.add_argument("--description", default="")
    parser.add_argument("--owner", default=None, help="Owner login (org or user). Defaults to repo owner")
    args = parser.parse_args()

    svc = ProjectService(event={})
    res = svc.create_project_v2(title=args.title, description=args.description or None, owner_login=args.owner)
    print(json.dumps(res))


if __name__ == "__main__":
    main()
