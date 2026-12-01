"""Changesets: the only path through which taxonomy and skills change (review, apply, rollback)."""

from skillsgen.changesets.apply import ApplyResult, apply_changeset, save_changeset
from skillsgen.changesets.builder import (
    ExistingElement,
    ExistingNode,
    ExistingSkill,
    ProposedChangeset,
    ProposedOperation,
    build_changeset,
)
from skillsgen.changesets.operations import OpType

__all__ = [
    "ApplyResult",
    "ExistingElement",
    "ExistingNode",
    "ExistingSkill",
    "OpType",
    "ProposedChangeset",
    "ProposedOperation",
    "apply_changeset",
    "build_changeset",
    "save_changeset",
]
