"""Tests for xmmersia_role_core.personal_assistant.invariants.

Each invariant has a happy-path test and a Diana-failure-mode test naming
the specific operational lesson that motivated it.
"""

from datetime import datetime, timezone

import pytest

from xmmersia_role_core.personal_assistant.invariants import (
    InvariantViolation,
    canonicalize_tags,
    find_duplicate,
    load_default_vocabulary,
    merge_vocabularies,
    promote_confidence,
    propagate_conversation_id,
    validate_schema_sync,
)
from xmmersia_role_core.personal_assistant.schema import (
    SCHEMA_VERSION,
    KnowledgeEntry,
    Source,
    StoreMetadata,
)


# Helpers ──────────────────────────────────────────────────────────────────


def _utc(year: int = 2026, month: int = 4, day: int = 27, hour: int = 12) -> datetime:
    return datetime(year, month, day, hour, 0, 0, tzinfo=timezone.utc)


def _entry(**overrides) -> KnowledgeEntry:
    base = {
        "entry_id": "pk-0001",
        "created_at": _utc(),
        "last_updated_at": _utc(),
        "conversation_id": "conv-1",
        "source": Source(type="chat", context="ctx"),
        "category": "people",
        "tags": ["marc"],
        "title": "Marc",
        "content": "Marc Santugini.",
    }
    base.update(overrides)
    return KnowledgeEntry(**base)


# Tag canonicalization ─────────────────────────────────────────────────────


def test_canonicalize_lowercases_and_strips():
    assert canonicalize_tags(["  Marc  ", "FOUNDER"]) == ["founder", "marc"]


def test_canonicalize_replaces_whitespace_with_dashes():
    assert canonicalize_tags(["student advisory board"]) == ["student-advisory-board"]


def test_canonicalize_collapses_repeated_dashes():
    assert canonicalize_tags(["foo--bar"]) == ["foo-bar"]


def test_canonicalize_strips_leading_trailing_dashes():
    assert canonicalize_tags(["-foo-", "--bar--"]) == ["bar", "foo"]


def test_canonicalize_drops_empty_after_normalization():
    assert canonicalize_tags(["", "   ", "actual"]) == ["actual"]


def test_canonicalize_dedupes_after_normalization():
    """Diana failure mode: 'SAB', 'sab', 'Sab' each became its own tag."""
    assert canonicalize_tags(["SAB", "sab", "Sab"]) == ["sab"]


def test_canonicalize_returns_alphabetical_order():
    assert canonicalize_tags(["zebra", "apple", "mango"]) == ["apple", "mango", "zebra"]


def test_canonicalize_with_vocabulary_maps_synonyms():
    vocab = {"sab": "student-advisory-board"}
    assert canonicalize_tags(["SAB", "students"], vocab) == ["student-advisory-board", "students"]


def test_canonicalize_with_vocabulary_dedupes_collapsed_terms():
    """Diana failure mode: 'SAB' and 'student-advisory-board' as separate tags."""
    vocab = {"sab": "student-advisory-board"}
    out = canonicalize_tags(["SAB", "student advisory board"], vocab)
    assert out == ["student-advisory-board"]


def test_canonicalize_passthrough_when_not_in_vocabulary():
    vocab = {"sab": "student-advisory-board"}
    assert canonicalize_tags(["random"], vocab) == ["random"]


def test_canonicalize_rejects_non_list():
    with pytest.raises(InvariantViolation):
        canonicalize_tags("not-a-list")  # type: ignore[arg-type]


def test_canonicalize_rejects_non_string_member():
    with pytest.raises(InvariantViolation):
        canonicalize_tags([123])  # type: ignore[list-item]


# Vocabulary loading + merging ─────────────────────────────────────────────


def test_load_default_vocabulary_returns_dict():
    vocab = load_default_vocabulary()
    assert isinstance(vocab, dict)
    assert len(vocab) > 0


def test_load_default_vocabulary_keys_and_values_are_strings():
    vocab = load_default_vocabulary()
    for k, v in vocab.items():
        assert isinstance(k, str)
        assert isinstance(v, str)


def test_load_default_vocabulary_contains_expected_seed():
    vocab = load_default_vocabulary()
    assert vocab.get("sab") == "student-advisory-board"


def test_merge_vocabularies_overlay_overrides():
    default = {"sab": "student-advisory-board"}
    overlay = {"sab": "stewardship-advisory-board"}
    merged = merge_vocabularies(default, overlay)
    assert merged["sab"] == "stewardship-advisory-board"


def test_merge_vocabularies_overlay_extends():
    default = {"sab": "student-advisory-board"}
    overlay = {"opp": "office-of-program-planning"}
    merged = merge_vocabularies(default, overlay)
    assert merged["sab"] == "student-advisory-board"
    assert merged["opp"] == "office-of-program-planning"


def test_merge_vocabularies_overlay_none_returns_default_copy():
    default = {"sab": "student-advisory-board"}
    merged = merge_vocabularies(default, None)
    assert merged == default
    merged["new"] = "x"
    assert "new" not in default  # original untouched


def test_merge_vocabularies_rejects_non_string_overlay_values():
    with pytest.raises(InvariantViolation):
        merge_vocabularies({}, {"k": 123})  # type: ignore[dict-item]


# find_duplicate ───────────────────────────────────────────────────────────


def test_find_duplicate_returns_none_for_empty_existing():
    new = _entry(entry_id="pk-0099")
    assert find_duplicate(new, []) is None


def test_find_duplicate_matches_on_category_tags_and_source_type():
    """Diana failure mode: SAB membership written three times in one session."""
    existing = _entry(entry_id="dk-0001", tags=["sab", "membership"], category="people")
    new = _entry(
        entry_id="dk-0042",
        title="Different title for same fact",
        content="Different prose for same fact",
        tags=["sab", "membership"],
        category="people",
    )
    match = find_duplicate(new, [existing])
    assert match is not None
    assert match.entry_id == "dk-0001"


def test_find_duplicate_ignores_title_and_content():
    existing = _entry(entry_id="dk-0001", title="Old", content="Old content")
    new = _entry(entry_id="dk-0042", title="New", content="New content")
    match = find_duplicate(new, [existing])
    assert match is not None  # category, tags, source_type all match in _entry()


def test_find_duplicate_distinguishes_by_category():
    existing = _entry(entry_id="dk-0001", category="people")
    new = _entry(entry_id="dk-0042", category="processes")
    assert find_duplicate(new, [existing]) is None


def test_find_duplicate_distinguishes_by_source_type():
    existing = _entry(entry_id="dk-0001", source=Source(type="chat", context="x"))
    new = _entry(entry_id="dk-0042", source=Source(type="document", context="y"))
    assert find_duplicate(new, [existing]) is None


def test_find_duplicate_distinguishes_by_tags():
    existing = _entry(entry_id="dk-0001", tags=["a", "b"])
    new = _entry(entry_id="dk-0042", tags=["a"])
    assert find_duplicate(new, [existing]) is None


def test_find_duplicate_treats_tag_order_as_irrelevant():
    existing = _entry(entry_id="dk-0001", tags=["a", "b"])
    new = _entry(entry_id="dk-0042", tags=["b", "a"])
    match = find_duplicate(new, [existing])
    assert match is not None
    assert match.entry_id == "dk-0001"


def test_find_duplicate_returns_most_recent_when_multiple_match():
    older = _entry(entry_id="dk-0001", last_updated_at=_utc(hour=10))
    newer = _entry(entry_id="dk-0002", last_updated_at=_utc(hour=14))
    new = _entry(entry_id="dk-0099")
    match = find_duplicate(new, [older, newer])
    assert match is not None
    assert match.entry_id == "dk-0002"


def test_find_duplicate_never_returns_superseded_entry():
    superseded = _entry(entry_id="dk-0001", confidence="superseded")
    new = _entry(entry_id="dk-0099")
    assert find_duplicate(new, [superseded]) is None


def test_find_duplicate_prefers_live_over_fresher_superseded():
    live = _entry(entry_id="dk-0001", confidence="confirmed", last_updated_at=_utc(hour=10))
    superseded = _entry(entry_id="dk-0002", confidence="superseded", last_updated_at=_utc(hour=14))
    new = _entry(entry_id="dk-0099")
    match = find_duplicate(new, [live, superseded])
    assert match is not None
    assert match.entry_id == "dk-0001"


def test_find_duplicate_untagged_entries_never_match():
    existing = _entry(entry_id="dk-0001", tags=[], title="Parking", content="Lot C closes at 6.")
    new = _entry(entry_id="dk-0099", tags=[], title="Printer", content="Room 204 printer is down.")
    assert existing.category == new.category
    assert existing.source.type == new.source.type
    assert find_duplicate(new, [existing]) is None


def test_find_duplicate_rejects_non_list():
    with pytest.raises(InvariantViolation):
        find_duplicate(_entry(), "not-a-list")  # type: ignore[arg-type]


# promote_confidence ───────────────────────────────────────────────────────


def test_promote_pending_to_confirmed():
    """Diana failure mode: 30 entries stuck at pending forever."""
    e = _entry(confidence="pending")
    promoted = promote_confidence(e)
    assert promoted.confidence == "confirmed"
    assert promoted.last_updated_at >= e.last_updated_at


def test_promote_returns_new_instance():
    e = _entry(confidence="pending")
    promoted = promote_confidence(e)
    assert promoted is not e
    assert e.confidence == "pending"  # original untouched


def test_promote_confirmed_is_noop():
    e = _entry(confidence="confirmed")
    promoted = promote_confidence(e)
    assert promoted is e  # exact same object — no copy on no-op
    assert promoted.confidence == "confirmed"


def test_promote_superseded_is_noop():
    e = _entry(confidence="superseded")
    promoted = promote_confidence(e)
    assert promoted is e
    assert promoted.confidence == "superseded"


# propagate_conversation_id ────────────────────────────────────────────────


def test_propagate_stamps_conversation_id():
    """Diana failure mode: conversation_id null on all 30 entries."""
    data = {"category": "people", "title": "x"}
    out = propagate_conversation_id(data, "conv-2026-04-27-001")
    assert out["conversation_id"] == "conv-2026-04-27-001"
    assert "conversation_id" not in data  # original untouched


def test_propagate_rejects_empty_string():
    with pytest.raises(InvariantViolation):
        propagate_conversation_id({}, "")


def test_propagate_rejects_whitespace_only():
    with pytest.raises(InvariantViolation):
        propagate_conversation_id({}, "   ")


def test_propagate_rejects_non_string():
    with pytest.raises(InvariantViolation):
        propagate_conversation_id({}, None)  # type: ignore[arg-type]


def test_propagate_overwrites_existing_conversation_id():
    """If somehow already set, the propagator should overwrite — storage owns this field."""
    data = {"conversation_id": "old"}
    out = propagate_conversation_id(data, "new")
    assert out["conversation_id"] == "new"


# validate_schema_sync ─────────────────────────────────────────────────────


def test_schema_sync_passes_when_versions_match():
    """Diana failure mode: projects category in code, not in metadata header."""
    meta = StoreMetadata(
        schema_version=SCHEMA_VERSION,
        agent_id="gaston",
        human_id="ms3ae",
        entry_prefix="pk",
        last_updated_at=_utc(),
    )
    validate_schema_sync(meta)  # should not raise


def test_schema_sync_raises_on_mismatch():
    meta = StoreMetadata(
        schema_version="0.9",
        agent_id="gaston",
        human_id="ms3ae",
        entry_prefix="pk",
        last_updated_at=_utc(),
    )
    with pytest.raises(InvariantViolation) as exc_info:
        validate_schema_sync(meta)
    assert "0.9" in str(exc_info.value)
    assert SCHEMA_VERSION in str(exc_info.value)
    assert "migration" in str(exc_info.value).lower()


def test_schema_sync_accepts_explicit_role_version():
    """For testing scenarios where role's schema differs from package SCHEMA_VERSION."""
    meta = StoreMetadata(
        schema_version="2.5",
        agent_id="gaston",
        human_id="ms3ae",
        entry_prefix="pk",
        last_updated_at=_utc(),
    )
    validate_schema_sync(meta, role_schema_version="2.5")  # should not raise


# Integration sanity check ────────────────────────────────────────────────


def test_end_to_end_dedup_then_promote():
    """Composite: a duplicate write triggers find_duplicate, then promote_confidence."""
    existing = _entry(entry_id="dk-0001", confidence="pending")
    new = _entry(entry_id="dk-0099")  # same category/tags/source_type
    match = find_duplicate(new, [existing])
    assert match is not None
    promoted = promote_confidence(match)
    assert promoted.confidence == "confirmed"
