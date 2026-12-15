"""Prompts for agentic platforms (ADR 0008): per skill × platform, and per MCP profile (the agent).

The draft comes from the methodology's templates filled with the skill's or the profile's data, with no
LLM call. A person's text is stored locked and no template overwrites it until they restore the draft.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import cast, literal, or_, select
from sqlalchemy.orm import Session

from skillsgen.domain.models import (
    McpProfile,
    NodeStatus,
    PlatformPrompt,
    Section,
    Skill,
    SkillNodeLink,
    SkillStatus,
    TaxonomyNode,
    node_code_is,
)
from skillsgen.domain.schemas import Condition, RuleStructure
from skillsgen.mcp.profiles import effective_tools
from skillsgen.methodology import Methodology
from skillsgen.platform_prompts.render import render
from skillsgen.skills import slugify
from skillsgen.skills.repository import load_skill_document


class NotFoundError(LookupError):
    pass


@dataclass
class PromptView:
    platform: str
    label: str
    text: str
    locked: bool  # the user's text; False = draft from the template
    paste_hint: str
    updated_by: str | None = None
    updated_at: datetime | None = None


def _spec(m: Methodology) -> dict[str, Any]:
    return m.platform_prompts


def skill_platforms(m: Methodology) -> dict[str, str]:
    return dict(_spec(m).get("platforms", {}))


def agent_platform(profile: McpProfile, m: Methodology) -> str:
    return str(_spec(m).get("profile_platforms", {}).get(profile.platform, "generic"))


def _template(m: Methodology, scope: str, lang: str) -> str:
    if m.base_dir is None:
        raise RuntimeError("Methodology loaded without base_dir: templates unavailable")
    paths = _spec(m)["templates"][scope]
    return (m.base_dir / str(paths.get(lang, paths[m.language]))).read_text(encoding="utf-8")


def _hint(m: Methodology, scope: str, platform: str) -> str:
    return str(_spec(m).get("paste_hint", {}).get(scope, {}).get(platform, "")).strip()


def _platform_flags(platform: str, all_platforms: list[str]) -> dict[str, bool]:
    return {p: p == platform for p in [*all_platforms, "generic"]}


# ---------------------------------------------------------------------------------------------- skills
def _fields(cond: Condition | None, out: list[str]) -> None:
    if cond is None:
        return
    if cond.field and cond.field not in out:
        out.append(cond.field)
    for child in [*(cond.all or []), *(cond.any or []), cond.not_]:
        _fields(child, out)


def rule_facts(session: Session, skill: Skill) -> list[str]:
    """The facts the skill's structured rules look at: what an agent must pass to get_applicable_rules."""
    facts: list[str] = []
    for el in load_skill_document(session, skill).elements:
        if el.section is not Section.RULES or not el.structured:
            continue
        try:
            rule = RuleStructure.model_validate(el.structured)
        except ValueError:
            continue
        _fields(rule.condition, facts)
        facts.extend(f for f in rule.required_facts if f not in facts)
    return facts


def _process_path(session: Session, skill: Skill) -> str:
    node_id = session.scalar(
        select(SkillNodeLink.node_id).where(
            SkillNodeLink.skill_id == skill.id, SkillNodeLink.role == "primary"
        )
    )
    node = session.get(TaxonomyNode, node_id) if node_id else None
    names: list[str] = []
    while node is not None:
        names.insert(0, node.name)
        node = session.get(TaxonomyNode, node.parent_id) if node.parent_id else None
    return " › ".join(names)


def _skill(session: Session, code: str) -> Skill:
    skill = session.scalar(select(Skill).where(Skill.code == code))
    if skill is None or skill.status is SkillStatus.DEPRECATED:
        raise NotFoundError(f"Skill {code} not found")
    return skill


def draft_skill_prompt(session: Session, skill: Skill, platform: str, m: Methodology, lang: str) -> str:
    facts = rule_facts(session, skill)
    # the document holds only the active elements
    has_rules = any(el.section is Section.RULES for el in load_skill_document(session, skill).elements)
    values: dict[str, Any] = {
        "code": skill.code,
        "title": skill.title,
        "trigger": skill.trigger_description,
        "process": _process_path(session, skill),
        "facts": ", ".join(facts),
        "has_facts": bool(facts),
        "has_rules": has_rules,
        "execute": skill.usage_execute,
        "validate_action": skill.usage_validate_action,
        "validate_output": skill.usage_validate_output,
        **_platform_flags(platform, list(skill_platforms(m))),
    }
    return render(_template(m, "skill", lang), values)


def skill_prompts(session: Session, code: str, m: Methodology, lang: str = "it") -> list[PromptView]:
    skill = _skill(session, code)
    saved = {
        p.platform: p
        for p in session.scalars(select(PlatformPrompt).where(PlatformPrompt.skill_id == skill.id))
    }
    out = []
    for platform, label in skill_platforms(m).items():
        row = saved.get(platform)
        locked = row is not None and row.locked
        out.append(
            PromptView(
                platform=platform,
                label=label,
                text=row.text
                if row is not None and locked
                else draft_skill_prompt(session, skill, platform, m, lang),
                locked=locked,
                paste_hint=_hint(m, "skill", platform),
                updated_by=row.updated_by if locked and row is not None else None,
                updated_at=row.updated_at if locked and row is not None else None,
            )
        )
    return out


def _save(
    session: Session,
    tenant_id: UUID,
    m: Methodology,
    user: str,
    *,
    platform: str,
    text: str | None,
    skill: Skill | None = None,
    profile: McpProfile | None = None,
) -> None:
    """text = None restores the template draft (the row stays, unlocked)."""
    if skill is not None:
        stmt = select(PlatformPrompt).where(
            PlatformPrompt.skill_id == skill.id, PlatformPrompt.platform == platform
        )
    elif profile is not None:
        stmt = select(PlatformPrompt).where(PlatformPrompt.profile_id == profile.id)
    else:
        raise ValueError("A prompt belongs to a skill or to a profile")
    row = session.scalar(stmt)
    if row is None:
        if text is None:
            return
        row = PlatformPrompt(
            tenant_id=tenant_id,
            skill_id=skill.id if skill else None,
            profile_id=profile.id if profile else None,
            platform=platform,
        )
        session.add(row)
    row.platform = platform
    row.locked = text is not None
    if text is not None:
        row.text = text.strip() + "\n"
    row.updated_by = user
    row.methodology_version = m.version
    session.flush()


def set_skill_prompt(
    session: Session, tenant_id: UUID, code: str, platform: str, text: str | None, m: Methodology, user: str
) -> None:
    if platform not in skill_platforms(m):
        raise NotFoundError(f"Platform {platform} not found")
    if text is not None and not text.strip():
        raise ValueError("Il prompt è vuoto: per tornare alla bozza usa «Ripristina bozza»")
    _save(session, tenant_id, m, user, platform=platform, text=text, skill=_skill(session, code))


# ---------------------------------------------------------------------------------------------- agents
def _profile(session: Session, profile_id: UUID) -> McpProfile:
    profile = session.get(McpProfile, profile_id)
    if profile is None:
        raise NotFoundError(f"Profile {profile_id} not found")
    return profile


def _profile_skills(session: Session, profile: McpProfile) -> list[Skill]:
    visible = [
        SkillStatus.PUBLISHED,
        *([SkillStatus.DRAFT, SkillStatus.REVIEW] if profile.include_drafts else []),
    ]
    stmt = (
        select(Skill)
        .join(SkillNodeLink, (SkillNodeLink.skill_id == Skill.id) & (SkillNodeLink.role == "primary"))
        .join(TaxonomyNode, TaxonomyNode.id == SkillNodeLink.node_id)
        .where(Skill.status.in_(visible), Skill.merged_into_id.is_(None))
        .order_by(TaxonomyNode.path, Skill.code)
    )
    if profile.scope_node_codes:
        roots = list(
            session.scalars(select(TaxonomyNode.path).where(node_code_is(*profile.scope_node_codes)))
        )
        stmt = (
            stmt.where(
                or_(*[TaxonomyNode.path.op("<@")(cast(literal(p), TaxonomyNode.path.type)) for p in roots])
            )
            if roots
            else stmt.where(literal(False))
        )
    return list(session.scalars(stmt))


def draft_agent_prompt(session: Session, profile: McpProfile, m: Methodology, lang: str) -> str:
    tools = effective_tools(profile, m)
    skills = _profile_skills(session, profile)
    limit = int(_spec(m).get("agent_skill_list_max", 40))
    marks = {
        "it": ("valida l'azione", "valida l'output", "solo validazione"),
        "en": ("validate the action", "validate the output", "validation only"),
    }.get(lang, ("valida l'azione", "valida l'output", "solo validazione"))

    def line(sk: Skill) -> str:
        tags = [
            *([marks[2]] if not sk.usage_execute else []),
            *([marks[0]] if sk.usage_validate_action else []),
            *([marks[1]] if sk.usage_validate_output else []),
        ]
        return f"- {sk.code} · {sk.title}" + (f" ({', '.join(tags)})" if tags else "")

    scope_nodes = (
        list(
            session.scalars(
                select(TaxonomyNode).where(
                    node_code_is(*profile.scope_node_codes), TaxonomyNode.status == NodeStatus.ACTIVE
                )
            )
        )
        if profile.scope_node_codes
        else []
    )
    values: dict[str, Any] = {
        "profile": profile.name,
        "description": profile.description.strip(),
        "has_description": bool(profile.description.strip()),
        "server": "skills-" + slugify(profile.name),
        "scope": "; ".join(f"{n.code} {n.name}" for n in scope_nodes),
        "has_scope": bool(scope_nodes),
        "skills": "\n".join(line(sk) for sk in skills[:limit]),
        "has_skills": bool(skills),
        "more_skills": max(0, len(skills) - limit),
        "has_more": len(skills) > limit,
        "has_validation": any(sk.usage_validate_action or sk.usage_validate_output for sk in skills),
        "tools": ", ".join(tools),
        "can_find": "find_skills" in tools,
        "can_browse": "browse_taxonomy" in tools,
        "can_rules": "get_applicable_rules" in tools,
        "can_report": "report_skill_outcome" in tools,
        **_platform_flags(agent_platform(profile, m), list(skill_platforms(m))),
    }
    return render(_template(m, "agent", lang), values)


def agent_prompt(session: Session, profile_id: UUID, m: Methodology, lang: str = "it") -> PromptView:
    profile = _profile(session, profile_id)
    platform = agent_platform(profile, m)
    row = session.scalar(select(PlatformPrompt).where(PlatformPrompt.profile_id == profile.id))
    locked = row is not None and row.locked
    return PromptView(
        platform=platform,
        label=skill_platforms(m).get(platform, profile.platform),
        text=row.text if row is not None and locked else draft_agent_prompt(session, profile, m, lang),
        locked=locked,
        paste_hint=_hint(m, "agent", platform),
        updated_by=row.updated_by if locked and row is not None else None,
        updated_at=row.updated_at if locked and row is not None else None,
    )


def set_agent_prompt(
    session: Session, tenant_id: UUID, profile_id: UUID, text: str | None, m: Methodology, user: str
) -> None:
    if text is not None and not text.strip():
        raise ValueError("Il prompt è vuoto: per tornare alla bozza usa «Ripristina bozza»")
    profile = _profile(session, profile_id)
    _save(session, tenant_id, m, user, platform=agent_platform(profile, m), text=text, profile=profile)
