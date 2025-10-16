"""IssueService: create GitHub issues using the AgentService base.

This service provides a small wrapper around PyGithub to create issues in the
current repository. It is intentionally small — the exact rules for when and
how issues are created will be implemented later. For now it exposes a
convenient create_issue(title, description, tags) method.
"""

from __future__ import annotations

from typing import Iterable, Optional, Dict, Any
import logging
import re

from ..services.agent_service import AgentService
from github import Github, GithubException
import requests

logger = logging.getLogger(__name__)


class IssueService(AgentService):
    """Service to create and manage GitHub issues for the current repo/event."""

    def __init__(self, event: Optional[Dict[str, Any]] = None, token_env: Optional[str] = None):
        super().__init__(event=event, token_env=token_env)

    def create_issue(self, title: str, description: Optional[str] = None, tags: Optional[Iterable[str]] = None) -> Dict[str, Any]:
        token = self.token
        if not token:
            raise RuntimeError("Missing token in environment; set GITHUB_APP_TOKEN or GITHUB_TOKEN")

        repo_full = self.get_repo_full_name()
        if not repo_full:
            raise RuntimeError("Repository information missing in event payload")

        gh = Github(token)
        repo = gh.get_repo(repo_full)

        try:
            issue = repo.create_issue(title=title, body=description or "", labels=list(tags) if tags else None)
        except GithubException as e:
            logger.exception("Failed to create issue: %s", e)
            raise

        return {"number": issue.number, "url": issue.html_url, "title": issue.title}

    def get_issue(self, number: int) -> Dict[str, Any]:
        token = self.token
        if not token:
            raise RuntimeError("Missing token in environment; set GITHUB_APP_TOKEN or GITHUB_TOKEN")

        repo_full = self.get_repo_full_name()
        if not repo_full:
            raise RuntimeError("Repository information missing in event payload")

        gh = Github(token)
        repo = gh.get_repo(repo_full)
        issue = repo.get_issue(number)
        return {"number": issue.number, "title": issue.title, "body": issue.body, "url": issue.html_url}

    def find_issue_by_branch(self, branch_name: str) -> Optional[Dict[str, Any]]:
        """Find an issue whose body contains the branch mapping 'Branch: <branch_name>'."""
        token = self.token
        if not token:
            raise RuntimeError("Missing token in environment; set GITHUB_APP_TOKEN or GITHUB_TOKEN")

        repo_full = self.get_repo_full_name()
        if not repo_full:
            raise RuntimeError("Repository information missing in event payload")

        gh = Github(token)
        repo = gh.get_repo(repo_full)

        # Simple linear search: ok for small projects; replace with search API if needed
        for issue in repo.get_issues(state="all"):
            body = issue.body or ""
            if f"Branch: {branch_name}" in body:
                return {"number": issue.number, "title": issue.title, "body": issue.body, "url": issue.html_url}
        return None

    def append_to_issue_body(self, issue_number: int, text: str) -> None:
        token = self.token
        if not token:
            raise RuntimeError("Missing token in environment; set GITHUB_APP_TOKEN or GITHUB_TOKEN")

        repo_full = self.get_repo_full_name()
        if not repo_full:
            raise RuntimeError("Repository information missing in event payload")

        gh = Github(token)
        repo = gh.get_repo(repo_full)
        issue = repo.get_issue(issue_number)
        new_body = (issue.body or "") + text
        issue.edit(body=new_body)

    def move_issue_to_project(self, issue_number: int, project: str, column: str) -> Dict[str, Any]:
        """Move an issue to a project/column.

        Behaviour:
        - If a Projects v2 board matching `project` can be resolved via GraphQL,
          the issue will be added to that Project v2 using GraphQL (real placement).
        - Otherwise falls back to a simple label emulation: adds a label
          `project:<project>/<column>` to the issue.

        Note: assigning an item to a specific Projects v2 "column" requires
        updating a single-select field on the project and is not implemented
        here. This method adds the issue to the project; column placement
        may be implemented later.
        """
        token = self.token
        if not token:
            raise RuntimeError("Missing token in environment; set GITHUB_APP_TOKEN or GITHUB_TOKEN")

        repo_full = self.get_repo_full_name()
        if not repo_full:
            raise RuntimeError("Repository information missing in event payload")

        gh = Github(token)
        repo = gh.get_repo(repo_full)
        issue = repo.get_issue(issue_number)

        # Try Projects v2 via GraphQL: find project id by title under owner
        owner = repo_full.split("/")[0]

        try:
            proj_id = None
            # list first 100 projectsV2 under organization and user and match by title or number
            endpoint = "https://api.github.com/graphql"
            headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
            query = (
                "query($login:String!,$after:String){"
                " organization(login:$login){ projectsV2(first:100, after:$after){ nodes{ id title number } pageInfo{ hasNextPage endCursor } } }"
                " user(login:$login){ projectsV2(first:100, after:$after){ nodes{ id title number } pageInfo{ hasNextPage endCursor } } }"
                "}"
            )

            # helper to search nodes
            def _search_nodes(nodes):
                for n in nodes or []:
                    if not n:
                        continue
                    if str(n.get("number")) == str(project) or n.get("title") == project:
                        return n.get("id")
                return None

            # query organization
            variables = {"login": owner, "after": None}
            r = requests.post(endpoint, headers=headers, json={"query": query, "variables": variables})
            r.raise_for_status()
            data = r.json()
            org = ((data or {}).get("data") or {}).get("organization")
            if org:
                nodes = ((org or {}).get("projectsV2") or {}).get("nodes")
                proj_id = _search_nodes(nodes)

            # if not found in org, try user
            if not proj_id:
                user = ((data or {}).get("data") or {}).get("user")
                if user:
                    nodes = ((user or {}).get("projectsV2") or {}).get("nodes")
                    proj_id = _search_nodes(nodes)

            if proj_id:
                # fetch issue node id via GraphQL
                repo_owner, repo_name = repo_full.split("/")
                q_issue = "query($owner:String!,$repo:String!,$number:Int!){ repository(owner:$owner,name:$repo){ issue(number:$number){ id } } }"
                vars_issue = {"owner": repo_owner, "repo": repo_name, "number": int(issue_number)}
                r2 = requests.post(endpoint, headers=headers, json={"query": q_issue, "variables": vars_issue})
                r2.raise_for_status()
                d2 = r2.json()
                issue_node = (((d2 or {}).get("data") or {}).get("repository") or {}).get("issue")
                issue_id = (issue_node or {}).get("id")

                if not issue_id:
                    raise RuntimeError(f"Could not resolve issue node id for {repo_full}#{issue_number}")

                # add item to project v2
                mut = "mutation($projectId:ID!,$contentId:ID!){ addProjectV2ItemById(input:{projectId:$projectId,contentId:$contentId}){ item{ id } } }"
                vars_mut = {"projectId": proj_id, "contentId": issue_id}
                r3 = requests.post(endpoint, headers=headers, json={"query": mut, "variables": vars_mut})
                r3.raise_for_status()
                d3 = r3.json()
                item = (((d3 or {}).get("data") or {}).get("addProjectV2ItemById") or {}).get("item")
                return {"issue": issue_number, "moved_to_project_v2": proj_id, "project_item_id": (item or {}).get("id")}

        except Exception:
            logger.exception("Projects v2 placement failed; falling back to label emulation")

        # Fallback: simple label emulation
        project_label = f"project:{project}/{column}"
        labels = [l.name for l in issue.labels] if issue.labels else []
        if project_label not in labels:
            labels.append(project_label)
        issue.edit(labels=labels)
        return {"issue": issue_number, "moved_to": project_label}

    def run(self) -> Any:
        raise NotImplementedError("IssueService.run not implemented; use methods directly")
