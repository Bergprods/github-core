"""CLI entry to create a classic GitHub Project using ProjectService.

Usage (as module):
  python -m agent.create_project --name "My Project" --description "desc" --private false

Reads repository from GITHUB_REPOSITORY env when event is absent.
Uses GITHUB_APP_TOKEN or GITHUB_TOKEN for auth (provided by workflow).
"""
from __future__ import annotations

import argparse
import json
import os
from typing import Optional

from .services.project_service import ProjectService


def str2bool(v: Optional[str]) -> bool:
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in {"1", "true", "yes", "y"}


def main():
    parser = argparse.ArgumentParser(description="Create a classic GitHub Project in the repository")
    parser.add_argument("--name", required=True, help="Project name")
    parser.add_argument("--description", default="", help="Project description/body")
    parser.add_argument("--private", default="false", help="Whether project is private (true/false)")
    args = parser.parse_args()

    svc = ProjectService(event={})
    res = svc.create_project(name=args.name, body=args.description, private=str2bool(args.private))
    print(json.dumps(res))


if __name__ == "__main__":
    main()
