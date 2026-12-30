"""Generate 6 sample single-post tweets from live HN, GitHub, and RSS feeds into tests/sample_tweets_output.md."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from social_media_agent.core.config import load_persona
from social_media_agent.mcp_servers.trends_mcp import (
    fetch_github_trending,
    fetch_hackernews_top,
    fetch_rss_feeds,
)
from social_media_agent.workflows.activities import draft_post_activity


async def main() -> None:
    load_dotenv()
    persona = load_persona()

    hn_items, gh_items, rss_items = await asyncio.gather(
        fetch_hackernews_top(limit=2, min_score=80),
        fetch_github_trending(language="python", limit=2),
        fetch_rss_feeds(persona.sources.get("rss_feeds", []), limit_per_feed=1),
    )

    candidates: list[dict[str, Any]] = []
    for item in [*hn_items[:2], *gh_items[:2], *rss_items[:3]]:
        candidates.append(item)

    lines: list[str] = [
        "# Sample Generated Tweets (Live Dry Run)",
        "",
        f"Generated at: `{datetime.now(UTC).isoformat()}`",
        "",
    ]

    topics: list[dict[str, Any]] = []
    for idx, item in enumerate(candidates[:7], start=1):
        topics.append(
            {
                "topic_id": f"sample-{idx}",
                "title": item.get("title", "Untitled"),
                "summary": item.get("summary") or item.get("title", ""),
                "source_name": item.get("source", "web"),
                "source_url": item.get("url", ""),
                "angle": "Explain why this matters to a curious non-tech friend in simple terms.",
            }
        )

    drafts = await asyncio.gather(
        *[
            draft_post_activity({"run_id": f"sample-tweet-{idx}", "topic": topic})
            for idx, topic in enumerate(topics, start=1)
        ]
    )

    for idx, (topic, draft) in enumerate(zip(topics, drafts, strict=True), start=1):
        post_text = draft["tweets"][0]
        lines.extend(
            [
                f"## {idx}. {topic['title']}",
                f"- **Source:** {topic['source_name']} ({topic['source_url']})",
                f"- **Characters:** {len(post_text)}",
                "",
                "```text",
                post_text,
                "```",
                "",
            ]
        )

    out_path = Path("tests/sample_tweets_output.md")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {min(len(candidates), 7)} sample tweets to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
