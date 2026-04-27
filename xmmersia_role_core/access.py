"""AccessRule — the contract every hub uses to decide who may interact with a role.

Roles do not police access themselves. A hub asks: *for the human currently
trying to engage me, does the role's access rule admit them?* The rule
answers yes or no based on its type and payload.

`AccessRule` is a Pydantic discriminated union over the `type` field. The
first concrete rule shipped is `SingleHumanRule`, which admits exactly the
human identified by an embedded `Binding`. Future rules (cohort-based,
organization-membership-based, public) slot in as additional members of
the union without breaking existing consumers.

Consumers should always type-annotate against the union alias `AccessRule`,
never against a concrete subclass — that is the whole point of the
discriminated union.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

from xmmersia_role_core.binding import Binding


class SingleHumanRule(BaseModel):
    """Admits exactly one human, identified by the embedded Binding.

    The Binding stored here is the same Binding the role itself carries:
    one source of truth for "who is this for." A hub enforcing this rule
    checks the requesting human's id against ``binding.human_id``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    type: Literal["single_human"] = "single_human"
    binding: Binding = Field(description="The {agent_id, human_id} this rule admits.")

    def admits(self, human_id: str) -> bool:
        """Return True iff the given human_id matches this rule's binding."""
        return human_id == self.binding.human_id


# The public union alias. Consumers should annotate against this, not against
# concrete rule classes. Adding a new rule type is a matter of adding it to
# this union.
AccessRule = Annotated[
    Union[SingleHumanRule],
    Field(discriminator="type"),
]
