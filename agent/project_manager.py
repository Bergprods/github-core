"""ProjectManager - high-level orchestration that composes services.

Provides convenient methods used by workflows to create tickets, provision
branches and move tickets between project columns.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import logging

from .manager import Manager
from .services.issue_service import IssueService
from .services.branch_service import BranchService, _slugify
from .services.project_service import ProjectService
from .services.project_planner import ProjectPlanner

logger = logging.getLogger(__name__)


class ProjectManager(Manager):
    """Orchestrates project-level operations using smaller services.

    This manager provides higher-level atomic operations that combine the
    lower-level services we've implemented.
    """

    def __init__(
        self,
        event: Optional[Dict[str, Any]] = None,
        token_env: Optional[str] = None,
        issue_svc: Optional[IssueService] = None,
        branch_svc: Optional[BranchService] = None,
        project_svc: Optional[ProjectService] = None,
    ):
        super().__init__(event=event, token_env=token_env)
        self.issue_svc = issue_svc or IssueService(event=event, token_env=token_env)
        self.branch_svc = branch_svc or BranchService(event=event, token_env=token_env)
        self.project_svc = project_svc or ProjectService(event=event, token_env=token_env)
        self.planner = ProjectPlanner()

    def create_ticket_with_branch(
        self,
        title: str,
        description: Optional[str] = None,
        tags: Optional[List[str]] = None,
        project: Optional[str] = None,
        column: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create an issue and a corresponding branch+PR, and return a summary.

        If `project` (and optionally `column`) is provided the created issue will
        be added/moved to that project/column using the configured ProjectService.
        """
        logger.info("ProjectManager: create ticket '%s'", title)

        issue = self.issue_svc.create_issue(title=title, description=description, tags=tags)
        issue_number = int(issue["number"])
        issue_url = issue["url"]

        branch_name = _slugify(title)

        # annotate issue with branch mapping for traceability
        if hasattr(self.issue_svc, "append_to_issue_body"):
            try:
                self.issue_svc.append_to_issue_body(issue_number, f"\n\nBranch: {branch_name}")
            except Exception:
                logger.exception("Failed to annotate issue body with branch mapping")

        # ask planner for a suggested solution and append it to the issue
        try:
            suggestion = self.planner.propose_solution(title, description or "", tags)
            if hasattr(self.issue_svc, "append_to_issue_body"):
                try:
                    self.issue_svc.append_to_issue_body(issue_number, f"\n\n## Suggested solution\n{suggestion}")
                except Exception:
                    logger.exception("Failed to append suggestion to issue body")
        except Exception:
            logger.exception("Planner failed; continuing without suggestion")

        pr_result = self.branch_svc.create_branch_and_pr(branch_name)

        out: Dict[str, Any] = {
            "issue_number": issue_number,
            "issue_url": issue_url,
            "branch_name": branch_name,
            "pr_result": pr_result,
        }

        # Optionally add the created issue to a project/column
        if project:
            try:
                move_res = self.move_ticket(issue_number, project, column or "")
                out["moved_to_project"] = move_res
            except Exception:
                logger.exception("Failed to move issue %s to project %s/%s", issue_number, project, column)

        return out

    def move_ticket(self, issue_number: int, project: str, column: str) -> Dict[str, Any]:
        """Move ticket to a project/column using project service."""
        logger.info("ProjectManager: move issue %s to %s/%s", issue_number, project, column)
        return self.project_svc.move_ticket(issue_number, project, column)

    def get_ticket(self, identifier: Any) -> Dict[str, Any]:
        """Return ticket details by issue number or branch name."""
        return self.project_svc.get_ticket(identifier)
