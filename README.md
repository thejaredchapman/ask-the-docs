# Ask the Docs

Production-grade RAG system that lets your team query internal developer documentation using natural language. Built for engineering orgs with real compliance requirements.

```
┌─────────────────────────────────────────────────────────────┐
│  User asks a question                                        │
│       ↓                                                      │
│  Embedding cache (0.95 threshold) → FAISS retrieval          │
│       ↓                                                      │
│  Sub-agent router: direct | safety | cross-repo | both       │
│       ↓                                                      │
│  LLM generates answer (streamed via SSE)                     │
│       ↓                                                      │
│  Compliance gate: check → block | warn | pass                │
│       ↓                                                      │
│  Answer displayed with source citations                       │
└─────────────────────────────────────────────────────────────┘
```

## Features

- **FAISS vector search** — 800-char / 150-overlap chunking, `text-embedding-3-small`, L2-normalized, inner product similarity
- **Embedding cache** — repeat or near-duplicate queries (≥0.95 cosine similarity) skip FAISS and return instantly
- **Sub-agent router** — LLM classifier routes each query to a specialized prompt (`direct | safety | cross-repo | safety+cross-repo`); feature-flagged via `AGENT_ENABLED`
- **Compliance gate** — configurable policy rules (`policies/default.yaml`) block or warn on credential exposure, SQL injection risk, PII handling, and more
- **SSE streaming** — token-by-token streaming with DOMPurify markdown sanitization in the browser
- **FastMCP server** — `ask_docs`, `list_repos`, `search_docs` tools for Claude Code, Cursor, or any MCP client
- **Discourse bot** — auto-replies to unanswered forum topics with cited answers
- **Docker-ready** — single `docker-compose up` to run

## Quickstart

```bash
git clone https://github.com/thejaredchapman/ask-the-docs
cd ask-the-docs
pip install -r requirements.txt
cp .env.example .env
# edit .env with your ANTHROPIC_API_KEY and OPENAI_API_KEY
```

**1. Index your docs**

```bash
python ingest.py --docs-dir ./docs/sample --repo sample
```

**2. Start the app**

```bash
python app.py
# open http://localhost:5000
```

**3. (Optional) Register as an MCP tool**

Add to `~/.claude/mcp.json`:

```json
{
  "mcpServers": {
    "ask-the-docs": {
      "command": "python3",
      "args": ["/absolute/path/to/ask-the-docs/mcp_server.py"],
      "env": {
        "ANTHROPIC_API_KEY": "...",
        "OPENAI_API_KEY": "..."
      }
    }
  }
}
```

Then in Claude Code: `ask_docs("how does authentication work?")`

## Indexing your docs

```bash
# Index a single repo
python ingest.py --docs-dir /path/to/your/docs --repo my-service

# Index multiple repos (run for each)
python ingest.py --docs-dir /path/to/service-a --repo service-a --append
python ingest.py --docs-dir /path/to/service-b --repo service-b --append

# Supported file types: .md, .mdx, .rst, .txt, .py
```

## Compliance policies

Edit `policies/default.yaml` to add or remove policies. Defaults include:

| Policy | Action |
|--------|--------|
| Hardcoded passwords | Block |
| Hardcoded API keys | Block |
| SQL string concatenation | Warn |
| `eval()` with user input | Warn |
| PII field handling | Warn |

## Architecture

```
ask-the-docs/
├── ingest.py          CLI: chunk → embed → FAISS
├── app.py             Flask app (SSE streaming)
├── mcp_server.py      FastMCP server (3 tools)
├── discourse_bot.py   Discourse auto-reply bot
├── src/
│   ├── config.py      Config from env vars
│   ├── retriever.py   FAISS + embedding cache
│   ├── router.py      Sub-agent LLM classifier
│   ├── compliance.py  Policy gate
│   └── prompts.py     Prompt templates per route
├── policies/
│   └── default.yaml   Configurable compliance rules
├── templates/
│   └── index.html     Flask UI (DOMPurify + marked.js)
└── docs/
    └── sample/        Sample docs to try immediately
```

## Environment variables

See `.env.example` for the full list. Minimum required:

```
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
```

## Docker

```bash
cp .env.example .env  # fill in your keys
docker-compose up
```

## Built by

[Jared Chapman](https://thejaredchapman.com) — originally built for a 300-engineer enterprise org. This is the sanitized, open-source version.
