"""BaseRole — the abstract contract every Xmmersia role implements.

A *Role* is the third Core layer of Xmmersia, alongside AgentCore (what an
agent is) and HubCore (where an agent meets humans). A Role answers the
question neither answers: *what does an agent do, and for whom?*

Every concrete role bundles five things (the Five Anatomy Parts):

1. **Skills bundle** — the set of capabilities the role exposes.
2. **Knowledge schema** — the typed shape of any knowledge the role stores.
3. **Storage adapter** — the backend that persists the role's knowledge.
4. **Binding** — the {agent_id, human_id} this role instance serves.
5. **Hub contract** — the access rule that protects the hub the role lives in.

`BaseRole` is the abstract base class that defines this contract. It does
not import from the `personal_assistant` subpackage — concrete roles live
there (or in future sibling subpackages) and inherit from this class. The
class is deliberately lightweight: it stores the binding and the access
rule, and exposes abstract properties for the three things every concrete
role must implement.

Skills, schema, and storage adapter are exposed as abstract *properties*
rather than constructor arguments because their concrete types differ per
role and are best supplied by the subclass at the point where their types
are known.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from xmmersia_role_core.access import AccessRule
from xmmersia_role_core.binding import Binding


class BaseRole(ABC):
    """Abstract contract every Xmmersia role implements.

    Concrete subclasses fill in the three abstract properties (`skills`,
    `schema`, `storage`) with the types appropriate for that role. The
    binding and access rule are stored on the base class because their
    types are universal.

    Parameters
    ----------
    binding:
        The {agent_id, human_id} this role instance is bound to.
    access_rule:
        The hub-contract rule that decides who may interact with the role.
        Typically `SingleHumanRule(binding=binding)` for personal-assistant
        style roles; other rule types apply for shared or public roles.
    """

    def __init__(self, *, binding: Binding, access_rule: AccessRule) -> None:
        self._binding = binding
        self._access_rule = access_rule

    @property
    def binding(self) -> Binding:
        """The {agent_id, human_id} this role serves."""
        return self._binding

    @property
    def access_rule(self) -> AccessRule:
        """The hub-contract rule for this role."""
        return self._access_rule

    @property
    @abstractmethod
    def skills(self) -> Any:
        """The skills bundle this role exposes.

        Concrete roles tighten the return type to their actual skills
        container (e.g. a dataclass, a dict of skill instances, a custom
        SkillsBundle). The base class deliberately uses `Any` because
        AgentCore's BaseSkill type is not yet imported by RoleCore.
        """

    @property
    @abstractmethod
    def schema(self) -> Any:
        """The Pydantic model class describing the role's knowledge entries.

        Concrete roles return the actual model class (e.g.
        `PAKnowledgeEntry`). The base class uses `Any` because the schema
        type is per-role.
        """

    @property
    @abstractmethod
    def storage(self) -> Any:
        """The storage adapter persisting this role's knowledge.

        Concrete roles tighten the return type to their actual
        StorageAdapter implementation. The base class uses `Any` because
        the StorageAdapter ABC is not introduced until sub-phase 1.4.
        """

    def admits(self, human_id: str) -> bool:
        """Convenience: does this role's access rule admit the given human_id?

        Equivalent to ``self.access_rule.admits(human_id)`` for rule types
        that support it. For rule types that do not (or that require richer
        context), consumers should query the rule directly. This shortcut
        exists because the single-human case is overwhelmingly common.
        """
        # Delegate to the rule. SingleHumanRule has admits(human_id);
        # other rule types may not, in which case this raises AttributeError
        # and the consumer should call the rule directly with the right args.
        return self._access_rule.admits(human_id)  # type: ignore[union-attr]
