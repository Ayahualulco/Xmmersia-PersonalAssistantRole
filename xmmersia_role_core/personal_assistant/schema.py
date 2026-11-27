"""PA knowledge entry schema — Pydantic models with confidence lifecycle, conversation_id, tags, supersede chains.

This module defines the typed shape of everything PersonalAssistantRole stores.
The shape is the contract between skills (which produce entries) and storage
(which persists them). Both sides import these models; nothing else does.

Two top-level models:

- ``KnowledgeEntry`` — the atomic unit of stored knowledge. Every entry has
  the same shape regardless of source (chat, document, URL, email, manual).
- ``StoreMetadata`` — the per-store header (one ``meta.json`` per role
  instance) tracking schema version, entry count, last sequence number, and
  the role/binding the store belongs to.

Schema-version sync is enforced in ``invariants.validate_schema_sync``. The
constant ``SCHEMA_VERSION`` defined here is the single source of truth.

Categories are the eleven Diana converged on after seven weeks. They are
``Literal``-typed so the schema rejects unknown categories at validation
time; adding a category is a code change to RoleCore, not a per-instance
configuration.

Source types are similarly closed: chat, document, url, email, manual.
This makes the dedup invariant meaningful — a closed enum lets dedup reason
about whether two entries came from the same channel.

Confidence has three states: pending, confirmed, superseded. Lifecycle is
``pending → confirmed`` (via reaffirmation) and ``pending → superseded`` or
``confirmed → superseded`` (via newer entry replacing older). Promotion is
handled in ``invariants.promote_confidence``; this module only declares
the type.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


SCHEMA_VERSION: str = "1.0"
"""The current PA schema version. Stamped on every store at write-time and
checked on every read. A mismatch raises in ``validate_schema_sync``."""


# Closed enums — codifying decisions taken in design.

Category = Literal[
    "people",
    "processes",
    "events",
    "resources",
    "policies",
    "partnerships",
    "history",
    "tips",
    "vocabulary",
    "goals",
    "projects",
]
"""The eleven categories every PA knowledge entry uses. Hard-coded in the
library; per-instance category lists are not allowed. If a future role needs
different categories, that is evidence it should be a different role, not a
configurable PersonalAssistantRole."""

Confidence = Literal["pending", "confirmed", "superseded"]
"""Confidence lifecycle states. ``pending`` on first write, ``confirmed`` on
reaffirmation by dedup, ``superseded`` when replaced by a newer entry."""

SourceType = Literal["chat", "document", "url", "email", "manual"]
"""The five channels through which knowledge enters the store. Closed enum
because the dedup invariant uses ``source.type`` as part of its equivalence
test."""


# ENTRY_ID_PATTERN — used by the field_validator on KnowledgeEntry.entry_id.
# At least four digits, no upper bound: StoreMetadata.entry_count is unbounded,
# so a fixed width would refuse the 10,000th entry. Zero-padded four-digit ids
# (pk-0001) stay valid.
ENTRY_ID_PATTERN: re.Pattern[str] = re.compile(r"^[a-z]{1,3}-\d{4,}$")


class Source(BaseModel):
    """Where a knowledge entry came from.

    Attributes
    ----------
    type:
        The channel (closed enum, see ``SourceType``).
    context:
        Short human-readable description of the source ("April 23 chat with
        Marc", "Marc's CV", "OL-E specification doc"). Free text.
    ref:
        Optional stable identifier (URL, document path, message id). May be
        ``None`` when the source has no addressable identifier (e.g. a chat
        where the conversation_id alone suffices).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    type: SourceType = Field(description="Channel through which the entry entered the store.")
    context: str = Field(min_length=1, description="Short human-readable description.")
    ref: Optional[str] = Field(default=None, description="Optional stable reference (URL, doc path, message id).")


class KnowledgeEntry(BaseModel):
    """A single piece of stored knowledge.

    Every entry has this shape regardless of which skill produced it. Fields
    that future storage tiers will need (``embedding``, ``chunks``) are
    declared here so we never have to migrate the schema when those tiers
    arrive — they are simply ``None`` until a tier-2/3 indexer fills them.

    The model is **not** frozen because invariant functions return updated
    copies via ``model_copy(update=...)`` rather than mutating in place.
    Concrete callers should treat instances as immutable by convention; the
    storage adapter never mutates an entry it has read.

    Attributes
    ----------
    entry_id:
        Stable identifier of form ``<1-3 lowercase letters>-<counter of 4+ digits>``.
        Validated by the regex ``ENTRY_ID_PATTERN``. The prefix is configured
        per role instance; the counter is per-store and monotonic.
    created_at, last_updated_at:
        ISO-8601 UTC timestamps. ``created_at`` is set on first write and
        never changes. ``last_updated_at`` advances on confidence promotion,
        on dedup-detected reaffirmation, and on supersede.
    conversation_id:
        Always non-null — enforced by the schema and again by the
        ``propagate_conversation_id`` invariant in storage.
    source:
        See ``Source``.
    category:
        One of the eleven hard-coded categories.
    tags:
        List of canonicalized tag strings. Storage canonicalizes via
        ``invariants.canonicalize_tags`` before persisting, so any
        well-formed entry coming back from storage already has canonical
        tags.
    title:
        Short human-readable title. Used in dedup as a debugging hint, not
        as part of the equivalence test.
    content:
        The actual knowledge, in prose. The fact, the description, the
        observation — whatever the human said.
    confidence:
        See ``Confidence``.
    supersedes:
        ``entry_id`` of the entry this entry replaces, or ``None``. When
        non-null, the older entry's confidence is set to ``superseded`` by
        the storage adapter.
    related_to:
        List of other ``entry_id`` strings this entry references. Free-form
        relationships; not used by any invariant. Helpful for navigation in
        a future Knowledge Browser.
    embedding, chunks:
        Tier-2 / tier-3 fields. Reserved space for pgvector and LlamaIndex.
        Stay ``None`` until a future indexer populates them.
    """

    model_config = ConfigDict(extra="forbid")

    entry_id: str = Field(description="Stable id of form '<1-3 lowercase letters>-<counter of 4+ digits>'.")
    created_at: datetime = Field(description="UTC timestamp of first write.")
    last_updated_at: datetime = Field(description="UTC timestamp of most recent update.")
    conversation_id: str = Field(min_length=1, description="The conversation this entry was extracted from. Always non-null.")
    source: Source = Field(description="Where the entry came from.")
    category: Category = Field(description="One of the eleven canonical categories.")
    tags: list[str] = Field(default_factory=list, description="Canonicalized tag list (pre-canonicalized by storage).")
    title: str = Field(min_length=1, description="Short human-readable title.")
    content: str = Field(min_length=1, description="The actual knowledge, in prose.")
    confidence: Confidence = Field(default="pending", description="Confidence lifecycle state.")
    supersedes: Optional[str] = Field(default=None, description="entry_id this entry replaces, or None.")
    related_to: list[str] = Field(default_factory=list, description="Other entry_ids referenced.")
    embedding: Optional[list[float]] = Field(default=None, description="Tier-2 reserved.")
    chunks: Optional[list[dict]] = Field(default=None, description="Tier-3 reserved.")

    @field_validator("entry_id")
    @classmethod
    def _validate_entry_id(cls, v: str) -> str:
        if not ENTRY_ID_PATTERN.match(v):
            raise ValueError(
                f"entry_id must match pattern '<1-3 lowercase letters>-<counter of 4+ digits>'; got {v!r}"
            )
        return v

    @field_validator("supersedes")
    @classmethod
    def _validate_supersedes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not ENTRY_ID_PATTERN.match(v):
            raise ValueError(
                f"supersedes must be a valid entry_id or None; got {v!r}"
            )
        return v

    @field_validator("created_at", "last_updated_at")
    @classmethod
    def _require_utc(cls, v: datetime) -> datetime:
        # Accept any UTC-equivalent offset; reject naive datetimes only.
        if v.tzinfo is None:
            raise ValueError("timestamps must be timezone-aware UTC datetimes")
        return v


class StoreMetadata(BaseModel):
    """The per-store header. One ``meta.json`` per ``<agent_id>/<human_id>/`` root.

    Tracks the store's schema version (used by the schema-sync invariant),
    the binding the store belongs to, the entry counter (used to mint the
    next ``entry_id``), and the role's configured ``entry_prefix``.

    Attributes
    ----------
    schema_version:
        The schema this store was last written under. Compared against
        ``SCHEMA_VERSION`` on every read by ``validate_schema_sync``.
    agent_id, human_id:
        The Binding pair this store serves. Storage refuses to read a store
        whose binding does not match the role's binding.
    entry_prefix:
        The 1-3 lowercase letter prefix used to mint entry ids in this
        store. Validated against ``r'^[a-z]{1,3}$'``.
    entry_count:
        Monotonic counter. Advances on every successful write (not on
        reaffirmation, which updates an existing entry without creating a
        new one).
    last_updated_at:
        UTC timestamp of most recent write. Used by storage for diagnostics.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(description="The schema version this store was last written under.")
    agent_id: str = Field(min_length=1, description="The bound agent's id.")
    human_id: str = Field(min_length=1, description="The bound human's id.")
    entry_prefix: str = Field(description="1-3 lowercase letters prepended to every entry id.")
    entry_count: int = Field(default=0, ge=0, description="Monotonic counter; advances on each new entry.")
    last_updated_at: datetime = Field(description="UTC timestamp of most recent write.")

    @field_validator("entry_prefix")
    @classmethod
    def _validate_prefix(cls, v: str) -> str:
        if not re.match(r"^[a-z]{1,3}$", v):
            raise ValueError(
                f"entry_prefix must be 1-3 lowercase letters; got {v!r}"
            )
        return v

    @field_validator("schema_version")
    @classmethod
    def _validate_schema_version(cls, v: str) -> str:
        # Allow only plain semver-ish values like "1.0", "1.1", "2.0".
        if not re.match(r"^\d+\.\d+$", v):
            raise ValueError(
                f"schema_version must be of form 'major.minor'; got {v!r}"
            )
        return v

    @field_validator("last_updated_at")
    @classmethod
    def _require_utc(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("last_updated_at must be timezone-aware UTC datetime")
        return v
