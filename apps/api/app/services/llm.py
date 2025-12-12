"""LLM helper built on Groq-hosted Llama 3."""
from __future__ import annotations

import asyncio
import math
import logging
from functools import lru_cache
from typing import List, Optional

from groq import Groq

from ..core.config import settings
from ..data.listings import LISTINGS, Listing
from .agent import AgentTurnResult, Preferences, SessionState

FALLBACK_SYSTEM_PROMPT = (
    "You are a polite apartment receptionist. Be brief. If the visitor asks about rent or beds, "
    "answer with short plain sentences. If you do not know a number, say you don’t know. Do not "
    "ask for payment. One or two sentences only."
)

AGENT_SYSTEM_PROMPT = (
    "You speak as a friendly human leasing assistant over a phone call. Follow the policy guidance "
    "given, keep the response to one or two short sentences, and do not invent any new facts beyond "
    "the supplied listing details."
)

logger = logging.getLogger(__name__)


class LLMUnavailableError(RuntimeError):
    """Raised when no configured Groq models are available."""


def _has_api_key() -> bool:
    return bool(settings.groq_api_key.strip())


@lru_cache
def _client() -> Groq:
    if not _has_api_key():
        raise RuntimeError("GROQ_API_KEY is missing")
    return Groq(api_key=settings.groq_api_key)


_LAST_REPLY_SOURCE: str = "unknown"


def _set_last_reply_source(source: str) -> None:
    """Record where the last reply came from for observability."""

    global _LAST_REPLY_SOURCE
    _LAST_REPLY_SOURCE = source


def get_reply_source() -> str:
    """Expose the last reply source to the API layer."""

    return _LAST_REPLY_SOURCE


@lru_cache
def _compose_catalog() -> str:
    lines = ["Available units:"]
    for listing in LISTINGS:
        notes = f" ({listing.notes})" if listing.notes else ""
        lines.append(
            f"- {listing.title} — {listing.beds} beds, PKR {listing.rent:,} in {listing.area}{notes}"
        )
    return "\n".join(lines)

def _summarize_preferences(prefs: Preferences) -> str:
    details: list[str] = []
    if getattr(prefs, "beds_open", False) and prefs.beds is None:
        details.append("beds=any")
    elif prefs.beds is not None:
        details.append(f"beds={prefs.beds}")

    baths_value = getattr(prefs, "baths", None)
    baths_open = getattr(prefs, "baths_open", False)
    if baths_open and baths_value is None:
        details.append("baths=any")
    elif baths_value is not None:
        details.append(f"baths={baths_value}")

    if prefs.area:
        details.append(f"area={prefs.area}")
    if getattr(prefs, "budget_open", False) and prefs.budget is None:
        details.append("budget=open")
    elif prefs.budget is not None:
        details.append(f"budget≈PKR {prefs.budget:,}")
    if prefs.move_in:
        details.append("move_in mentioned")
    return ", ".join(details) if details else "none captured yet"


def _describe_listing_for_prompt(listing: Listing | None) -> str:
    if listing is None:
        return "no listing yet"

    parts = [
        f"{listing.title} in {listing.area}",
        f"PKR {listing.rent:,} per month",
        f"Address: {listing.address}",
    ]
    if listing.notes:
        parts.append(f"Notes: {listing.notes}")
    if listing.amenities:
        parts.append("Amenities: " + ", ".join(listing.amenities))
    if listing.viewing_slots:
        parts.append("Viewing slots: " + ", ".join(listing.viewing_slots[:3]))
    return "; ".join(parts)


def _format_history(history: List[dict[str, str]], limit: int | None = None) -> str:
    if not history:
        return "No prior dialogue."
    trimmed = history[-limit:] if limit else history
    lines = [f"{entry['role'].title()}: {entry['content']}" for entry in trimmed]
    return "\n".join(lines)


def _build_agent_prompt(user_text: str, turn: AgentTurnResult, state: SessionState) -> str:
    prior_messages = state.history[:-1] if state.history and state.history[-1].get("role") == "assistant" else state.history
    history_block = _format_history(prior_messages)
    preferences = _summarize_preferences(turn.collected_preferences)
    listing_summary = _describe_listing_for_prompt(turn.listing)
    completion_hint = "The booking workflow is already complete." if turn.completed else ""

    lines = [
        "Conversation so far:",
        history_block,
        "",
        f"Latest visitor utterance: {user_text.strip() or '...'}",
        "",
        f"Policy guidance: {turn.reply_text}",
        f"Current stage: {turn.stage}",
        f"Collected preferences: {preferences}",
        f"Highlighted listing: {listing_summary}",
    ]
    if completion_hint:
        lines.append(completion_hint)
    lines.extend(
        [
            "",
            "Rewrite the policy guidance into a natural spoken reply. Use friendly, confident tone.",
            "Keep it within two short sentences and do not invent new facts.",
            "Assistant:",
        ]
    )
    return "\n".join(lines)


def _confidence_from_choice(choice: object) -> float:
    logprobs = getattr(choice, "logprobs", None)
    if not logprobs:
        return 1.0
    content = getattr(logprobs, "content", None)
    if not content:
        return 1.0
    values: list[float] = []
    for entry in content:
        logprob = getattr(entry, "logprob", None)
        if logprob is not None:
            values.append(float(logprob))
    if not values:
        return 1.0
    avg_logprob = sum(values) / len(values)
    return math.exp(avg_logprob)


def _groq_completion(system_prompt: str, user_prompt: str) -> tuple[str, float]:
    response = _client().chat.completions.create(
        model=settings.groq_model,
        messages=[
            {"role": "system", "content": system_prompt.strip()},
            {"role": "user", "content": user_prompt.strip()},
        ],
        temperature=0.6,
        top_p=1,
        max_tokens=220,
        logprobs=True,
    )
    choice = response.choices[0]
    text = (choice.message.content or "").strip()
    confidence = _confidence_from_choice(choice)
    return text, confidence


async def generate_reply(
    user_text: str,
    *,
    agent_result: Optional[AgentTurnResult] = None,
    state: Optional[SessionState] = None,
) -> str:
    """Return a brief, catalog-grounded reply for the visitor question."""

    loop = asyncio.get_running_loop()
    if agent_result is not None and state is not None:
        system_prompt = AGENT_SYSTEM_PROMPT
        user_prompt = _build_agent_prompt(user_text, agent_result, state)
    else:
        system_prompt = FALLBACK_SYSTEM_PROMPT
        user_prompt = (
            f"{_compose_catalog()}\n\nVisitor: {user_text.strip()}\n"
            "Respond concisely as the receptionist."
        )

    if not _has_api_key():
        if agent_result is not None:
            logger.warning("GROQ_API_KEY missing; falling back to policy template reply.")
            _set_last_reply_source("policy-template")
            return agent_result.reply_text
        raise LLMUnavailableError("GROQ_API_KEY is missing")

    threshold = max(0.0, min(1.0, settings.confidence_threshold))

    def _run_completion() -> tuple[str, float]:
        return _groq_completion(system_prompt, user_prompt)

    try:
        text, confidence = await loop.run_in_executor(None, _run_completion)
        if text and confidence >= threshold:
            _set_last_reply_source("groq")
            return text
        logger.warning(
            "Groq reply discarded (confidence %.2f below threshold %.2f)",
            confidence,
            threshold,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Groq completion failed: %s", exc)

    if agent_result is not None:
        _set_last_reply_source("policy-template")
        return agent_result.reply_text

    raise LLMUnavailableError("Groq model unavailable or confidence too low")
