"""MCP Server for discovering trending developer & AI topics (HN, GitHub, RSS)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import feedparser
import httpx
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("trends-mcp")


@mcp.tool()
async def fetch_hackernews_top(limit: int = 10, min_score: int = 80) -> list[dict[str, Any]]:
    """Fetch top Hacker News stories filtered by minimum score."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get("https://hacker-news.firebaseio.com/v0/topstories.json")
        resp.raise_for_status()
        story_ids = resp.json()[: limit * 3]

        async def _fetch_item(sid: int) -> dict[str, Any] | None:
            try:
                r = await client.get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json")
                if r.status_code != 200:
                    return None
                return r.json() or None
            except Exception:
                return None

        items = await asyncio.gather(*[_fetch_item(sid) for sid in story_ids])

    stories: list[dict[str, Any]] = []
    for sid, item in zip(story_ids, items, strict=False):
        if len(stories) >= limit:
            break
        if not item:
            continue
        score = item.get("score", 0)
        if score < min_score or not item.get("title"):
            continue
        stories.append(
            {
                "title": item["title"],
                "url": item.get("url") or f"https://news.ycombinator.com/item?id={sid}",
                "score": score,
                "source": "hackernews",
            }
        )
    return stories


@mcp.tool()
async def fetch_github_trending(language: str = "python", limit: int = 8) -> list[dict[str, Any]]:
    """Fetch fast-growing GitHub repositories created in the last 14 days."""
    since_date = (datetime.now(UTC) - timedelta(days=14)).strftime("%Y-%m-%d")
    query = f"language:{language} created:>{since_date}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://api.github.com/search/repositories",
            params={"q": query, "sort": "stars", "order": "desc", "per_page": limit},
            headers={"Accept": "application/vnd.github+json"},
        )
        resp.raise_for_status()
        items = resp.json().get("items", [])
    return [
        {
            "title": f"{repo['full_name']}: {repo.get('description') or ''}".strip(": "),
            "url": repo["html_url"],
            "stars": repo.get("stargazers_count", 0),
            "source": f"github:{language}",
        }
        for repo in items
    ]


@mcp.tool()
async def fetch_rss_feeds(feed_urls: list[str], limit_per_feed: int = 5) -> list[dict[str, Any]]:
    """Fetch recent entries from a list of RSS/Atom feed URLs."""
    entries: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        for url in feed_urls:
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                parsed = feedparser.parse(resp.text)
                for entry in parsed.entries[:limit_per_feed]:
                    entries.append(
                        {
                            "title": entry.get("title", "").strip(),
                            "url": entry.get("link", url),
                            "summary": (entry.get("summary", "") or "")[:300],
                            "source": f"rss:{parsed.feed.get('title', url)}",
                        }
                    )
            except Exception:
                continue
    return entries


if __name__ == "__main__":
    mcp.run()
