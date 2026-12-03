"""Stateless F11 confirmation rules for future document feature pipelines."""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

_FIELD_ID = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
_QUESTIONS = {
    "en": "Please confirm the unclear field or retake the photo.",
    "si": "අපැහැදිලි තොරතුර තහවුරු කරන්න හෝ නැවත ඡායාරූපයක් ගන්න.",
    "ta": "தெளிவற்ற தகவலை உறுதிப்படுத்தவும் அல்லது மீண்டும் படம் எடுக்கவும்.",
}
_RETAKE = {
    "en": "Please retake the full document in clear light.",
    "si": "සම්පූර්ණ ලේඛනය පැහැදිලි ආලෝකයෙන් නැවත ඡායාරූපගත කරන්න.",
    "ta": "முழு ஆவணத்தையும் தெளிவான ஒளியில் மீண்டும் படம் எடுக்கவும்.",
}


@dataclass(frozen=True, repr=False)
class ConfirmationResult:
    """Internal result without a document-validity or authenticity claim."""

    status: Literal["resolved", "needs_clarification"]
    data: dict[str, str | None] = field(repr=False)
    unclear_fields: tuple[str, ...]
    confirmed_fields: tuple[str, ...]
    skipped_fields: tuple[str, ...]
    clarifying_questions: tuple[str, ...]
    retake_required: bool
    confidence_cap: float | None


def _valid_ids(values: Collection[str]) -> bool:
    return all(type(value) is str and _FIELD_ID.fullmatch(value) for value in values)


def resolve_uncertainty(
    observed: Mapping[str, str | None],
    unclear_fields: Sequence[str],
    preferred_reply_language: Literal["si", "ta", "en"],
    *,
    critical_fields: Collection[str] = (),
    optional_fields: Collection[str] = (),
    confirmed_values: Mapping[str, str] | None = None,
    skipped_fields: Collection[str] = (),
    max_uncertain_confidence: float = 0.65,
) -> ConfirmationResult:
    """Enforce no guessing and caller-approved confirmation/skip rules.

    Feature contracts must supply critical and optional field sets. Unknown
    fields have no implicit permission to be skipped. All state is request-local.
    """
    confirmed = confirmed_values or {}
    ids = set(observed)
    unclear = set(unclear_fields)
    critical = set(critical_fields)
    optional = set(optional_fields)
    skipped = set(skipped_fields)
    if (
        type(observed) is not dict or type(unclear_fields) not in (tuple, list)
        or type(confirmed) is not dict or type(preferred_reply_language) is not str
        or preferred_reply_language not in _QUESTIONS
        or not all(_valid_ids(group) for group in (
            ids, unclear, critical, optional, skipped, set(confirmed)
        ))
        or len(unclear) != len(unclear_fields)
        or not unclear.issubset(ids | {"entire_document"})
        or not (critical | optional).issubset(ids)
        or critical & optional
        or not set(confirmed).issubset(unclear)
        or not skipped.issubset(unclear & optional)
        or skipped & set(confirmed)
        or type(max_uncertain_confidence) not in (int, float)
        or not 0 <= max_uncertain_confidence <= 0.65
        or any(type(value) is not str and value is not None for value in observed.values())
        or any(type(value) is not str or not value.strip() for value in confirmed.values())
    ):
        raise ValueError("Invalid confirmation input.")

    data = dict(observed)
    for name in unclear:
        if name != "entire_document":
            data[name] = None
    if "entire_document" in unclear:
        if confirmed or skipped:
            raise ValueError("An unreadable document requires a retake.")
        return ConfirmationResult(
            "needs_clarification", {name: None for name in data},
            ("entire_document",), (), (), (_RETAKE[preferred_reply_language],),
            True, max_uncertain_confidence,
        )

    for name, value in confirmed.items():
        data[name] = value
    unresolved = tuple(
        name for name in unclear_fields
        if name not in confirmed and name not in skipped
    )
    questions = tuple(_QUESTIONS[preferred_reply_language] for _ in unresolved)
    return ConfirmationResult(
        "needs_clarification" if unresolved else "resolved",
        data, unresolved, tuple(sorted(confirmed)), tuple(sorted(skipped)),
        questions, False, max_uncertain_confidence if unresolved else None,
    )
