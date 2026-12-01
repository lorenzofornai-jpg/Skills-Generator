"""Changesets: the only path through which taxonomy and skills change (review, apply, rollback)."""

from skillsgen.changesets.apply import ApplyResult, apply_changeset, save_changeset
from skillsgen.changesets.builder import (
    ExistingElement,
    ExistingNode,
    ExistingSkill,
    ProposedChangeset,
    ProposedOperation,
    SourceContext,
    VersionContext,
    build_changeset,
)
from skillsgen.changesets.operations import OpType
from skillsgen.changesets.review import (
    ChangesetDetail,
    ChangesetView,
    OperationView,
    ReviewError,
    changeset_detail,
    decide,
    list_changesets,
    set_resolution,
)
from skillsgen.changesets.user_edits import (
    NotFoundError,
    add_element,
    deprecate_element,
    edit_element,
    edit_skill,
    rename_node,
)

__all__ = [
    "ApplyResult",
    "ChangesetDetail",
    "ChangesetView",
    "ExistingElement",
    "ExistingNode",
    "ExistingSkill",
    "NotFoundError",
    "OpType",
    "OperationView",
    "ProposedChangeset",
    "ProposedOperation",
    "ReviewError",
    "SourceContext",
    "VersionContext",
    "add_element",
    "apply_changeset",
    "build_changeset",
    "changeset_detail",
    "decide",
    "deprecate_element",
    "edit_element",
    "edit_skill",
    "list_changesets",
    "rename_node",
    "save_changeset",
    "set_resolution",
]
