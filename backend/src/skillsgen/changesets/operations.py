"""Operation types. Every change to taxonomy or skills is one of these, inside a Changeset."""

from enum import StrEnum


class OpType(StrEnum):
    # taxonomy
    CREATE_NODE = "create_node"
    UPDATE_NODE = "update_node"
    RENAME_NODE = "rename_node"  # old name becomes NodeAlias(reason=former_name)
    MOVE_NODE = "move_node"  # change parent and level; id unchanged
    MERGE_NODES = "merge_nodes"  # source gets status=merged + merged_into_id (redirect)
    SPLIT_NODE = "split_node"
    DEPRECATE_NODE = "deprecate_node"  # "delete": the node and its branch leave the taxonomy, ids kept
    # skills
    CREATE_SKILL = "create_skill"
    UPDATE_SKILL = "update_skill"
    LINK_SKILL_NODE = "link_skill_node"
    MERGE_SKILLS = "merge_skills"
    SPLIT_SKILL = "split_skill"
    DEPRECATE_SKILL = "deprecate_skill"  # "delete": hidden everywhere, history kept, code never reused
    # elements
    ADD_ELEMENT = "add_element"
    UPDATE_ELEMENT = "update_element"
    SUGGEST_ELEMENT_CHANGE = "suggest_element_change"  # for locked elements: never applied automatically
    DEPRECATE_ELEMENT = "deprecate_element"
    UPDATE_ELEMENT_SOURCE = "update_element_source"
    FLAG_CONFLICT = "flag_conflict"
    # entities
    UPSERT_ENTITY = "upsert_entity"
    LINK_ENTITY = "link_entity"
