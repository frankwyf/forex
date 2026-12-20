"""Validate optional explanation ordering against facts supplied by the application."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Explanation:
    template_id: str
    fact_ids: tuple[str, ...]
    language: str = "en"
    abstain: bool = False


def explain(facts, template_id, adapter=None):
    """Return approved fact IDs. The adapter never supplies display values."""
    fallback = tuple(facts)
    if (adapter is None or len(fallback) > 32
            or not isinstance(template_id, str) or not re.fullmatch(r"[a-z0-9_-]{1,40}", template_id)
            or any(not isinstance(key, str) or not re.fullmatch(r"[a-z0-9_]{1,40}", key)
                   for key in fallback)):
        return fallback
    try:
        response = adapter({"schema_version": 1, "template_id": template_id, "fact_ids": fallback})
        if not isinstance(response, Explanation) or response.abstain:
            return fallback
        if response.template_id != template_id or response.language != "en":
            return fallback
        if len(response.fact_ids) != len(fallback) or set(response.fact_ids) != set(fallback):
            return fallback
        return response.fact_ids
    except Exception:
        # An optional adapter must never prevent the deterministic explanation.
        return fallback
