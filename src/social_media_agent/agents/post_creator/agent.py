"""Post Creator A2A Agent (ADK + Gemini + Deterministic Self-Check)."""

from typing import Any

from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.agents import LlmAgent

from social_media_agent.core.config import get_settings, load_persona


def validate_draft_constraints(tweets: list[str]) -> dict[str, Any]:
    """Validate draft tweets against persona platform limits, thread rules, and banned phrases."""
    persona = load_persona()
    x_rules = persona.platforms.get("x_twitter")
    max_chars = x_rules.max_chars if x_rules else 280
    allow_threads = x_rules.allow_threads if x_rules else False
    banned = [w.lower() for w in persona.tone.get("avoid", [])]
    max_hashtags = int(persona.tone.get("max_hashtags", 2))
    issues: list[str] = []

    if not tweets:
        issues.append("Draft must contain at least one post.")
    if not allow_threads and len(tweets) > 1:
        issues.append("Threads are disabled. Combine everything into ONE single post.")
    for idx, raw in enumerate(tweets):
        text = raw.strip()
        if not text:
            issues.append(f"Post {idx + 1} is empty.")
        if len(text) > max_chars:
            issues.append(f"Post {idx + 1} is {len(text)} chars (max {max_chars}).")
        hashtag_count = sum(1 for word in text.split() if word.startswith("#"))
        if hashtag_count > max_hashtags:
            issues.append(f"Post {idx + 1} has {hashtag_count} hashtags (max {max_hashtags}).")
        lowered = text.lower()
        for phrase in banned:
            if len(phrase) < 25 and phrase in lowered:
                issues.append(f"Post {idx + 1} contains discouraged phrase: '{phrase}'.")

    return {"valid": len(issues) == 0, "issues": issues}


def build_post_creator_agent() -> LlmAgent:
    settings = get_settings()
    persona = load_persona(settings)
    style = persona.tone.get(
        "style",
        "simple, crystal clear, starts with a strong hook, explains like to a 10-year-old",
    )
    x_rules = persona.platforms.get("x_twitter")
    max_chars = x_rules.max_chars if x_rules else 280
    allow_threads = x_rules.allow_threads if x_rules else False
    format_rule = (
        "Always write ONE single post (NO threads — put the full message and link in 1 post)."
        if not allow_threads
        else "Write a single post or a short thread."
    )

    instruction = f"""
You are the Post Creator Agent for {persona.name} ({persona.handle}).
Voice & style: {style}.

Rules:
1. {format_rule}
2. Stay under {max_chars} characters total.
3. Start with a strong, curiosity-sparking hook on the very first line.
4. Explain the core idea as simply as possible — like explaining to a 10-year-old or a non-tech friend.
   Avoid jargon and acronyms; if you must mention a tech term, explain it in plain English.
5. Include the source link cleanly at the end if provided.
6. Always call `validate_draft_constraints(tweets=...)` before finalizing your response!
   If validation fails, revise until `valid` is true.

Return JSON with:
{{
  "tweets": ["single post text here"],
  "rationale": "Why this hook and simple explanation work"
}}
""".strip()

    return LlmAgent(
        name="post_creator",
        model=settings.gemini_model_pro,
        description="Drafts engaging X/Twitter posts and threads aligned with persona.yaml.",
        instruction=instruction,
        tools=[validate_draft_constraints],
    )


root_agent = build_post_creator_agent()
a2a_app = to_a2a(root_agent, port=8002)
