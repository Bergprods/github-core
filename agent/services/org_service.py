"""OrgService: helpers to interact with organization-level projects.

Provides methods to list Projects (classic via REST) and Projects v2 (via GraphQL).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
import logging
import os
import requests

from .agent_service import AgentService
from github import Github, GithubException

logger = logging.getLogger(__name__)


class OrgService(AgentService):
    """Service for organization-level operations (projects, teams, etc.)."""

    def __init__(self, event: Optional[Dict[str, Any]] = None, token_env: Optional[str] = None):
        super().__init__(event=event, token_env=token_env)

    def get_org_login(self, org_login: Optional[str]) -> str:
        if org_login:
            return org_login
        repo_full = self.get_repo_full_name()
        if not repo_full:
            raise RuntimeError("Organization/login not provided and repository information missing")
        return repo_full.split("/")[0]

    def get_org_projects(self, org_login: Optional[str] = None, v2: bool = True) -> List[Dict[str, Any]]:
        """Return a list of projects for the organization.

        If v2 is True the Projects v2 GraphQL API is used. Otherwise the classic
        projects are returned via PyGithub REST API. Each project is represented
        as a dict with keys commonly: id, name/title, url, number (when available).
        """
        token = self.token
        if not token:
            raise RuntimeError("Missing token in environment; set GITHUB_APP_TOKEN or GITHUB_TOKEN")

        owner = self.get_org_login(org_login)

        if not v2:
            # Classic projects via PyGithub
            gh = Github(token)
            try:
                org = gh.get_organization(owner)
            except GithubException:
                logger.exception("Failed to fetch organization %s via PyGithub", owner)
                raise

            out: List[Dict[str, Any]] = []
            for p in org.get_projects():
                out.append({"id": p.id, "name": p.name, "url": p.html_url})
            return out

        # Projects v2 via GraphQL with pagination
        endpoint = "https://api.github.com/graphql"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        }

        query = (
            "query($login:String!,$after:String){"
            " organization(login:$login){"
            "   projectsV2(first:100, after:$after){"
            "     nodes{ id title url number }"
            "     pageInfo{ hasNextPage endCursor }"
            "   }"
            " }"
            "}"
        )

        projects: List[Dict[str, Any]] = []
        after = None
        while True:
            variables = {"login": owner, "after": after}
            r = requests.post(endpoint, headers=headers, json={"query": query, "variables": variables})
            r.raise_for_status()
            data = r.json()

            org = ((data or {}).get("data") or {}).get("organization")
            if not org:
                raise RuntimeError(f"Could not resolve organization {owner}: {data}")

            pv2 = (org or {}).get("projectsV2") or {}
            nodes = pv2.get("nodes") or []
            for n in nodes:
                projects.append({"id": n.get("id"), "title": n.get("title"), "url": n.get("url"), "number": n.get("number")})

            page_info = pv2.get("pageInfo") or {}
            if page_info.get("hasNextPage"):
                after = page_info.get("endCursor")
            else:
                break

        return projects
