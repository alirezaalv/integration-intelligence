"""Typed LangGraph state for one analysis run (JSON-serialisable so it can be persisted)."""

from __future__ import annotations

from typing import Any, TypedDict


class PlannedCall(TypedDict, total=False):
    call_id: str
    tool: str
    args: dict[str, Any]
    phase: str
    skill: str
    reason: str
    priority: int
    status: str  # pending | running | done | failed | skipped | cached
    signature: str
    result_summary: dict[str, Any]
    duration_ms: int
    error: str | None
    iteration: int


class AgentState(TypedDict, total=False):
    project_id: str
    analysis_run_id: str
    user_prompt: str
    document_ids: list[str]
    documents: list[dict[str, Any]]
    input_fingerprint: str
    intent: str
    intent_info: dict[str, Any]
    domain: str | None
    domain_label: str | None
    business_requirements: list[dict[str, Any]]
    business_constraints: list[dict[str, Any]]
    objectives: list[str]
    success_criteria: list[str]
    selected_skills: list[dict[str, Any]]
    investigation_plan: list[PlannedCall]
    phase: str
    available_tools: list[dict[str, Any]]
    tool_calls: list[PlannedCall]
    tool_results: dict[str, dict[str, Any]]
    retrieved_documents: list[dict[str, Any]]
    vendor_capabilities: list[dict[str, Any]]
    existing_services: list[dict[str, Any]]
    existing_integrations: list[dict[str, Any]]
    dependencies: list[dict[str, Any]]
    evidence: dict[str, Any]
    conflicting_evidence: list[dict[str, Any]]
    unresolved_questions: list[str]
    risks: list[dict[str, Any]]
    recommendations: dict[str, Any]
    draft: dict[str, Any]
    context_stats: dict[str, Any]
    validation: dict[str, Any]
    iteration_count: int
    tool_call_count: int
    token_usage: dict[str, int]
    execution_time: float
    started_at: float
    errors: list[str]
    unresolved_items: list[str]
    assessment_status: str
    assessment: dict[str, Any] | None
    next_action: str
    reviews: list[dict[str, Any]]
    requirement_edits: list[dict[str, Any]]
