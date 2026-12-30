"""Domain models shared across A2A agents, MCP servers, and Temporal workflows."""

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class Platform(StrEnum):
    X_TWITTER = "x_twitter"
    LINKEDIN = "linkedin"


class DraftStatus(StrEnum):
    DRAFTED = "drafted"
    EVAL_FAILED = "eval_failed"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"


class TopicCandidate(BaseModel):
    """A trending topic selected by the Trending Topic Picker Agent."""

    topic_id: str
    title: str
    summary: str
    source_name: str
    source_url: str
    relevance_score: float = Field(ge=0.0, le=10.0)
    angle: str = Field(description="Why this matters for the persona's audience")


class PostDraft(BaseModel):
    """A drafted social post (single or thread) created by the Post Creator Agent."""

    draft_id: str
    topic_id: str
    platform: Platform = Platform.X_TWITTER
    tweets: list[str] = Field(min_length=1, description="1 item for single post, >1 for thread")
    rationale: str = ""
    status: DraftStatus = DraftStatus.DRAFTED
    revision_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("tweets")
    @classmethod
    def validate_tweets(cls, v: list[str]) -> list[str]:
        """Ensure every post is non-empty and fits within the configured character limit."""
        from social_media_agent.core.config import load_persona

        x_rules = load_persona().platforms.get("x_twitter")
        max_chars = x_rules.max_chars if x_rules else 280
        cleaned: list[str] = []
        for idx, raw in enumerate(v):
            text = raw.strip()
            if not text:
                raise ValueError(f"Tweet {idx + 1} cannot be empty")
            if len(text) > max_chars:
                raise ValueError(f"Tweet {idx + 1} exceeds {max_chars} chars ({len(text)} chars)")
            cleaned.append(text)
        return cleaned


class EvalResult(BaseModel):
    """Quality gate output from the Eval Agent."""

    draft_id: str
    passed: bool
    score: float = Field(ge=0.0, le=10.0)
    feedback: str
    checks: dict[str, bool] = Field(default_factory=dict)


class PublishRecord(BaseModel):
    """Result returned by the Social Media Manager Agent after publishing."""

    draft_id: str
    platform: Platform
    dry_run: bool
    external_post_ids: list[str] = Field(default_factory=list)
    published_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
