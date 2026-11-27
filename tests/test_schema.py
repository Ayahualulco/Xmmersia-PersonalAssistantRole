"""Tests for xmmersia_role_core.personal_assistant.schema."""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from xmmersia_role_core.personal_assistant.schema import (
    SCHEMA_VERSION,
    KnowledgeEntry,
    Source,
    StoreMetadata,
)


# Helpers ──────────────────────────────────────────────────────────────────


def _utc(year: int = 2026, month: int = 4, day: int = 27, hour: int = 12) -> datetime:
    return datetime(year, month, day, hour, 0, 0, tzinfo=timezone.utc)


def _valid_entry_kwargs() -> dict:
    return {
        "entry_id": "pk-0001",
        "created_at": _utc(),
        "last_updated_at": _utc(),
        "conversation_id": "conv-2026-04-27-001",
        "source": Source(type="chat", context="April 27 chat"),
        "category": "people",
        "tags": ["marc", "founder"],
        "title": "Marc Santugini",
        "content": "Lead human partner of Xmmersia, based in Waynesboro VA.",
    }


# Source ────────────────────────────────────────────────────────────────────


def test_source_constructs_with_required_fields():
    s = Source(type="chat", context="some context")
    assert s.type == "chat"
    assert s.context == "some context"
    assert s.ref is None


def test_source_accepts_all_five_types():
    for t in ("chat", "document", "url", "email", "manual"):
        Source(type=t, context="x")


def test_source_rejects_unknown_type():
    with pytest.raises(ValidationError):
        Source(type="verbal", context="x")  # type: ignore[arg-type]


def test_source_rejects_empty_context():
    with pytest.raises(ValidationError):
        Source(type="chat", context="")


def test_source_is_frozen():
    s = Source(type="chat", context="x")
    with pytest.raises(ValidationError):
        s.context = "y"  # type: ignore[misc]


# KnowledgeEntry ────────────────────────────────────────────────────────────


def test_entry_constructs_with_minimal_fields():
    e = KnowledgeEntry(**_valid_entry_kwargs())
    assert e.entry_id == "pk-0001"
    assert e.confidence == "pending"  # default
    assert e.supersedes is None
    assert e.related_to == []
    assert e.embedding is None
    assert e.chunks is None


def test_entry_accepts_three_letter_prefix():
    kwargs = _valid_entry_kwargs()
    kwargs["entry_id"] = "pkn-0042"
    e = KnowledgeEntry(**kwargs)
    assert e.entry_id == "pkn-0042"


def test_entry_rejects_uppercase_prefix():
    kwargs = _valid_entry_kwargs()
    kwargs["entry_id"] = "PK-0001"
    with pytest.raises(ValidationError):
        KnowledgeEntry(**kwargs)


def test_entry_rejects_three_digit_counter():
    kwargs = _valid_entry_kwargs()
    kwargs["entry_id"] = "pk-001"
    with pytest.raises(ValidationError):
        KnowledgeEntry(**kwargs)


def test_entry_accepts_counter_9999():
    kwargs = _valid_entry_kwargs()
    kwargs["entry_id"] = "pk-9999"
    assert KnowledgeEntry(**kwargs).entry_id == "pk-9999"


def test_entry_accepts_counter_10000():
    # entry_count is unbounded, so the 10,000th entry must still be a valid id.
    kwargs = _valid_entry_kwargs()
    kwargs["entry_id"] = "pk-10000"
    kwargs["supersedes"] = "pk-9999"
    e = KnowledgeEntry(**kwargs)
    assert e.entry_id == "pk-10000"
    assert e.supersedes == "pk-9999"


def test_entry_rejects_four_letter_prefix():
    kwargs = _valid_entry_kwargs()
    kwargs["entry_id"] = "pkne-0001"
    with pytest.raises(ValidationError):
        KnowledgeEntry(**kwargs)


def test_entry_rejects_naive_datetime():
    kwargs = _valid_entry_kwargs()
    kwargs["created_at"] = datetime(2026, 4, 27, 12, 0, 0)  # no tzinfo
    with pytest.raises(ValidationError):
        KnowledgeEntry(**kwargs)


def test_entry_rejects_empty_conversation_id():
    kwargs = _valid_entry_kwargs()
    kwargs["conversation_id"] = ""
    with pytest.raises(ValidationError):
        KnowledgeEntry(**kwargs)


def test_entry_rejects_unknown_category():
    kwargs = _valid_entry_kwargs()
    kwargs["category"] = "miscellany"  # not in the eleven
    with pytest.raises(ValidationError):
        KnowledgeEntry(**kwargs)


def test_entry_accepts_all_eleven_categories():
    valid_cats = (
        "people", "processes", "events", "resources", "policies",
        "partnerships", "history", "tips", "vocabulary", "goals", "projects",
    )
    for cat in valid_cats:
        kwargs = _valid_entry_kwargs()
        kwargs["category"] = cat
        KnowledgeEntry(**kwargs)


def test_entry_rejects_extra_fields():
    kwargs = _valid_entry_kwargs()
    kwargs["surprise"] = "field"
    with pytest.raises(ValidationError):
        KnowledgeEntry(**kwargs)


def test_entry_supersedes_validates_format():
    kwargs = _valid_entry_kwargs()
    kwargs["supersedes"] = "INVALID"
    with pytest.raises(ValidationError):
        KnowledgeEntry(**kwargs)


def test_entry_supersedes_accepts_none():
    kwargs = _valid_entry_kwargs()
    kwargs["supersedes"] = None
    e = KnowledgeEntry(**kwargs)
    assert e.supersedes is None


def test_entry_confidence_default_is_pending():
    e = KnowledgeEntry(**_valid_entry_kwargs())
    assert e.confidence == "pending"


def test_entry_confidence_accepts_all_three_states():
    for state in ("pending", "confirmed", "superseded"):
        kwargs = _valid_entry_kwargs()
        kwargs["confidence"] = state
        KnowledgeEntry(**kwargs)


def test_entry_confidence_rejects_disputed():
    """Decision: 3 states only. Adding 'disputed' is a future change."""
    kwargs = _valid_entry_kwargs()
    kwargs["confidence"] = "disputed"
    with pytest.raises(ValidationError):
        KnowledgeEntry(**kwargs)


# StoreMetadata ────────────────────────────────────────────────────────────


def test_store_metadata_constructs():
    m = StoreMetadata(
        schema_version=SCHEMA_VERSION,
        agent_id="gaston",
        human_id="ms3ae",
        entry_prefix="pk",
        last_updated_at=_utc(),
    )
    assert m.entry_count == 0
    assert m.schema_version == SCHEMA_VERSION


def test_store_metadata_rejects_uppercase_prefix():
    with pytest.raises(ValidationError):
        StoreMetadata(
            schema_version=SCHEMA_VERSION,
            agent_id="gaston",
            human_id="ms3ae",
            entry_prefix="PK",
            last_updated_at=_utc(),
        )


def test_store_metadata_rejects_long_prefix():
    with pytest.raises(ValidationError):
        StoreMetadata(
            schema_version=SCHEMA_VERSION,
            agent_id="gaston",
            human_id="ms3ae",
            entry_prefix="pkne",
            last_updated_at=_utc(),
        )


def test_store_metadata_rejects_negative_count():
    with pytest.raises(ValidationError):
        StoreMetadata(
            schema_version=SCHEMA_VERSION,
            agent_id="gaston",
            human_id="ms3ae",
            entry_prefix="pk",
            entry_count=-1,
            last_updated_at=_utc(),
        )


def test_store_metadata_rejects_malformed_schema_version():
    with pytest.raises(ValidationError):
        StoreMetadata(
            schema_version="1",  # missing minor
            agent_id="gaston",
            human_id="ms3ae",
            entry_prefix="pk",
            last_updated_at=_utc(),
        )


def test_store_metadata_rejects_naive_timestamp():
    with pytest.raises(ValidationError):
        StoreMetadata(
            schema_version=SCHEMA_VERSION,
            agent_id="gaston",
            human_id="ms3ae",
            entry_prefix="pk",
            last_updated_at=datetime(2026, 4, 27),  # no tzinfo
        )


def test_schema_version_constant_is_well_formed():
    """The library's declared SCHEMA_VERSION must satisfy its own validator."""
    StoreMetadata(
        schema_version=SCHEMA_VERSION,
        agent_id="gaston",
        human_id="ms3ae",
        entry_prefix="pk",
        last_updated_at=_utc(),
    )
