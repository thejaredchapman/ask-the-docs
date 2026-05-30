"""
Prompt templates — one per routing category.

Each prompt gets: query, formatted context, and an optional cross-repo flag.
The templates are intentionally lean — no role-playing, no unnecessary preamble.
"""

SYSTEM = """\
You are a developer documentation assistant. Answer questions using only the \
provided documentation context. If the context does not contain enough \
information to answer confidently, say so — do not invent details.

Rules:
- Cite the source file when referencing specific behavior
- Prefer code examples from the docs over abstract explanations
- If the answer involves security or data handling, include relevant caveats
- Keep answers concise and actionable"""

DIRECT = """\
Documentation context:
{context}

Question: {query}"""

SAFETY = """\
Documentation context:
{context}

Question: {query}

This question touches on security or compliance-sensitive topics. \
In your answer:
- Flag any patterns in the docs that have known security implications
- Note if the documented approach requires additional safeguards
- Do not recommend practices that bypass documented security controls"""

CROSS_REPO = """\
Documentation context (spans multiple repositories):
{context}

Question: {query}

This question requires context from multiple codebases. In your answer:
- Note which repo each piece of information comes from
- Highlight any inconsistencies or differences between repos
- Identify integration points or dependencies between services"""

SAFETY_CROSS_REPO = """\
Documentation context (spans multiple repositories):
{context}

Question: {query}

This question spans multiple codebases AND involves security or compliance considerations. \
In your answer:
- Note which repo each piece of information comes from
- Flag security-relevant differences between repos (e.g., different auth patterns)
- Highlight cross-service data flows that may have compliance implications
- Do not recommend practices that bypass documented security controls"""

ROUTE_PROMPTS = {
    "direct":           DIRECT,
    "safety":           SAFETY,
    "cross-repo":       CROSS_REPO,
    "safety+cross-repo": SAFETY_CROSS_REPO,
}


def format_context(chunks: list[dict]) -> str:
    parts = []
    for i, chunk in enumerate(chunks, 1):
        source = chunk.get("source", "unknown")
        repo = chunk.get("repo", "")
        header = f"[{i}] {repo}/{source}" if repo else f"[{i}] {source}"
        parts.append(f"{header}\n{chunk['text']}")
    return "\n\n---\n\n".join(parts)


def build_prompt(query: str, chunks: list[dict], route: str) -> list[dict]:
    """Return Anthropic messages list for the given route."""
    context = format_context(chunks)
    template = ROUTE_PROMPTS.get(route, DIRECT)
    user_content = template.format(context=context, query=query)
    return [
        {"role": "user", "content": f"{SYSTEM}\n\n{user_content}"}
    ]
