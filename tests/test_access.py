"""Tests for xmmersia_role_core.access."""

import pytest
from pydantic import TypeAdapter, ValidationError

from xmmersia_role_core.access import AccessRule, SingleHumanRule
from xmmersia_role_core.binding import Binding


def _binding() -> Binding:
    return Binding(agent_id="gaston", human_id="ms3ae")


def test_single_human_rule_constructs_with_default_type():
    rule = SingleHumanRule(binding=_binding())
    assert rule.type == "single_human"
    assert rule.binding.human_id == "ms3ae"


def test_single_human_rule_admits_matching_human():
    rule = SingleHumanRule(binding=_binding())
    assert rule.admits("ms3ae") is True


def test_single_human_rule_rejects_other_humans():
    rule = SingleHumanRule(binding=_binding())
    assert rule.admits("jjones") is False
    assert rule.admits("") is False


def test_single_human_rule_is_frozen():
    rule = SingleHumanRule(binding=_binding())
    with pytest.raises(ValidationError):
        rule.binding = Binding(agent_id="diana", human_id="jjones")  # type: ignore[misc]


def test_single_human_rule_rejects_extra_fields():
    with pytest.raises(ValidationError):
        SingleHumanRule(binding=_binding(), note="extra")  # type: ignore[call-arg]


def test_access_rule_union_dispatches_on_type():
    """Validating a dict via the AccessRule union must produce the right concrete class."""
    adapter = TypeAdapter(AccessRule)
    rule = adapter.validate_python(
        {"type": "single_human", "binding": {"agent_id": "gaston", "human_id": "ms3ae"}}
    )
    assert isinstance(rule, SingleHumanRule)
    assert rule.admits("ms3ae") is True


def test_access_rule_union_rejects_unknown_type():
    adapter = TypeAdapter(AccessRule)
    with pytest.raises(ValidationError):
        adapter.validate_python(
            {"type": "cohort", "binding": {"agent_id": "gaston", "human_id": "ms3ae"}}
        )
