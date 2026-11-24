"""Five Core invariants enforced on every PA write — confidence, dedup/supersede, conversation_id, tags, schema sync.

These are pure functions. They do not touch storage, do not call the network,
do not mutate global state. The storage adapter (sub-phase 1.4) calls them
on every write. This separation makes them testable in isolation and lets
storage stay focused on persistence.

Each invariant corresponds to a specific failure mode Diana exhibited during
her first seven weeks of operation. They are not abstractions; they are
scar tissue made into code.

Public functions
----------------
- ``canonicalize_tags(tags, vocabulary)`` — mechanical normalization plus
  vocabulary-driven synonym mapping.
- ``load_default_vocabulary()`` — load the bundled default vocabulary.
- ``merge_vocabularies(default, overlay)`` — overlay-on-default merge.
- ``find_duplicate(new_entry, existing_entries)`` — strict equivalence check
  for dedup.
- ``promote_confidence(existing_entry)`` — pending → confirmed on
  reaffirmation.
- ``propagate_conversation_id(entry_data, conversation_id)`` — stamp
  conversation_id on entry-being-built.
- ``validate_schema_sync(store_metadata, role_schema_version)`` — raise on
  version mismatch.

Public exception
----------------
- ``InvariantViolation`` — raised by validators when a precondition fails.
"""

from __future__ import annotations

import importlib.resources as importlib_resources
import re
from typing import Optional

import yaml

from xmmersia_role_core.personal_assistant.schema import (
    SCHEMA_VERSION,
    KnowledgeEntry,
    StoreMetadata,
)


# Sentinel exception so storage and skills can catch it specifically.
class InvariantViolation(Exception):
    """Raised when a Core invariant precondition is not satisfied."""


# ─── Tag canonicalization ─────────────────────────────────────────────────

# Mechanical normalization: lowercase, strip, internal-whitespace-to-dashes,
# collapse repeated dashes.
_WHITESPACE_RUN = re.compile(r"\s+")
_DASH_RUN = re.compile(r"-{2,}")


def _mechanical_normalize(tag: str) -> str:
    """Apply lowercase + strip + whitespace-to-dashes + collapse-dashes.

    This is the deterministic floor of canonicalization. It runs first,
    before any vocabulary lookup, so the vocabulary keys can be specified
    in their already-normalized form.
    """
    if not isinstance(tag, str):
        raise InvariantViolation(f"tag must be str; got {type(tag).__name__}")
    out = tag.strip().lower()
    out = _WHITESPACE_RUN.sub("-", out)
    out = _DASH_RUN.sub("-", out)
    out = out.strip("-")
    return out


def canonicalize_tags(
    tags: list[str],
    vocabulary: Optional[dict[str, str]] = None,
) -> list[str]:
    """Canonicalize a list of raw tag strings.

    Pipeline:
      1. mechanical normalization (lowercase, strip, whitespace-to-dashes,
         collapse-dashes, strip leading/trailing dashes)
      2. vocabulary lookup (if a vocabulary is provided; passes through
         unchanged otherwise)
      3. dedupe while preserving first-seen order, then alphabetical sort

    Empty strings (post-normalization) are dropped silently. Whitespace-only
    inputs become empty strings and are dropped.

    Parameters
    ----------
    tags:
        Raw tag strings. May contain duplicates, mixed case, whitespace.
    vocabulary:
        Optional flat dict of ``synonym → canonical``. Keys must already be
        in mechanical-normalized form (the function does **not** normalize
        the keys for you; that is the vocabulary author's responsibility).

    Returns
    -------
    A new list of canonical tags, alphabetically sorted, no duplicates.
    """
    if not isinstance(tags, list):
        raise InvariantViolation(f"tags must be a list; got {type(tags).__name__}")
    vocab = vocabulary or {}
    seen: set[str] = set()
    out: list[str] = []
    for raw in tags:
        normalized = _mechanical_normalize(raw)
        if not normalized:
            continue
        canonical = vocab.get(normalized, normalized)
        if canonical in seen:
            continue
        seen.add(canonical)
        out.append(canonical)
    return sorted(out)


def load_default_vocabulary() -> dict[str, str]:
    """Load the bundled default vocabulary from package data.

    Returns the YAML content as a flat dict. Raises ``InvariantViolation``
    if the file is missing, malformed, or contains non-string values.
    """
    try:
        files = importlib_resources.files("xmmersia_role_core.personal_assistant.data")
        text = (files / "default_vocabulary.yaml").read_text(encoding="utf-8")
    except (FileNotFoundError, ModuleNotFoundError) as exc:
        raise InvariantViolation(f"default vocabulary not found: {exc}") from exc

    try:
        loaded = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        raise InvariantViolation(f"default vocabulary is malformed YAML: {exc}") from exc

    if not isinstance(loaded, dict):
        raise InvariantViolation(
            f"default vocabulary must be a YAML mapping; got {type(loaded).__name__}"
        )

    for k, v in loaded.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise InvariantViolation(
                "default vocabulary keys and values must all be strings"
            )

    return dict(loaded)


def merge_vocabularies(
    default: dict[str, str],
    overlay: Optional[dict[str, str]],
) -> dict[str, str]:
    """Merge a per-instance overlay onto the default vocabulary.

    Per-instance entries override defaults on key collision. Returns a new
    dict; neither input is mutated.

    The overlay's keys are not auto-normalized — if you want
    ``"Student Advisory Board"`` in your vocabulary, you provide
    ``"student-advisory-board"`` as the key. This matches the contract of
    ``canonicalize_tags``, which expects vocabulary keys to be in
    mechanical-normalized form.
    """
    if overlay is None:
        return dict(default)
    if not isinstance(overlay, dict):
        raise InvariantViolation(
            f"vocabulary overlay must be a dict; got {type(overlay).__name__}"
        )
    for k, v in overlay.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise InvariantViolation("vocabulary keys and values must be strings")
    return {**default, **overlay}


# ─── Dedup ────────────────────────────────────────────────────────────────


def find_duplicate(
    new_entry: KnowledgeEntry,
    existing_entries: list[KnowledgeEntry],
) -> Optional[KnowledgeEntry]:
    """Strict-equivalence dedup for a candidate write.

    Two entries are duplicates iff:
      - same ``category``, AND
      - same canonical ``tags`` (set equality after sorting), AND
      - same ``source.type``.

    Title and content do **not** participate in the equivalence test; this
    is intentional. Two entries with different titles but the same
    (category, tags, source-type) signature are the same fact phrased
    differently — exactly the SAB-membership case Diana exhibited.

    Returns the existing duplicate if found, ``None`` otherwise. If multiple
    existing entries match, returns the most recently updated one (so
    promote_confidence advances the freshest entry).

    Superseded entries are never returned: a fact that was replaced is not
    live, so a re-assertion of it must not be folded into the dead row.

    An untagged entry is never matchable: with no tags, the signature
    collapses to (category, source-type), which unrelated facts share.
    """
    if not isinstance(existing_entries, list):
        raise InvariantViolation(
            f"existing_entries must be a list; got {type(existing_entries).__name__}"
        )
    if not new_entry.tags:
        return None
    new_tags = tuple(sorted(new_entry.tags))
    matches: list[KnowledgeEntry] = []
    for existing in existing_entries:
        if existing.confidence == "superseded":
            continue
        if existing.category != new_entry.category:
            continue
        if existing.source.type != new_entry.source.type:
            continue
        if tuple(sorted(existing.tags)) != new_tags:
            continue
        matches.append(existing)
    if not matches:
        return None
    # Return the most recently updated match.
    matches.sort(key=lambda e: e.last_updated_at, reverse=True)
    return matches[0]


# ─── Confidence promotion ─────────────────────────────────────────────────


def promote_confidence(existing_entry: KnowledgeEntry) -> KnowledgeEntry:
    """Promote an entry's confidence one step on reaffirmation.

    Rules:
      - ``pending`` → ``confirmed`` (the reaffirmation case)
      - ``confirmed`` stays ``confirmed`` (already at terminal-by-promotion)
      - ``superseded`` stays ``superseded`` (terminal; cannot be promoted)

    Returns a **new** ``KnowledgeEntry`` with promoted confidence (and
    bumped ``last_updated_at`` if the state changed). The input entry is
    not mutated.

    Reaffirmation here means: storage detected via ``find_duplicate`` that
    the new entry being written matches this existing one. The new entry
    is dropped and this existing entry's confidence is promoted instead.
    """
    if existing_entry.confidence == "pending":
        return existing_entry.model_copy(
            update={
                "confidence": "confirmed",
                "last_updated_at": _now_utc(),
            }
        )
    return existing_entry  # confirmed or superseded — no-op


# ─── conversation_id propagation ──────────────────────────────────────────


def propagate_conversation_id(
    entry_data: dict,
    conversation_id: str,
) -> dict:
    """Stamp ``conversation_id`` on an entry-being-built.

    Called by the storage adapter (and by skills constructing entries) to
    guarantee that no entry is written without a conversation_id.

    Raises ``InvariantViolation`` if ``conversation_id`` is empty or
    whitespace-only — Diana's failure was null conversation_ids on every
    entry; the schema's ``min_length=1`` plus this propagator together
    eliminate the failure mode at two levels.

    Returns a new dict with ``conversation_id`` set; does not mutate the
    input.
    """
    if not isinstance(conversation_id, str) or not conversation_id.strip():
        raise InvariantViolation(
            "conversation_id must be a non-empty, non-whitespace string"
        )
    return {**entry_data, "conversation_id": conversation_id}


# ─── Schema sync ──────────────────────────────────────────────────────────


def validate_schema_sync(
    store_metadata: StoreMetadata,
    role_schema_version: str = SCHEMA_VERSION,
) -> None:
    """Raise ``InvariantViolation`` if the store's schema version differs from the role's.

    This is the schema-as-source-of-truth invariant. Diana shipped the
    ``projects`` category in v1.3.0 but her metadata header still listed
    only ten categories — the data drifted from the code. Storage calls
    this on every read; a mismatch means the store needs migration before
    any further writes.

    The function does **not** attempt migration. Migration is a separate
    concern handled at a higher layer; the invariant's only job is to
    detect drift and refuse to proceed silently.
    """
    if store_metadata.schema_version != role_schema_version:
        raise InvariantViolation(
            f"store schema_version {store_metadata.schema_version!r} does not match "
            f"role schema_version {role_schema_version!r}; migration required before further writes"
        )


# ─── Internal helpers ─────────────────────────────────────────────────────


def _now_utc():
    """UTC datetime helper. Centralized so tests can monkey-patch if needed."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)
