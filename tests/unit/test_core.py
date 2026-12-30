"""Unit tests for core config, models, and database helpers."""

import pytest

from social_media_agent.core.config import load_persona
from social_media_agent.core.db import (
    get_engine,
    get_session_factory,
    init_db,
    is_topic_seen,
    list_drafts_by_status,
    save_draft,
)
from social_media_agent.core.models import DraftStatus, PostDraft


def test_load_persona_fallback():
    persona = load_persona()
    assert persona.name == "Tech Builder"
    assert len(persona.topics) >= 1


def test_settings_fallback_models_parsing(monkeypatch):
    monkeypatch.setenv(
        "GEMINI_MODEL_FALLBACKS",
        "gemini-3.8-flash, gemini-helium, gemini-4-hydrogen, gemini-3.5-flash-lite",
    )
    from social_media_agent.core.config import get_settings

    get_settings.cache_clear()
    assert get_settings().fallback_models == [
        "gemini-3.8-flash",
        "gemini-helium",
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
    ]


def test_post_draft_validates_empty_and_length(monkeypatch, tmp_path):
    monkeypatch.setenv("PERSONA_PATH", str(tmp_path / "nonexistent.yaml"))
    from social_media_agent.core.config import get_settings

    get_settings.cache_clear()

    # Valid draft
    draft = PostDraft(draft_id="d1", topic_id="t1", tweets=["Short and punchy engineering insight."])
    assert len(draft.tweets) == 1

    # Empty tweet should fail validation
    with pytest.raises(ValueError):
        PostDraft(draft_id="d2", topic_id="t1", tweets=["   "])

    # Over 280 chars should fail validation against default persona.example.yaml
    with pytest.raises(ValueError):
        PostDraft(draft_id="d3", topic_id="t1", tweets=["x" * 281])


@pytest.mark.asyncio
async def test_db_save_and_list_drafts(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    engine = get_engine(db_url)
    await init_db(engine)
    Session = get_session_factory(engine)

    async with Session() as session:
        assert await is_topic_seen(session, "Google ADK A2A") is False
        draft = PostDraft(
            draft_id="d100",
            topic_id="t100",
            tweets=["Building multi-agent systems with ADK + A2A."],
            status=DraftStatus.PENDING_REVIEW,
        )
        await save_draft(session, draft)

        pending = await list_drafts_by_status(session, DraftStatus.PENDING_REVIEW)
        assert len(pending) == 1
        assert pending[0].draft_id == "d100"

    await engine.dispose()
