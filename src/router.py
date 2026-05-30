"""
Sub-agent router — LLM classifier that picks the right prompt strategy.

Routes:
  direct          — straightforward question, single topic, no policy concern
  safety          — touches sensitive content, credentials, or compliance-adjacent topics
  cross-repo      — spans multiple repos or needs broad context
  safety+cross-repo — both

Gated by AGENT_ENABLED env var. When disabled, all queries use the direct route.
"""

import anthropic
from .config import Config

ROUTES = ("direct", "safety", "cross-repo", "safety+cross-repo")

CLASSIFY_PROMPT = """\
Classify the following developer question into exactly one routing category.

Categories:
- direct: Straightforward question about a specific feature, API, or concept. \
Single repo context is sufficient. No security or compliance concerns.
- safety: Involves credentials, authentication secrets, PII handling, security \
configurations, data classification, or any topic with compliance implications.
- cross-repo: The question spans multiple repos, services, or codebases. \
Requires broad context to answer well.
- safety+cross-repo: Both cross-repo context AND safety/compliance concerns.

Question: {query}

Respond with only the category label. No explanation."""


class Router:
    def __init__(self, config: Config):
        self.config = config
        self._client = anthropic.Anthropic(api_key=config.anthropic_api_key)

    def classify(self, query: str, chunks: list[dict]) -> str:
        """Classify query into a routing category. Falls back to 'direct' on error."""
        # Hint the classifier with repo diversity from retrieved chunks
        repos = list({c.get("repo", "") for c in chunks if c.get("repo")})
        multi_repo = len(repos) > 1

        prompt = CLASSIFY_PROMPT.format(query=query)
        if multi_repo:
            prompt += f"\n\nNote: retrieved context spans {len(repos)} repos: {', '.join(repos[:4])}"

        try:
            message = self._client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=16,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = message.content[0].text.strip().lower().replace(" ", "")
            # Normalize response to a known route
            for route in ROUTES:
                if route.replace("+", "").replace("-", "") in raw.replace("+", "").replace("-", ""):
                    if "safety" in raw and "cross" in raw:
                        return "safety+cross-repo"
                    return route
        except Exception:
            pass

        return "cross-repo" if multi_repo else "direct"
