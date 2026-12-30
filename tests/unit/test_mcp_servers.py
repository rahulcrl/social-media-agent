"""Unit tests for MCP servers (Twitter dry-run and Admin DB tools)."""

import pytest

from social_media_agent.mcp_servers.twitter_mcp import publish_thread, publish_tweet


def test_publish_tweet_dry_run(monkeypatch):
    monkeypatch.setenv("DRY_RUN", "true")
    from social_media_agent.core.config import get_settings

    get_settings.cache_clear()

    result = publish_tweet("Testing our ADK + A2A + MCP social media agent!")
    assert result["dry_run"] is True
    assert result["tweet_id"].startswith("dryrun_")


def test_publish_tweet_rejects_over_limit(monkeypatch, tmp_path):
    monkeypatch.setenv("PERSONA_PATH", str(tmp_path / "nonexistent.yaml"))
    from social_media_agent.core.config import get_settings

    get_settings.cache_clear()
    with pytest.raises(ValueError):
        publish_tweet("a" * 281)


def test_publish_thread_dry_run(monkeypatch):
    monkeypatch.setenv("DRY_RUN", "true")
    from social_media_agent.core.config import get_settings

    get_settings.cache_clear()

    result = publish_thread(["1/ First tweet in thread.", "2/ Second tweet in thread."])
    assert result["dry_run"] is True
    assert result["count"] == 2
    assert len(result["tweet_ids"]) == 2
