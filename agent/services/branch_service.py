"""BranchService: service that determines branch name and creates branch/PR via GitHub.

Implements logic previously in BranchAgent but as a testable service derived from AgentService.
"""

from __future__ import annotations

from typing import Any, Dict, Optional
import logging
import os
import re

from ..services.agent_service import AgentService
from github import Github, GithubException

logger = logging.getLogger(__name__)


def _slugify(text: str) -> str:
    s = (text or "").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = s.strip("-")
    if len(s) > 60:
        s = s[:60].rstrip("-")
    if not s:
        return "task"
    return f"task/{s}"


class BranchService(AgentService):
    def __init__(self, event: Optional[Dict[str, Any]] = None, token_env: Optional[str] = None):
        super().__init__(event=event, token_env=token_env)

    def _determine_branch_name(self) -> Optional[str]:
        # Orchestrate multiple strategies in order of preference
        # 1) issue (title/body/number)
        name = self._from_issue()
        if name:
            return name

        # 2) explicit label override
        name = self._from_label()
        if name:
            return name

        # 3) workflow inputs
        name = self._from_inputs()
        if name:
            return name

        # 4) environment override
        name = self._from_env()
        return name

    def _from_label(self) -> Optional[str]:
        """Return branch name if label is of form 'create-branch:<name>'"""
        label = self.event.get("label")
        if isinstance(label, dict):
            name = label.get("name")
            if isinstance(name, str) and name.startswith("create-branch:"):
                return name.split(":", 1)[1].strip()
        return None

    def _from_issue(self) -> Optional[str]:
        """Derive branch name from issue title, body or number (preferred).

        Returns slugified branch like 'task/...' or 'issue/<num>' if present.
        """
        issue = self.event.get("issue")
        if not isinstance(issue, dict):
            return None
        title = issue.get("title") or ""
        body = issue.get("body") or ""
        if isinstance(title, str) and title.strip():
            return _slugify(title)
        if isinstance(body, str) and body.strip():
            first = body.strip().splitlines()[0]
            if first:
                return _slugify(first)
        num = issue.get("number")
        if num:
            return f"issue/{num}"
        return None

    def _from_inputs(self) -> Optional[str]:
        """Read branch name from workflow_dispatch inputs if provided."""
        inputs = self.event.get("inputs") or self.event.get("workflow_dispatch", {}).get("inputs")
        if isinstance(inputs, dict):
            name = inputs.get("branch_name") or inputs.get("branch")
            if name:
                return str(name).strip()
        return None

    def _from_env(self) -> Optional[str]:
        """Read branch name from BRANCH_NAME environment variable."""
        env_name = os.getenv("BRANCH_NAME")
        if env_name:
            return env_name.strip()
        return None

    def create_branch_and_pr(self, branch_name: str) -> str:
        token = self.token
        if not token:
            raise RuntimeError("Missing token in environment; set GITHUB_APP_TOKEN or GITHUB_TOKEN")

        repo_full = self.get_repo_full_name()
        if not repo_full:
            raise RuntimeError("Repository information missing in event payload")

        # get repo and default branch sha
        repo, default_branch, sha = self._get_repo_and_sha(repo_full, token)

        # create ref
        created_msg = self._create_ref(repo, branch_name, sha)
        if created_msg:
            return created_msg

        # open PR
        pr_msg = self._open_pr(repo, branch_name, default_branch)
        return pr_msg

    def _get_repo_and_sha(self, repo_full: str, token: str):
        """Return (repo, default_branch, sha) for the repo identified by repo_full."""
        gh = Github(token)
        repo = gh.get_repo(repo_full)
        default_branch = repo.default_branch
        src_ref = repo.get_git_ref(f"heads/{default_branch}")
        sha = src_ref.object.sha
        return repo, default_branch, sha

    def _create_ref(self, repo, branch_name: str, sha: str) -> Optional[str]:
        """Create a git ref; return message string if creation resulted in an early return (exists)."""
        logger.info("Creating branch: %s (from sha %s)", branch_name, sha)
        try:
            repo.create_git_ref(ref=f"refs/heads/{branch_name}", sha=sha)
        except Exception as e:
            if getattr(e, "status", None) == 422 or "Reference already exists" in str(e):
                return f"Branch '{branch_name}' already exists."
            raise
        return None

    def _open_pr(self, repo, branch_name: str, default_branch: str) -> str:
        pr_title = f"Automated: {branch_name}"
        pr_body = f"This pull request was created automatically by the automation agent for branch {branch_name}."
        try:
            pr = repo.create_pull(title=pr_title, body=pr_body, head=branch_name, base=default_branch)
        except Exception as e:
            if getattr(e, "status", None) == 422 or "A pull request already exists" in str(e):
                return f"Branch '{branch_name}' created from '{default_branch}'. PR already exists."
            return f"Branch '{branch_name}' created from '{default_branch}', but failed to open PR: {e}"

        return f"Branch '{branch_name}' created from '{default_branch}' and PR #{pr.number} opened."

    def run(self) -> str:
        logger.info("BranchService event keys: %s", ",".join(sorted(list(self.event.keys()))))
        branch = self._determine_branch_name()
        if not branch:
            return "No branch name found in event"
        return self.create_branch_and_pr(branch)
