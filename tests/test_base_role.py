"""Tests for xmmersia_role_core.base."""

import pytest

from xmmersia_role_core.access import SingleHumanRule
from xmmersia_role_core.base import BaseRole
from xmmersia_role_core.binding import Binding


def _binding() -> Binding:
    return Binding(agent_id="gaston", human_id="ms3ae")


def test_base_role_cannot_be_instantiated_directly():
    """BaseRole is abstract; instantiation must fail."""
    with pytest.raises(TypeError):
        BaseRole(binding=_binding(), access_rule=SingleHumanRule(binding=_binding()))  # type: ignore[abstract]


class _StubRole(BaseRole):
    """Minimal concrete subclass for testing the base contract."""

    @property
    def skills(self):
        return {"chat": object()}

    @property
    def schema(self):
        return dict  # placeholder type — sub-phase 1.3 supplies a real model

    @property
    def storage(self):
        return None  # placeholder — sub-phase 1.4 supplies a real adapter


def test_concrete_role_constructs_and_exposes_binding():
    binding = _binding()
    rule = SingleHumanRule(binding=binding)
    role = _StubRole(binding=binding, access_rule=rule)
    assert role.binding == binding


def test_concrete_role_exposes_access_rule():
    binding = _binding()
    rule = SingleHumanRule(binding=binding)
    role = _StubRole(binding=binding, access_rule=rule)
    assert role.access_rule is rule


def test_concrete_role_exposes_abstract_properties():
    binding = _binding()
    rule = SingleHumanRule(binding=binding)
    role = _StubRole(binding=binding, access_rule=rule)
    assert "chat" in role.skills
    assert role.schema is dict
    assert role.storage is None


def test_concrete_role_admits_bound_human():
    binding = _binding()
    rule = SingleHumanRule(binding=binding)
    role = _StubRole(binding=binding, access_rule=rule)
    assert role.admits("ms3ae") is True
    assert role.admits("jjones") is False


def test_concrete_role_constructor_is_keyword_only():
    """Calling with positional args should fail — the constructor enforces kwargs."""
    binding = _binding()
    rule = SingleHumanRule(binding=binding)
    with pytest.raises(TypeError):
        _StubRole(binding, rule)  # type: ignore[misc]
