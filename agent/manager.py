"""Manager base classes for orchestration-level logic.

Managers orchestrate multiple services to perform higher-level business flows.
"""

from __future__ import annotations

from typing import Any, Dict, Optional
from .services.agent_service import AgentService


class Manager(AgentService):
    """Base manager that inherits AgentService for access to event and token.

    Concrete managers (ProjectManager) implement higher-level flows by
    composing services (IssueService, BranchService, ProjectService, ...).
    """

    def __init__(self, event: Optional[Dict[str, Any]] = None, token_env: Optional[str] = None):
        super().__init__(event=event, token_env=token_env)

    def run(self) -> Any:
        raise NotImplementedError()
