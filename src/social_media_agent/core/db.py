"""Async SQLAlchemy database setup and repository helpers."""

import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, Integer, String, Text, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from social_media_agent.core.config import get_settings
from social_media_agent.core.models import DraftStatus, Platform, PostDraft


class Base(DeclarativeBase):
    pass


class TopicHistoryRow(Base):
    """Tracks previously covered topics to prevent duplicate posts."""

    __tablename__ = "topic_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topic_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(500))
    source_url: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class DraftRow(Base):
    """Stores post drafts, eval scores, approval status, and publish IDs."""

    __tablename__ = "post_drafts"

    draft_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    topic_id: Mapped[str] = mapped_column(String(64), index=True)
    platform: Mapped[str] = mapped_column(String(32), default=Platform.X_TWITTER.value)
    tweets_json: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default=DraftStatus.DRAFTED.value, index=True)
    eval_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    eval_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_post_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


def get_engine(database_url: str | None = None) -> AsyncEngine:
    url = database_url or get_settings().database_url
    return create_async_engine(url, echo=False)


def get_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def init_db(engine: AsyncEngine) -> None:
    """Create all tables if they do not exist."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def hash_topic(title: str) -> str:
    """Normalize and SHA-256 hash a topic title for deduplication."""
    normalized = " ".join(title.lower().strip().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


async def is_topic_seen(session: AsyncSession, title: str) -> bool:
    """Return True if a topic with this normalized title was already covered."""
    topic_h = hash_topic(title)
    stmt = select(TopicHistoryRow.id).where(TopicHistoryRow.topic_hash == topic_h)
    result = await session.execute(stmt)
    return result.scalar_one_or_none() is not None


async def save_draft(session: AsyncSession, draft: PostDraft) -> None:
    """Persist or update a PostDraft in SQLite/Postgres."""
    existing = await session.get(DraftRow, draft.draft_id)
    tweets_payload = json.dumps(draft.tweets)
    if existing:
        existing.tweets_json = tweets_payload
        existing.rationale = draft.rationale
        existing.status = draft.status.value
    else:
        session.add(
            DraftRow(
                draft_id=draft.draft_id,
                topic_id=draft.topic_id,
                platform=draft.platform.value,
                tweets_json=tweets_payload,
                rationale=draft.rationale,
                status=draft.status.value,
                created_at=draft.created_at,
            )
        )
    await session.commit()


async def mark_topic_seen(session: AsyncSession, title: str, source_url: str) -> None:
    """Record a topic in history if not already present."""
    topic_h = hash_topic(title)
    if await is_topic_seen(session, title):
        return
    session.add(TopicHistoryRow(topic_hash=topic_h, title=title, source_url=source_url))
    await session.commit()


async def list_drafts_by_status(session: AsyncSession, status: DraftStatus) -> list[PostDraft]:
    """Return all drafts matching a given DraftStatus."""
    stmt = (
        select(DraftRow)
        .where(DraftRow.status == status.value)
        .order_by(DraftRow.created_at.desc())
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()
    return [
        PostDraft(
            draft_id=row.draft_id,
            topic_id=row.topic_id,
            platform=Platform(row.platform),
            tweets=json.loads(row.tweets_json),
            rationale=row.rationale,
            status=DraftStatus(row.status),
            created_at=row.created_at,
        )
        for row in rows
    ]


async def update_draft_status(
    session: AsyncSession,
    draft_id: str,
    status: DraftStatus,
    tweets: list[str] | None = None,
    external_post_ids: list[str] | None = None,
) -> PostDraft | None:
    """Update a draft's status (and optionally edited text or published IDs)."""
    row = await session.get(DraftRow, draft_id)
    if row is None:
        return None
    row.status = status.value
    if tweets is not None:
        row.tweets_json = json.dumps(tweets)
    if external_post_ids is not None:
        row.external_post_ids_json = json.dumps(external_post_ids)
    await session.commit()
    return PostDraft(
        draft_id=row.draft_id,
        topic_id=row.topic_id,
        platform=Platform(row.platform),
        tweets=json.loads(row.tweets_json),
        rationale=row.rationale,
        status=DraftStatus(row.status),
        created_at=row.created_at,
    )
