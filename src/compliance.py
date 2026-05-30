"""
Compliance gate — checks generated responses against configurable policy rules.

The gate runs AFTER generation. If a policy is violated:
  - action: block  → the response is withheld and a reason is shown
  - action: warn   → the response is shown with a prepended warning

Policies are loaded from policies/default.yaml (or POLICIES_FILE env var).
Each policy has: name, description, patterns (regex), action, message.
"""

import re
import yaml
from pathlib import Path
from typing import Optional

from .config import Config


class Policy:
    def __init__(self, data: dict):
        self.name: str = data["name"]
        self.description: str = data.get("description", "")
        self.patterns: list[re.Pattern] = [
            re.compile(p, re.IGNORECASE | re.MULTILINE)
            for p in data.get("patterns", [])
        ]
        self.action: str = data.get("action", "warn")  # "block" or "warn"
        self.message: str = data.get("message", f"Policy violation: {self.name}")

    def check(self, text: str) -> Optional[str]:
        """Return violation message if text matches any pattern, else None."""
        for pattern in self.patterns:
            if pattern.search(text):
                return self.message
        return None


class ComplianceGate:
    def __init__(self, config: Config):
        self.config = config
        self._policies: list[Policy] = []
        self._load_policies()

    def _load_policies(self) -> None:
        path = self.config.policies_file
        if not Path(path).exists():
            return
        with open(path) as f:
            data = yaml.safe_load(f)
        for entry in data.get("policies", []):
            try:
                self._policies.append(Policy(entry))
            except Exception:
                pass

    def check(self, response: str, query: str = "") -> tuple[bool, str]:
        """
        Returns (allowed, message).
        allowed=False means the response should be withheld.
        message is the reason (for block) or warning text (for warn).
        """
        blocks = []
        warnings = []

        for policy in self._policies:
            violation = policy.check(response)
            if violation:
                if policy.action == "block":
                    blocks.append(violation)
                else:
                    warnings.append(violation)

        if blocks:
            reason = (
                "**Response withheld by compliance gate.**\n\n"
                + "\n".join(f"- {b}" for b in blocks)
                + "\n\nRefine your question or consult your team's security guidelines."
            )
            return False, reason

        if warnings:
            warning_header = (
                "**Compliance notice:**\n"
                + "\n".join(f"- {w}" for w in warnings)
                + "\n\n---\n\n"
            )
            return True, warning_header + response

        return True, response

    def reload(self) -> None:
        self._policies = []
        self._load_policies()
