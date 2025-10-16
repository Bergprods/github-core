"""Base class for agent services.

This module provides a lightweight base class that other services (branch, github,
slugify, etc.) can inherit from. It standardizes access to the event payload,
the configured token, logging and common helpers.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class AgentService:
    """Base class for all agent services.

    Subclasses should implement the `run` method. The base class exposes:
    - self.event: the GitHub event payload (dict)
    - self.token: token read from environment (GITHUB_APP_TOKEN or GITHUB_TOKEN)
    - helper methods for safe reads
    """

    def __init__(self, event: Optional[Dict[str, Any]] = None, token_env: str | None = None):
        self.event: Dict[str, Any] = event or {}
        # Prefer explicit env name, fall back to common vars
        if token_env:
            self.token = os.getenv(token_env)
        else:
            self.token = os.getenv("GITHUB_APP_TOKEN") or os.getenv("GITHUB_TOKEN")

        # configure a logger for subclasses
        self.logger = logger

    def get_event(self) -> Dict[str, Any]:
        """Return the event payload (guaranteed dict)."""
        return self.event

    def get_repo_full_name(self) -> Optional[str]:
        repo = self.event.get("repository") or {}
        # Fall back to environment variable provided by GitHub Actions
        return repo.get("full_name") or os.getenv("GITHUB_REPOSITORY")

    def run(self) -> Any:
        """Execute the service.

        Subclasses must override this method and perform their work. The base
        implementation raises NotImplementedError to make the contract explicit.
        """
        raise NotImplementedError()
