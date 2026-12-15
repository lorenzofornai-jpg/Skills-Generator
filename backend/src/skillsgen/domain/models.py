"""SQLAlchemy ORM: the single source of truth for persisted data (see docs/data-model.md)."""

import enum
import uuid
from datetime import datetime
from typing import Any, ClassVar

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    or_,
    select,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.types import UserDefinedType

EMBEDDING_DIM = 1024  # must match SKILLSGEN_EMBEDDING_DIM; changing it needs a migration


class Ltree(UserDefinedType[str]):
    """PostgreSQL ltree type for materialized taxonomy paths."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        return "LTREE"


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {dict[str, Any]: JSONB, list[Any]: JSONB}


class TenantScoped:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ---------------------------------------------------------------- enums


class NodeStatus(enum.StrEnum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    MERGED = "merged"


class SkillType(enum.StrEnum):
    PROCEDURAL = "procedural"
    DECISIONAL = "decisional"
    REFERENCE = "reference"
    COMPOSITE = "composite"


class SkillStatus(enum.StrEnum):
    DRAFT = "draft"
    REVIEW = "review"
    PUBLISHED = "published"
    DEPRECATED = "deprecated"


class Section(enum.StrEnum):
    SCOPE = "scope"
    PREREQUISITES = "prerequisites"
    PROCEDURE = "procedure"
    RULES = "rules"
    OUTPUTS = "outputs"
    EXCEPTIONS = "exceptions"
    CONTROLS = "controls"
    RELATED = "related"
    RESOURCES = "resources"
    GLOSSARY = "glossary"
    SUPERSEDED = "superseded"  # rules the source declares abolished: kept apart, never applied


class ElementStatus(enum.StrEnum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"


class DocType(enum.StrEnum):
    POLICY = "policy"
    SOP = "sop"
    MANUAL = "manual"
    GUIDELINE = "guideline"
    FLOWCHART = "flowchart"
    BPMN = "bpmn"
    XPDL = "xpdl"
    ARIS_AML = "aris_aml"
    ARCHITECTURE = "architecture"
    DATA_DICTIONARY = "data_dictionary"
    EVENT_LOG = "event_log"
    OTHER = "other"


class EntityKind(enum.StrEnum):
    ROLE = "role"
    SYSTEM = "system"
    KPI = "kpi"
    POLICY = "policy"
    BUSINESS_OBJECT = "business_object"
    TERM = "term"


class ChangesetOrigin(enum.StrEnum):
    UPLOAD = "upload"
    USER = "user"
    IMPROVEMENT = "improvement"
    MCP_PROPOSAL = "mcp_proposal"


class ChangesetStatus(enum.StrEnum):
    OPEN = "open"
    IN_REVIEW = "in_review"
    APPLIED = "applied"
    REJECTED = "rejected"
    ROLLED_BACK = "rolled_back"


class Risk(enum.StrEnum):
    LOW = "low"
    HIGH = "high"


class Decision(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    AUTO_APPROVED = "auto_approved"
    REJECTED = "rejected"


def _enum(e: type[enum.Enum]) -> Enum:
    return Enum(e, values_callable=lambda x: [m.value for m in x], native_enum=False, length=32)


# ---------------------------------------------------------------- taxonomy


class TaxonomyNode(TenantScoped, Base):
    __tablename__ = "taxonomy_node"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code"),
        Index("ix_taxonomy_node_path_gist", "path", postgresql_using="gist"),  # created in 0003
    )

    code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(255))
    # domain (level 1, defined by the user) | process (level 2, one per document) | subprocess
    kind: Mapped[str] = mapped_column(String(16), default="process")
    description: Mapped[str] = mapped_column(Text, default="")
    inclusion_criteria: Mapped[str] = mapped_column(Text, default="")
    exclusion_criteria: Mapped[str] = mapped_column(Text, default="")
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("taxonomy_node.id"))
    path: Mapped[str] = mapped_column(Ltree, index=True)
    depth: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[NodeStatus] = mapped_column(_enum(NodeStatus), default=NodeStatus.ACTIVE)
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("taxonomy_node.id"))
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    locked_fields: Mapped[list[Any]] = mapped_column(default=list)
    methodology_version: Mapped[str] = mapped_column(String(32))
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))

    aliases: Mapped[list["NodeAlias"]] = relationship(back_populates="node")


class NodeAlias(TenantScoped, Base):
    __tablename__ = "node_alias"

    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("taxonomy_node.id"), index=True)
    alias: Mapped[str] = mapped_column(String(255))
    # synonym | former_name | former_code (the node was moved) | merged
    reason: Mapped[str] = mapped_column(String(32), default="synonym")

    node: Mapped[TaxonomyNode] = relationship(back_populates="aliases")


def node_code_is(*codes: str) -> ColumnElement[bool]:
    """Find a node by its current code or by a code it had before being moved, so that MCP profile
    scopes and agent references keep working after a move."""
    return or_(
        TaxonomyNode.code.in_(codes),
        TaxonomyNode.id.in_(
            select(NodeAlias.node_id).where(NodeAlias.alias.in_(codes), NodeAlias.reason == "former_code")
        ),
    )


# ---------------------------------------------------------------- skills


class Skill(TenantScoped, Base):
    __tablename__ = "skill"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code"),
        Index(
            "ix_skill_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(128))  # slug, Agent Skills `name`
    title: Mapped[str] = mapped_column(String(255))
    type: Mapped[SkillType] = mapped_column(_enum(SkillType))
    status: Mapped[SkillStatus] = mapped_column(_enum(SkillStatus), default=SkillStatus.DRAFT)
    version: Mapped[str] = mapped_column(String(32), default="0.1.0")
    owner: Mapped[str] = mapped_column(String(255), default="")
    trigger_description: Mapped[str] = mapped_column(Text)
    trigger_tests: Mapped[list[Any]] = mapped_column(default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    locked_fields: Mapped[list[Any]] = mapped_column(default=list)
    # declared usage (ADR 0008): instructions for the agent, and/or a check before acting or delivering.
    # Without usage_execute the skill is not served to agents as instructions.
    usage_execute: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    usage_validate_action: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    usage_validate_output: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("skill.id"))
    methodology_version: Mapped[str] = mapped_column(String(32))
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))

    node_links: Mapped[list["SkillNodeLink"]] = relationship(back_populates="skill")
    elements: Mapped[list["SkillElement"]] = relationship(
        back_populates="skill", order_by="SkillElement.position"
    )


class SkillNodeLink(TenantScoped, Base):
    __tablename__ = "skill_node_link"
    __table_args__ = (UniqueConstraint("skill_id", "node_id"),)

    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skill.id"), index=True)
    node_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("taxonomy_node.id"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="primary")  # primary | secondary

    skill: Mapped[Skill] = relationship(back_populates="node_links")


class SkillElement(TenantScoped, Base):
    __tablename__ = "skill_element"
    __table_args__ = (
        Index(
            "ix_skill_element_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skill.id"), index=True)
    key: Mapped[str] = mapped_column(String(32))  # stable short id within the skill, e.g. R1, S3
    section: Mapped[Section] = mapped_column(_enum(Section))
    kind: Mapped[str] = mapped_column(String(32), default="item")  # step | decision | rule | item ...
    position: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text)
    structured: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # e.g. rule condition
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[ElementStatus] = mapped_column(_enum(ElementStatus), default=ElementStatus.ACTIVE)
    methodology_version: Mapped[str] = mapped_column(String(32))
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))

    skill: Mapped[Skill] = relationship(back_populates="elements")
    sources: Mapped[list["ElementSource"]] = relationship(back_populates="element")


class SkillVersion(TenantScoped, Base):
    __tablename__ = "skill_version"
    __table_args__ = (UniqueConstraint("skill_id", "version"),)

    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skill.id"), index=True)
    version: Mapped[str] = mapped_column(String(32))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)  # SkillDocument as JSON
    changelog: Mapped[str] = mapped_column(Text, default="")
    changeset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("changeset.id"))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SkillResource(TenantScoped, Base):
    __tablename__ = "skill_resource"

    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skill.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))  # e.g. references/checklist.md
    content: Mapped[str] = mapped_column(Text)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------------------------------------------------------------- sources


class Document(TenantScoped, Base):
    __tablename__ = "document"

    code: Mapped[str] = mapped_column(String(64), default="")
    title: Mapped[str] = mapped_column(String(512))
    doc_type: Mapped[DocType] = mapped_column(_enum(DocType))
    authority_rank: Mapped[int] = mapped_column(Integer, default=50)  # higher wins in conflicts


class DocumentVersion(TenantScoped, Base):
    __tablename__ = "document_version"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document.id"), index=True)
    version_label: Mapped[str] = mapped_column(String(64))
    file_uri: Mapped[str] = mapped_column(String(1024))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_version.id"))


class Chunk(TenantScoped, Base):
    __tablename__ = "chunk"

    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_version.id"), index=True)
    locator: Mapped[str] = mapped_column(String(128))  # e.g. "§4.2", "p.12", "lane:AP/task:Verify"
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))


class ElementSource(TenantScoped, Base):
    __tablename__ = "element_source"

    element_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skill_element.id"), index=True)
    chunk_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chunk.id"), index=True)
    support: Mapped[str] = mapped_column(String(16), default="supports")  # supports | contradicts

    element: Mapped[SkillElement] = relationship(back_populates="sources")


# ---------------------------------------------------------------- cross-cutting entities


class Entity(TenantScoped, Base):
    __tablename__ = "entity"

    kind: Mapped[EntityKind] = mapped_column(_enum(EntityKind))
    name: Mapped[str] = mapped_column(String(255))
    aliases: Mapped[list[Any]] = mapped_column(default=list)
    description: Mapped[str] = mapped_column(Text, default="")
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))


class EntityLink(TenantScoped, Base):
    __tablename__ = "entity_link"

    entity_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entity.id"), index=True)
    target_type: Mapped[str] = mapped_column(String(16))  # node | skill | element
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    relation: Mapped[str] = mapped_column(String(32))  # responsible | uses | measures | governs ...


# ---------------------------------------------------------------- changes


class Changeset(TenantScoped, Base):
    __tablename__ = "changeset"

    origin: Mapped[ChangesetOrigin] = mapped_column(_enum(ChangesetOrigin))
    status: Mapped[ChangesetStatus] = mapped_column(_enum(ChangesetStatus), default=ChangesetStatus.OPEN)
    document_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_version.id"))
    created_by: Mapped[str] = mapped_column(String(255), default="system")
    summary: Mapped[str] = mapped_column(Text, default="")
    # extraction quality notes for the reviewer (elements dropped as ungrounded, values not extracted)
    notes: Mapped[list[str]] = mapped_column(JSONB, default=list)

    operations: Mapped[list["Operation"]] = relationship(back_populates="changeset", order_by="Operation.seq")


class Operation(TenantScoped, Base):
    __tablename__ = "operation"

    changeset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("changeset.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    op_type: Mapped[str] = mapped_column(String(48))  # see changesets.operations.OpType
    target_type: Mapped[str] = mapped_column(String(16))  # node | skill | element | entity | resource
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    risk: Mapped[Risk] = mapped_column(_enum(Risk), default=Risk.HIGH)
    decision: Mapped[Decision] = mapped_column(_enum(Decision), default=Decision.PENDING)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    rationale: Mapped[str] = mapped_column(Text, default="")
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    changeset: Mapped[Changeset] = relationship(back_populates="operations")


# ---------------------------------------------------------------- methodology, platforms, telemetry


class MethodologyVersion(TenantScoped, Base):
    __tablename__ = "methodology_version"

    version: Mapped[str] = mapped_column(String(32))
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default="proposed")  # proposed | active | retired
    approved_by: Mapped[str | None] = mapped_column(String(255))
    adr_ref: Mapped[str | None] = mapped_column(String(255))


class McpProfile(TenantScoped, Base):
    __tablename__ = "mcp_profile"

    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    # claude | claude_code | chatgpt | copilot_studio | n8n | llama | other
    platform: Mapped[str] = mapped_column(String(32))
    auth_type: Mapped[str] = mapped_column(String(16))  # api_key | oauth
    key_prefix: Mapped[str | None] = mapped_column(
        String(16)
    )  # shown in the UI; the key itself is not stored
    oauth_client_id: Mapped[str | None] = mapped_column(String(255))
    scope_node_codes: Mapped[list[Any]] = mapped_column(default=list)  # empty = whole taxonomy
    enabled_tools: Mapped[list[Any]] = mapped_column(default=list)  # empty = platform defaults
    include_drafts: Mapped[bool] = mapped_column(Boolean, default=False)
    allow_proposals: Mapped[bool] = mapped_column(Boolean, default=False)
    rate_limit_per_min: Mapped[int] = mapped_column(Integer, default=120)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class LlmSettings(TenantScoped, Base):
    """Which language model the tenant uses for extraction and reconciliation (one row per tenant)."""

    __tablename__ = "llm_settings"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_llm_settings_tenant"),)

    provider: Mapped[str] = mapped_column(String(16), default="claude")  # claude | ollama
    anthropic_api_key_enc: Mapped[str | None] = mapped_column(Text)  # encrypted, never returned by the API
    anthropic_key_hint: Mapped[str | None] = mapped_column(String(8))  # last characters, shown in the UI
    ollama_url: Mapped[str | None] = mapped_column(String(255))
    ollama_model: Mapped[str | None] = mapped_column(String(128))
    updated_by: Mapped[str] = mapped_column(String(128), default="")


class Role(enum.StrEnum):
    AI_ENGINEER = "ai_engineer"  # takes skills in charge, refines them, proposes publication
    AI_APPROVER = "ai_approver"  # approves or rejects publication
    ADMIN = "admin"  # settings, language model, MCP profiles, users


class AppUser(TenantScoped, Base):
    """A person using the web app. Local accounts have a password; company (OIDC) accounts a subject."""

    __tablename__ = "app_user"
    __table_args__ = (UniqueConstraint("tenant_id", "username", name="uq_app_user_username"),)

    username: Mapped[str] = mapped_column(String(128))  # lower case; e-mail for OIDC accounts
    display_name: Mapped[str] = mapped_column(String(128))
    email: Mapped[str] = mapped_column(String(255), default="")
    password_hash: Mapped[str | None] = mapped_column(String(255))
    oidc_subject: Mapped[str | None] = mapped_column(String(255))
    roles: Mapped[list[Any]] = mapped_column(default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlatformPrompt(TenantScoped, Base):
    """A prompt for an agentic platform (Copilot Studio, n8n, Claude…), written or changed by a person.

    Either for one skill on one platform (how an agent reaches and uses the skill) or for an MCP profile
    (the agent's instructions). Without a row the app shows the draft rendered from the methodology's
    template; a row with locked = true is the user's text and no template ever overwrites it.
    """

    __tablename__ = "platform_prompt"
    __table_args__ = (
        UniqueConstraint("tenant_id", "skill_id", "platform", name="uq_platform_prompt_skill"),
        UniqueConstraint("tenant_id", "profile_id", name="uq_platform_prompt_profile"),
    )

    skill_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("skill.id"))
    profile_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mcp_profile.id"))
    platform: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text, default="")
    locked: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by: Mapped[str | None] = mapped_column(String(128))
    methodology_version: Mapped[str] = mapped_column(String(32))


class BestPracticeReview(TenantScoped, Base):
    """A comparison, asked for by a user, between Anthropic's skill authoring guide and the methodology."""

    __tablename__ = "best_practice_review"

    source_url: Mapped[str] = mapped_column(String(255))
    content_hash: Mapped[str] = mapped_column(String(64))
    methodology_version: Mapped[str] = mapped_column(String(32))
    changed: Mapped[bool] = mapped_column(Boolean, default=True)  # guide differs from the previous check
    result: Mapped[dict[str, Any]] = mapped_column(default=dict)
    requested_by: Mapped[str] = mapped_column(String(128), default="")


class McpCredential(Base):
    """Credential lookup for the MCP endpoint (API key hash or OAuth client id → profile and tenant).

    Deliberately WITHOUT Row Level Security: authentication must find the tenant before any tenant context
    exists. It holds no content, only hashes and identifiers."""

    __tablename__ = "mcp_credential"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(16))  # api_key | oauth_client
    lookup: Mapped[str] = mapped_column(String(255), unique=True)  # sha256 of the key, or the client id
    profile_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ToolCallLog(TenantScoped, Base):
    __tablename__ = "tool_call_log"

    profile_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mcp_profile.id"), index=True)
    tool: Mapped[str] = mapped_column(String(64))
    arguments: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    skill_codes: Mapped[list[Any]] = mapped_column(default=list)
    no_match: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)


class SkillOutcome(TenantScoped, Base):
    __tablename__ = "skill_outcome"

    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skill.id"), index=True)
    version: Mapped[str] = mapped_column(String(32))
    outcome: Mapped[str] = mapped_column(String(16))  # success | partial | failed | not_applicable
    missing_info: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    profile_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mcp_profile.id"))


class ImprovementProposal(TenantScoped, Base):
    __tablename__ = "improvement_proposal"

    title: Mapped[str] = mapped_column(String(255))
    rationale: Mapped[str] = mapped_column(Text)
    components: Mapped[list[Any]] = mapped_column(default=list)
    risk: Mapped[Risk] = mapped_column(_enum(Risk), default=Risk.HIGH)
    proposed_methodology: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    eval_results: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    pull_request_url: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(16), default="proposed")  # proposed|approved|rejected|released
