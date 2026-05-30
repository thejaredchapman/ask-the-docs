#!/usr/bin/env python3
"""
Discourse Auto-Reply Bot — watches unanswered topics and posts AI-generated answers.

Requires:
  DISCOURSE_URL        https://discourse.yourdomain.com
  DISCOURSE_API_KEY    Discourse API key (Admin → API)
  DISCOURSE_API_USER   API username (usually "system")
  DISCOURSE_CATEGORY   Category name to watch (leave empty for all)

Run once:
  python discourse_bot.py --run-once

Run on a schedule (add to crontab or use scheduler.py):
  python discourse_bot.py --interval 1800   # poll every 30 minutes
"""

import argparse
import time
import json
import requests
import anthropic
from datetime import datetime, timezone, timedelta

from src.config import Config
from src.retriever import Retriever
from src.compliance import ComplianceGate
from src.prompts import build_prompt

config    = Config()
retriever = Retriever(config)
gate      = ComplianceGate(config)


# ── Discourse API helpers ─────────────────────────────────────────────────────

class DiscourseClient:
    def __init__(self, url: str, api_key: str, api_user: str):
        self.base = url.rstrip("/")
        self.headers = {
            "Api-Key": api_key,
            "Api-Username": api_user,
            "Content-Type": "application/json",
        }

    def get_latest_topics(self, category_slug: str = "") -> list[dict]:
        path = f"/c/{category_slug}.json" if category_slug else "/latest.json"
        r = requests.get(f"{self.base}{path}", headers=self.headers, timeout=10)
        r.raise_for_status()
        return r.json().get("topic_list", {}).get("topics", [])

    def get_topic(self, topic_id: int) -> dict:
        r = requests.get(f"{self.base}/t/{topic_id}.json", headers=self.headers, timeout=10)
        r.raise_for_status()
        return r.json()

    def post_reply(self, topic_id: int, content: str) -> dict:
        payload = {"topic_id": topic_id, "raw": content}
        r = requests.post(f"{self.base}/posts.json", headers=self.headers, json=payload, timeout=10)
        r.raise_for_status()
        return r.json()

    def already_replied(self, topic: dict, bot_user: str) -> bool:
        """Check if bot has already replied to a topic."""
        participants = topic.get("details", {}).get("participants", [])
        return any(p.get("username") == bot_user for p in participants)


# ── Answer generation ─────────────────────────────────────────────────────────

def generate_answer(question: str) -> tuple[bool, str]:
    """
    Returns (should_post, answer_text).
    should_post=False if no relevant context found or compliance blocks.
    """
    chunks = retriever.retrieve(question, k=5)
    if not chunks:
        return False, ""

    messages = build_prompt(question, chunks, "direct")
    client = anthropic.Anthropic(api_key=config.anthropic_api_key)

    message = client.messages.create(
        model=config.model,
        max_tokens=1024,
        messages=messages,
    )
    response_text = message.content[0].text
    allowed, result = gate.check(response_text, question)

    if not allowed:
        return False, ""

    # Format for Discourse (markdown)
    sources = "\n\n---\n*Sources: " + ", ".join(
        f"`{c.get('repo', '')}/{c.get('source', '')}`" for c in chunks[:3]
    ) + "*"

    footer = "\n\n---\n*This answer was generated from indexed documentation. Verify before acting on it.*"

    return True, result + sources + footer


# ── Main loop ─────────────────────────────────────────────────────────────────

def run_once(client: DiscourseClient, lookback_hours: int = 24) -> int:
    """Check for unanswered topics and reply. Returns number of replies posted."""
    if not all([config.discourse_url, config.discourse_api_key]):
        print("Discourse not configured. Set DISCOURSE_URL and DISCOURSE_API_KEY.")
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    topics = client.get_latest_topics(config.discourse_category)
    replied = 0

    for topic in topics:
        # Skip pinned, closed, or topics with replies
        if topic.get("pinned") or topic.get("closed"):
            continue
        if topic.get("reply_count", 0) > 0:
            continue

        created_str = topic.get("created_at", "")
        try:
            created = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
            if created < cutoff:
                continue
        except ValueError:
            continue

        topic_id = topic["id"]
        try:
            full = client.get_topic(topic_id)
        except Exception as e:
            print(f"  Error fetching topic {topic_id}: {e}")
            continue

        if client.already_replied(full, config.discourse_api_user):
            continue

        # Extract question from first post
        first_post = full.get("post_stream", {}).get("posts", [{}])[0]
        question = first_post.get("cooked", "")  # HTML — strip tags for LLM
        question = question.replace("<p>", "\n").replace("</p>", "")
        # Basic tag strip
        import re
        question = re.sub(r"<[^>]+>", "", question).strip()

        if not question or len(question) < 20:
            continue

        print(f"  Answering topic {topic_id}: {topic.get('title', '')[:60]}")
        should_post, answer = generate_answer(question)

        if should_post:
            try:
                client.post_reply(topic_id, answer)
                print(f"    ✓ Replied to topic {topic_id}")
                replied += 1
                time.sleep(2)  # be polite to the API
            except Exception as e:
                print(f"    ✗ Failed to post reply: {e}")

    return replied


def main():
    parser = argparse.ArgumentParser(description="Discourse auto-reply bot")
    parser.add_argument("--run-once", action="store_true", help="Run once and exit")
    parser.add_argument("--interval", type=int, default=1800, help="Poll interval in seconds (default: 1800)")
    parser.add_argument("--lookback", type=int, default=24, help="Hours to look back for unanswered topics")
    args = parser.parse_args()

    discourse = DiscourseClient(
        url=config.discourse_url,
        api_key=config.discourse_api_key,
        api_user=config.discourse_api_user,
    )

    if args.run_once:
        n = run_once(discourse, lookback_hours=args.lookback)
        print(f"Done. Posted {n} replies.")
        return

    print(f"Discourse bot running. Polling every {args.interval}s.")
    while True:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Checking for unanswered topics...")
        try:
            n = run_once(discourse, lookback_hours=args.lookback)
            if n:
                print(f"  Posted {n} replies.")
        except Exception as e:
            print(f"  Error: {e}")
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
