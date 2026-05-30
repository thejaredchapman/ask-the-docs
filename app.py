"""
Ask the Docs — Flask app with SSE streaming.

Routes:
  GET  /          → main UI
  GET  /repos     → list indexed repos (JSON)
  POST /ask       → SSE stream of answer
  POST /reload    → hot-reload index (for scheduled re-indexing)
  GET  /health    → liveness check
"""

import json
import os
import sys
import anthropic

from flask import Flask, render_template, request, Response, jsonify, stream_with_context

from src.config import Config
from src.retriever import Retriever
from src.router import Router
from src.compliance import ComplianceGate
from src.prompts import build_prompt

config   = Config()
retriever = Retriever(config)
router   = Router(config) if config.agent_enabled else None
gate     = ComplianceGate(config)

app = Flask(__name__)
app.secret_key = config.flask_secret


@app.route("/")
def index():
    return render_template("index.html", agent_enabled=config.agent_enabled)


@app.route("/repos")
def list_repos():
    return jsonify(retriever.list_repos())


@app.route("/health")
def health():
    return jsonify({"status": "ok", "chunks": retriever._index.ntotal if retriever._index else 0})


@app.route("/reload", methods=["POST"])
def reload_index():
    retriever.reload()
    gate.reload()
    return jsonify({"status": "reloaded"})


@app.route("/ask", methods=["POST"])
def ask():
    data  = request.get_json(silent=True) or {}
    query = data.get("query", "").strip()
    repo  = data.get("repo") or None  # None = search all repos

    if not query:
        return jsonify({"error": "query is required"}), 400

    def generate():
        # 1. Retrieve
        chunks = retriever.retrieve(query, repo=repo, k=config.top_k)
        if not chunks:
            yield f"data: {json.dumps({'type': 'error', 'data': 'No relevant documentation found for this query.'})}\n\n"
            return

        # 2. Route
        route = "direct"
        if router:
            try:
                route = router.classify(query, chunks)
            except Exception:
                route = "direct"

        yield f"data: {json.dumps({'type': 'route', 'data': route})}\n\n"

        # 3. Build prompt + stream
        messages = build_prompt(query, chunks, route)
        client   = anthropic.Anthropic(api_key=config.anthropic_api_key)
        full_tokens: list[str] = []

        try:
            with client.messages.stream(
                model=config.model,
                max_tokens=2048,
                messages=messages,
            ) as stream:
                for text in stream.text_stream:
                    full_tokens.append(text)
                    yield f"data: {json.dumps({'type': 'token', 'data': text})}\n\n"
        except anthropic.AuthenticationError:
            yield f"data: {json.dumps({'type': 'error', 'data': 'Invalid ANTHROPIC_API_KEY.'})}\n\n"
            return
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'data': str(e)})}\n\n"
            return

        # 4. Compliance gate on complete response
        complete = "".join(full_tokens)
        allowed, result = gate.check(complete, query)

        if not allowed:
            # Signal frontend to replace streamed content with block message
            yield f"data: {json.dumps({'type': 'blocked', 'data': result})}\n\n"
        elif result != complete:
            # Warning prepended — signal frontend to prepend it
            warning = result[: result.index("\n\n---\n\n") + 7]
            yield f"data: {json.dumps({'type': 'warning', 'data': warning})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'route': route})}\n\n"
        else:
            # Emit source citations
            sources = [
                {"source": c.get("source", ""), "repo": c.get("repo", ""), "score": round(c.get("score", 0), 3)}
                for c in chunks[:3]
            ]
            yield f"data: {json.dumps({'type': 'done', 'route': route, 'sources': sources})}\n\n"

    return Response(
        stream_with_context(generate()),
        content_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Access-Control-Allow-Origin": "*",
        },
    )


if __name__ == "__main__":
    if not retriever._index:
        print("Warning: No index found. Run ingest.py first.")
    app.run(host="0.0.0.0", port=config.port, debug=config.debug)
