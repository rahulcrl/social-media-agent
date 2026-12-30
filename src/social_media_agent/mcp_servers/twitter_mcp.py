"""MCP Server for publishing to X / Twitter (API v2 via tweepy, with DRY_RUN support)."""

import uuid
from typing import Any

import structlog
import tweepy
from mcp.server.mcpserver import MCPServer

from social_media_agent.core.config import get_settings, load_persona

logger = structlog.get_logger(__name__)
mcp = MCPServer("twitter-mcp")


def _get_twitter_client() -> tweepy.Client:
    settings = get_settings()
    if not all(
        [
            settings.x_api_key,
            settings.x_api_secret,
            settings.x_access_token,
            settings.x_access_token_secret,
        ]
    ):
        raise ValueError("Missing X/Twitter OAuth 1.0a credentials in environment.")
    return tweepy.Client(
        consumer_key=settings.x_api_key,
        consumer_secret=settings.x_api_secret,
        access_token=settings.x_access_token,
        access_token_secret=settings.x_access_token_secret,
        bearer_token=settings.x_bearer_token or None,
    )


@mcp.tool()
def publish_tweet(text: str, reply_to_id: str | None = None) -> dict[str, Any]:
    """Publish a single tweet to X/Twitter (or simulate if DRY_RUN=true)."""
    x_rules = load_persona().platforms.get("x_twitter")
    max_chars = x_rules.max_chars if x_rules else 280
    cleaned = text.strip()
    if not cleaned or len(cleaned) > max_chars:
        raise ValueError(f"Tweet must be 1..{max_chars} characters (got {len(cleaned)}).")

    settings = get_settings()
    if settings.dry_run:
        sim_id = f"dryrun_{uuid.uuid4().hex[:10]}"
        logger.info("dry_run_tweet", tweet_id=sim_id, reply_to_id=reply_to_id, text=cleaned)
        return {"dry_run": True, "tweet_id": sim_id, "text": cleaned}

    client = _get_twitter_client()
    response = client.create_tweet(text=cleaned, in_reply_to_tweet_id=reply_to_id)
    tweet_id = str(response.data["id"])
    logger.info("published_tweet", tweet_id=tweet_id, reply_to_id=reply_to_id)
    return {"dry_run": False, "tweet_id": tweet_id, "text": cleaned}


@mcp.tool()
def publish_thread(tweets: list[str]) -> dict[str, Any]:
    """Publish a multi-tweet thread sequentially to X/Twitter."""
    if not tweets:
        raise ValueError("Thread must contain at least one tweet.")

    published_ids: list[str] = []
    parent_id: str | None = None
    dry_run = get_settings().dry_run

    for tweet_text in tweets:
        res = publish_tweet(text=tweet_text, reply_to_id=parent_id)
        parent_id = res["tweet_id"]
        published_ids.append(parent_id)

    return {"dry_run": dry_run, "tweet_ids": published_ids, "count": len(published_ids)}


if __name__ == "__main__":
    mcp.run()
