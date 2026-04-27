"""Binding — metadata tying a role instance to one human.

A Binding is the atomic unit of "this role serves this person, on behalf of
this agent." It is immutable once constructed: the agent and the human are
fixed for the lifetime of the role instance. To rebind, you instantiate a
new role.

The two identifiers are deliberately untyped (plain strings) at this layer:
each hub or platform that adopts a role decides its own identity scheme
(usernames, UUIDs, email-as-id, etc.). Binding does not validate the
contents of either field beyond non-emptiness — that policing belongs to
the consuming hub.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Binding(BaseModel):
    """Immutable {agent_id, human_id} pairing for a role instance.

    Attributes
    ----------
    agent_id:
        Stable identifier of the agent carrying this role (e.g. ``"gaston"``,
        ``"diana"``). Identity scheme is determined by the agent registry the
        consuming code uses.
    human_id:
        Stable identifier of the human this role is bound to (e.g. ``"ms3ae"``,
        ``"jjones"``). Identity scheme is determined by the consuming hub.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    agent_id: str = Field(min_length=1, description="Stable identifier of the agent carrying this role.")
    human_id: str = Field(min_length=1, description="Stable identifier of the human this role is bound to.")
