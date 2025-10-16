"""ProjectService: high-level manager to orchestrate Issue and Branch services.

Provides methods to create tickets (issue + branch + PR), read tickets and move
tickets between project columns. It delegates concrete operations to
IssueService and BranchService so those can be mocked in tests.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import logging
import os
import requests

from .agent_service import AgentService
from .issue_service import IssueService
from .branch_service import BranchService, _slugify
from github import Github, GithubException

logger = logging.getLogger(__name__)


class ProjectService(AgentService):
    """High-level manager for project-related operations.

    It composes IssueService and BranchService. Methods are intentionally
    small and declarative; more complex flows (validation, retries, audits)
    can be added later.
    """

    def __init__(
        self,
        event: Optional[Dict[str, Any]] = None,
        token_env: Optional[str] = None,
        issue_svc: Optional[IssueService] = None,
        branch_svc: Optional[BranchService] = None,
    ):
        super().__init__(event=event, token_env=token_env)
        self.issue_svc = issue_svc or IssueService(event=event, token_env=token_env)
        self.branch_svc = branch_svc or BranchService(event=event, token_env=token_env)

    def create_ticket(self, title: str, description: Optional[str] = None, tags: Optional[List[str]] = None) -> Dict[str, Any]:
        """Create an issue and its corresponding branch + PR.

        Returns a dict with keys: issue_number, issue_url, branch_name, pr_result.
        """
        logger.info("Creating ticket: %s", title)
        issue = self.issue_svc.create_issue(title=title, description=description, tags=tags)
        issue_number = int(issue.get("number"))
        issue_url = issue.get("url")

        # canonical branch name derived from title
        branch_name = _slugify(title)

        # optionally annotate issue with branch mapping if supported
        if hasattr(self.issue_svc, "append_to_issue_body"):
            try:
                self.issue_svc.append_to_issue_body(issue_number, f"\n\nBranch: {branch_name}")
            except Exception:
                logger.exception("Failed to annotate issue with branch mapping")

        # create branch and PR
        pr_result = self.branch_svc.create_branch_and_pr(branch_name)

        return {
            "issue_number": issue_number,
            "issue_url": issue_url,
            "branch_name": branch_name,
            "pr_result": pr_result,
        }

    def get_ticket(self, identifier: Any) -> Dict[str, Any]:
        """Get ticket by issue number or by branch name.

        If identifier is int -> delegate to IssueService.get_issue.
        If branch name -> attempt to find issue by branch via IssueService.find_issue_by_branch.
        """
        if isinstance(identifier, int):
            if hasattr(self.issue_svc, "get_issue"):
                return self.issue_svc.get_issue(identifier)
            raise NotImplementedError("IssueService.get_issue not implemented")

        # assume branch name
        if hasattr(self.issue_svc, "find_issue_by_branch"):
            return self.issue_svc.find_issue_by_branch(identifier)
        raise NotImplementedError("IssueService.find_issue_by_branch not implemented")

    def move_ticket(self, issue_number: int, project: str, column: str) -> Dict[str, Any]:
        """Move an issue to a project/column. Delegates to IssueService or a Project API service.

        Returns a small dict describing the result.
        """
        if hasattr(self.issue_svc, "move_issue_to_project"):
            return self.issue_svc.move_issue_to_project(issue_number, project, column)
        raise NotImplementedError("IssueService.move_issue_to_project not implemented")

    def create_project(self, name: str, body: Optional[str] = None, private: bool = False) -> Dict[str, Any]:
        """Create a classic GitHub Project in the repository.

        Note: Classic repository projects do not support a "private" flag via REST.
        The "private" parameter is accepted for forward compatibility but ignored here.

        Returns a dict with id, name and url of the created project.
        """
        token = self.token
        if not token:
            raise RuntimeError("Missing token in environment; set GITHUB_APP_TOKEN or GITHUB_TOKEN")

        repo_full = self.get_repo_full_name()
        if not repo_full:
            raise RuntimeError("Repository information missing in event payload")

        gh = Github(token)
        repo = gh.get_repo(repo_full)
        try:
            # Classic repo projects: PyGithub expects only name and body
            proj = repo.create_project(name=name, body=body or "")
        except GithubException as e:
            logger.exception("Failed to create project %s: %s", name, e)
            raise

        return {"id": proj.id, "name": proj.name, "url": proj.html_url}

    # --- Projects v2 (GraphQL) ---
    def create_project_v2(self, title: str, description: Optional[str] = None, owner_login: Optional[str] = None) -> Dict[str, Any]:
        """Create a GitHub Projects v2 board via GraphQL.

        The project will be created under the repository owner (org or user) by default.
        Returns a dict with id, title and url.
        """
        token = self.token
        if not token:
            raise RuntimeError("Missing token in environment; set GITHUB_APP_TOKEN or GITHUB_TOKEN")

        repo_full = self.get_repo_full_name()
        if not repo_full and not owner_login:
            raise RuntimeError("Repository information missing; provide owner_login explicitly")
        owner_login = owner_login or repo_full.split("/")[0]

        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        }
        endpoint = "https://api.github.com/graphql"

        # 1) Resolve owner id (org or user)
        query_owner = (
            "query($login:String!){ organization(login:$login){ id url } user(login:$login){ id url } }"
        )
        r = requests.post(endpoint, headers=headers, json={"query": query_owner, "variables": {"login": owner_login}})
        r.raise_for_status()
        data = r.json()
        org = ((data or {}).get("data") or {}).get("organization")
        user = ((data or {}).get("data") or {}).get("user")
        owner_id = (org or user or {}).get("id")
        if not owner_id:
            raise RuntimeError(f"Could not resolve owner id for {owner_login}")

        # 2) Create ProjectV2
        mutation = (
            "mutation($ownerId:ID!,$title:String!){\n"
            "  createProjectV2(input:{ownerId:$ownerId,title:$title}){\n"
            "    projectV2{ id title url number }\n"
            "  }\n"
            "}"
        )
        variables = {"ownerId": owner_id, "title": title}
        r2 = requests.post(endpoint, headers=headers, json={"query": mutation, "variables": variables})
        r2.raise_for_status()
        d2 = r2.json()
        proj = (((d2 or {}).get("data") or {}).get("createProjectV2") or {}).get("projectV2")
        if not proj:
            raise RuntimeError(f"GraphQL createProjectV2 returned no project: {d2}")
        # Optionally set short description via update mutation
        if description:
            update_mut = (
                "mutation($projectId:ID!,$shortDescription:String){\n"
                "  updateProjectV2(input:{projectId:$projectId,shortDescription:$shortDescription}){\n"
                "    projectV2{ id title url number }\n"
                "  }\n"
                "}"
            )
            upd_vars = {"projectId": proj["id"], "shortDescription": description}
            r3 = requests.post(endpoint, headers=headers, json={"query": update_mut, "variables": upd_vars})
            r3.raise_for_status()
            d3 = r3.json()
            proj2 = (((d3 or {}).get("data") or {}).get("updateProjectV2") or {}).get("projectV2")
            if proj2:
                proj = proj2
        return {"id": proj["id"], "title": proj.get("title"), "url": proj.get("url"), "number": proj.get("number")}
