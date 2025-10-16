"""Orchestrator that delegates branch work to BranchService."""

from typing import Any, Dict

from .services.branch_service import BranchService


def run_branch_agent(event: Dict[str, Any]) -> str:
    svc = BranchService(event=event)
    return svc.run()
