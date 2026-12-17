"""Fallback QA helpers for coaching & customizer chat."""
import re

GREETING_OR_COURTESY_RE = re.compile(
    r"^\s*(hi|hello|hey|thanks|thank you|ok|okay|cool|great|good|bye|goodbye)\b[.!?\s]*$",
    re.IGNORECASE,
)


def is_unclear_short_input(text: str) -> bool:
    """Return True for very short or unclear user prompts."""
    cleaned = (text or "").strip()
    if not cleaned:
        return True
    if len(cleaned) <= 2:
        return True
    return len(cleaned.split()) <= 1 and len(cleaned) < 5
