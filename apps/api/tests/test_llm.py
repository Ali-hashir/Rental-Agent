import pytest

from app.services import agent, llm


@pytest.mark.asyncio
async def test_generate_reply_without_api_key_uses_policy_template(monkeypatch) -> None:
    monkeypatch.setattr(llm.settings, "groq_api_key", "", raising=False)

    state = agent.SessionState(session_id="test")
    turn = agent.AgentTurnResult(
        reply_text="Policy fallback reply.",
        stage="gathering",
        listing=None,
        collected_preferences=state.preferences,
    )

    result = await llm.generate_reply("hello", agent_result=turn, state=state)

    assert result == "Policy fallback reply."


@pytest.mark.asyncio
async def test_generate_reply_low_confidence_returns_policy(monkeypatch) -> None:
    monkeypatch.setattr(llm.settings, "groq_api_key", "fake", raising=False)

    state = agent.SessionState(session_id="test")
    turn = agent.AgentTurnResult(
        reply_text="Template.",
        stage="gathering",
        listing=None,
        collected_preferences=state.preferences,
    )

    monkeypatch.setattr(llm, "_groq_completion", lambda *_args, **_kwargs: ("uncertain", 0.2))

    result = await llm.generate_reply("hello", agent_result=turn, state=state)

    assert result == "Template."


@pytest.mark.asyncio
async def test_generate_reply_low_confidence_without_policy(monkeypatch) -> None:
    monkeypatch.setattr(llm.settings, "groq_api_key", "fake", raising=False)
    monkeypatch.setattr(llm, "_groq_completion", lambda *_args, **_kwargs: ("", 0.1))

    with pytest.raises(llm.LLMUnavailableError):
        await llm.generate_reply("hello there")
