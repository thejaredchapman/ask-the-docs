#!/usr/bin/env python3
"""
Ask the Docs — FastMCP server.

Exposes three tools so any MCP client (Claude Code, Cursor, etc.)
can query indexed documentation without opening the web UI.

Register in .mcp.json (project) or ~/.claude/mcp.json (global):

{
  "mcpServers": {
    "ask-the-docs": {
      "command": "python3",
      "args": ["/path/to/ask-the-docs/mcp_server.py"],
      "env": {
        "ANTHROPIC_API_KEY": "...",
        "OPENAI_API_KEY": "..."
      }
    }
  }
}

Tools:
  ask_docs(query, repo?)   → full answer with compliance gate applied
  list_repos()             → list of indexed repo names
  search_docs(query, ...)  → raw chunks, no generation
"""

import json
import anthropic
from fastmcp import FastMCP

from src.config import Config
from src.retriever import Retriever
from src.router import Router
from src.compliance import ComplianceGate
from src.prompts import build_prompt

config    = Config()
retriever = Retriever(config)
router    = Router(config) if config.agent_enabled else None
gate      = ComplianceGate(config)

mcp = FastMCP("ask-the-docs")


@mcp.tool()
def ask_docs(query: str, repo: str = "") -> str:
    """
    Ask a question about the indexed documentation.
    Returns a grounded answer with source citations.
    Set repo to filter to a specific repository (empty = all repos).
    """
    repo_filter = repo.strip() or None
    chunks = retriever.retrieve(query, repo=repo_filter, k=config.top_k)

    if not chunks:
        return "No relevant documentation found. Check that the index is built (run ingest.py) and that your query matches the indexed content."

    route = "direct"
    if router:
        try:
            route = router.classify(query, chunks)
        except Exception:
            route = "direct"

    messages = build_prompt(query, chunks, route)
    client   = anthropic.Anthropic(api_key=config.anthropic_api_key)

    message = client.messages.create(
        model=config.model,
        max_tokens=2048,
        messages=messages,
    )
    response_text = message.content[0].text

    allowed, result = gate.check(response_text, query)

    # Append source citations
    sources = "\n\n---\n**Sources:**\n" + "\n".join(
        f"- `{c.get('repo', '')}/{c.get('source', '')}` (score: {c.get('score', 0):.3f})"
        for c in chunks[:3]
    )

    return result + sources


@mcp.tool()
def list_repos() -> list:
    """List all indexed documentation repositories."""
    return retriever.list_repos()


@mcp.tool()
def search_docs(query: str, repo: str = "", k: int = 5) -> str:
    """
    Search documentation and return raw chunks without generating a response.
    Useful for browsing context before asking a more specific question.
    """
    repo_filter = repo.strip() or None
    chunks = retriever.retrieve(query, repo=repo_filter, k=k)

    if not chunks:
        return "No results found."

    parts = []
    for i, chunk in enumerate(chunks, 1):
        source = chunk.get("source", "unknown")
        repo_name = chunk.get("repo", "")
        score = chunk.get("score", 0)
        header = f"[{i}] {repo_name}/{source} (score: {score:.3f})"
        parts.append(f"{header}\n{chunk['text']}")

    return "\n\n---\n\n".join(parts)


if __name__ == "__main__":
    mcp.run()
