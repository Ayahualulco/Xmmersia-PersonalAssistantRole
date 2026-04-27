"""Tests for xmmersia_role_core.binding."""

import pytest
from pydantic import ValidationError

from xmmersia_role_core.binding import Binding


def test_binding_constructs_with_valid_ids():
    b = Binding(agent_id="gaston", human_id="ms3ae")
    assert b.agent_id == "gaston"
    assert b.human_id == "ms3ae"


def test_binding_is_frozen():
    b = Binding(agent_id="gaston", human_id="ms3ae")
    with pytest.raises(ValidationError):
        b.agent_id = "diana"  # type: ignore[misc]


def test_binding_rejects_empty_agent_id():
    with pytest.raises(ValidationError):
        Binding(agent_id="", human_id="ms3ae")


def test_binding_rejects_empty_human_id():
    with pytest.raises(ValidationError):
        Binding(agent_id="gaston", human_id="")


def test_binding_rejects_extra_fields():
    with pytest.raises(ValidationError):
        Binding(agent_id="gaston", human_id="ms3ae", note="extra")  # type: ignore[call-arg]


def test_binding_equality_by_value():
    a = Binding(agent_id="gaston", human_id="ms3ae")
    b = Binding(agent_id="gaston", human_id="ms3ae")
    assert a == b


def test_binding_serialises_to_dict():
    b = Binding(agent_id="gaston", human_id="ms3ae")
    assert b.model_dump() == {"agent_id": "gaston", "human_id": "ms3ae"}
