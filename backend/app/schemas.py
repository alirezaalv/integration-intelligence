"""Structured integration assessment (validated Pydantic models)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Priority = Literal["must", "should", "could"]
Classification = Literal[
    "SUPPORTED", "PARTIALLY_SUPPORTED", "NOT_DOCUMENTED", "EXPLICITLY_UNSUPPORTED", "UNKNOWN", "CONFLICTING_EVIDENCE"
]
ComponentAction = Literal["REUSE", "EXTEND", "BUILD", "REPLACE", "INVESTIGATE"]
Severity = Literal["high", "medium", "low"]
Readiness = Literal["Blocked", "Needs clarification", "Ready for engineering review"]


class Evidence(BaseModel):
    evidence_id: str
    source_type: Literal["vendor_openapi", "vendor_doc", "vendor_clarification", "code", "knowledge", "catalog", "requirement"]
    title: str = ""
    source_path: str | None = None
    location: str | None = None
    excerpt: str = ""
    version: str | None = None
    status: str | None = None
    tool: str | None = None
    call_id: str | None = None
    reference_valid: bool | None = None


class Verification(BaseModel):
    reference_validity: str = "not_checked"
    semantic_support: str = "not_checked"
    support_score: float | None = None
    issues: list[str] = []


class HumanReview(BaseModel):
    action: str
    comment: str = ""
    value: dict[str, Any] | None = None
    reviewed_at: str | None = None
    superseded_ai_value: Any = None


class Requirement(BaseModel):
    id: str
    text: str
    priority: Priority = "must"
    concepts: list[str] = []
    objects: list[str] = []
    source: str = "prompt"
    evidence_ids: list[str] = []
    edited: bool = False
    extracted_by: Literal["rules", "llm", "user"] = "rules"


class Constraint(BaseModel):
    kind: str
    text: str
    value: str | None = None
    source: str = "prompt"


class VendorCapability(BaseModel):
    key: str
    kind: Literal["operation", "webhook", "auth", "documented_operation", "documented_behaviour"]
    name: str
    method: str | None = None
    path: str | None = None
    summary: str = ""
    concepts: list[str] = []
    details: dict[str, Any] = {}
    source: Literal["contract", "documentation", "clarification"] = "contract"
    evidence_ids: list[str] = []


class PlatformCapability(BaseModel):
    service: str
    domain: str | None = None
    description: str = ""
    owner: str | None = None
    capabilities: list[str] = []
    interfaces: list[str] = []
    dependencies: list[str] = []
    lifecycle: str | None = None
    code_refs: list[str] = []
    evidence_ids: list[str] = []


class CapabilityMapping(BaseModel):
    requirement_id: str
    requirement: str
    priority: Priority
    classification: Classification
    existing_capability: str = ""
    vendor_capability: str = ""
    endpoints: list[str] = []
    code_refs: list[str] = []
    knowledge_refs: list[str] = []
    evidence_ids: list[str] = []
    missing_information: list[str] = []
    recommended_action: str = ""
    rationale: str = ""
    concept_results: dict[str, str] = {}
    verification: Verification = Verification()
    review: HumanReview | None = None
    ai_classification: Classification | None = None


class ComponentDecision(BaseModel):
    key: str
    name: str
    existing: bool
    current_responsibility: str = ""
    action: ComponentAction
    required_changes: list[str] = []
    dependencies: list[str] = []
    evidence_ids: list[str] = []
    open_questions: list[str] = []
    rationale: str = ""
    proposal: bool = False
    verification: Verification = Verification()
    review: HumanReview | None = None
    ai_action: ComponentAction | None = None


class Gap(BaseModel):
    id: str
    topic: str
    title: str
    detail: str
    severity: Severity
    related_requirements: list[str] = []
    evidence_ids: list[str] = []
    knowledge_refs: list[str] = []
    resolved: bool = False
    resolved_by: list[str] = []


class Risk(BaseModel):
    id: str
    title: str
    description: str
    severity: Severity
    category: str
    mitigation: str
    related_requirements: list[str] = []
    evidence_ids: list[str] = []
    status: Literal["open", "resolved"] = "open"
    source: str = ""
    review: HumanReview | None = None


class VendorQuestion(BaseModel):
    id: str
    topic: str
    question: str
    priority: Literal["P1", "P2", "P3"]
    rationale: str = ""
    related_requirements: list[str] = []
    evidence_ids: list[str] = []
    status: Literal["open", "answered"] = "open"


class Conflict(BaseModel):
    id: str
    topic: str
    description: str
    sources: list[dict[str, Any]] = []
    resolution: str = ""
    needs_human_confirmation: bool = False


class Option(BaseModel):
    key: str
    title: str
    description: str
    scope: list[str] = []
    deferred: list[str] = []
    tradeoffs: dict[str, str] = {}
    recommended: bool = False


class PlanPhase(BaseModel):
    phase: str
    goal: str
    items: list[str]
    exit_criteria: list[str] = []
    evidence_ids: list[str] = []


class CoverageRow(BaseModel):
    requirement_id: str
    priority: Priority
    weight: int
    classification: Classification
    value: float
    contribution: float


class Coverage(BaseModel):
    score: float
    numerator: float
    denominator: float
    rows: list[CoverageRow]
    formula: str = "Each requirement scores weight × value. Weight: must 5, should 3, could 1. Value: supported 1, partial 0.5, otherwise 0. Coverage = total score ÷ total weight."


class ReadinessResult(BaseModel):
    state: Readiness
    reasons: list[str]
    rules_evaluated: list[dict[str, Any]] = []
    note: str = "Readiness reflects documentation and dependency status for engineering review — not production readiness."


class ArchitectureNode(BaseModel):
    id: str
    label: str
    kind: Literal["existing_reuse", "existing_modify", "proposed", "unresolved", "external"]
    evidence_ids: list[str] = []
    note: str = ""


class ArchitectureEdge(BaseModel):
    source: str
    target: str
    label: str = ""
    proposed: bool = False


class Architecture(BaseModel):
    nodes: list[ArchitectureNode] = []
    edges: list[ArchitectureEdge] = []
    assumptions: list[str] = []
    diagrams: dict[str, str] = {}


class AuthAssessment(BaseModel):
    methods: list[dict[str, Any]] = []
    scopes: list[str] = []
    token_lifecycle: str = ""
    tenant_isolation: str = ""
    internal_support: str = ""
    gaps: list[str] = []
    security_review_required: bool = False
    security_review_reasons: list[str] = []
    evidence_ids: list[str] = []


class RunInfo(BaseModel):
    analysis_mode: Literal["deterministic", "ai"]
    provider: str | None = None
    model: str | None = None
    retrieval_mode: str = "lexical"
    retrieval_fallback_reason: str | None = None
    status: Literal["complete", "partial", "clarification_needed"]
    iterations: int = 0
    tool_calls: int = 0
    budget: dict[str, Any] = {}
    unresolved_items: list[str] = []
    token_usage: dict[str, int] = {}
    duration_ms: int | None = None
    selected_skills: list[str] = []


class Assessment(BaseModel):
    schema_version: str = "1.0"
    run: RunInfo
    intent: str
    intent_explanation: str = ""
    domain: str | None = None
    vendor_name: str | None = None
    executive_summary: str
    summary_generated_by: Literal["template", "llm"] = "template"
    recommended_approach: str = ""
    business_objectives: list[str] = []
    requirements: list[Requirement] = []
    constraints: list[Constraint] = []
    assumptions: list[str] = []
    success_criteria: list[str] = []
    vendor_capabilities: list[VendorCapability] = []
    api_metadata: dict[str, Any] = {}
    platform_capabilities: list[PlatformCapability] = []
    capability_mapping: list[CapabilityMapping] = []
    component_decisions: list[ComponentDecision] = []
    architecture: Architecture = Architecture()
    dependencies: list[dict[str, Any]] = []
    authentication: AuthAssessment = AuthAssessment()
    risks: list[Risk] = []
    missing_information: list[Gap] = []
    vendor_questions: list[VendorQuestion] = []
    conflicts: list[Conflict] = []
    implementation_options: list[Option] = []
    tradeoff_dimensions: list[str] = []
    implementation_plan: list[PlanPhase] = []
    testing_strategy: list[dict[str, Any]] = []
    rollout_strategy: list[str] = []
    success_metrics: list[str] = []
    coverage: Coverage | None = None
    readiness: ReadinessResult | None = None
    next_actions: list[str] = []
    clarification_questions: list[str] = []
    evidence: dict[str, Evidence] = {}
    validation: dict[str, Any] = Field(default_factory=dict)
