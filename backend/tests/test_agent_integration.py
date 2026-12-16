"""End-to-end: real LangGraph agent, real MCP stdio server subprocess, real SQLite persistence."""

from __future__ import annotations

import asyncio

import pytest
from conftest import CRM_DOCS, CRM_PROMPT, PAY_DOCS, PAY_PROMPT, REPO_ROOT, make_project

from app.agent.mcp_client import McpToolSession
from app.db import AnalysisRun, RunEvent, SessionLocal
from app.services import projects as svc
from app.services import runs

pytestmark = pytest.mark.integration


async def _run(project_id: str, **kw):
    run, created = await runs.start_run(project_id, **kw)
    await runs.wait_for(run.id, timeout=120)
    with SessionLocal() as db:
        return db.get(AnalysisRun, run.id), created


def _cls(run: AnalysisRun, needle: str) -> str:
    m = next(m for m in run.assessment_json["capability_mapping"] if needle in m["requirement"].lower())
    return m["classification"]


async def test_mcp_stdio_lists_seven_read_only_tools() -> None:
    async with McpToolSession("prj_test") as s:
        tools = await s.discover()
        assert {t["name"] for t in tools} == {"parse_openapi", "parse_document", "search_codebase", "search_knowledge_base",
                                              "get_service_catalog", "find_similar_integrations", "validate_evidence"}
        assert all(t["read_only"] for t in tools)
        bad = await s.call("search_codebase", {"query": "x", "allowed_repository_id": "../../etc"}, timeout=10)
        assert not bad.ok  # tool error is returned, not raised
        missing = await s.call("not_a_tool", {}, timeout=10)
        assert not missing.ok


async def test_payments_run_end_to_end() -> None:
    pid = make_project(PAY_DOCS, PAY_PROMPT)
    run, _ = await _run(pid)
    assert run.status == "completed", run.error
    a = run.assessment_json
    assert a["intent"] == "new_integration" and a["domain"] == "payments"
    assert _cls(run, "initiate") == "SUPPORTED"
    assert _cls(run, "cancel") == "NOT_DOCUMENTED"  # missing docs are never 'unsupported'
    topics = {g["topic"] for g in a["missing_information"]}
    assert {"cancellation", "idempotency"} <= topics
    assert a["conflicts"], "deprecated KB-ARCH-900 vs ADR-007 conflict should be detected"
    tools = {c["tool"] for c in run.state_json["tool_calls"]}
    assert {"parse_openapi", "search_codebase", "search_knowledge_base", "validate_evidence"} <= tools
    v = a["validation"]["summary"]
    assert v["evidence_checked"] > 0 and v["evidence_valid"] == v["evidence_checked"]
    assert any(e.startswith("code:harbor-platform:") for e in a["evidence"])
    with SessionLocal() as db:  # persisted events
        assert db.query(RunEvent).filter(RunEvent.run_id == run.id).count() > 20


async def test_crm_run_has_crm_specific_findings() -> None:
    pid = make_project(CRM_DOCS, CRM_PROMPT)
    run, _ = await _run(pid)
    a = run.assessment_json
    assert a["domain"] == "crm"
    keys = {d["key"] for d in a["component_decisions"]}
    assert any("crm" in k for k in keys) and not any("payment" in k for k in keys)


async def test_clarification_reanalysis_produces_diff() -> None:
    pid = make_project(PAY_DOCS, PAY_PROMPT)
    first, _ = await _run(pid)
    text = (REPO_ROOT / "vendor_examples/payments/vendor-clarifications.md").read_text()
    clar = svc.add_clarification(pid, text, source="Vendor", provenance="test")
    # a pending clarification is not evidence yet
    pending, _ = await _run(pid, force=True)
    assert _cls(pending, "cancel") == "NOT_DOCUMENTED"
    svc.review_clarification(pid, clar.id, approve=True)
    second, _ = await _run(pid, force=True)
    assert _cls(second, "cancel") == "SUPPORTED"
    assert second.parent_run_id == pending.id
    diff = second.diff_json
    assert diff["coverage"]["after"] > diff["coverage"]["before"]
    assert "cancellation" in {g["topic"] for g in diff["gaps_resolved"]}
    assert first.assessment_json["coverage"]["score"] < second.assessment_json["coverage"]["score"]


async def test_document_replacement_changes_results() -> None:
    pid = make_project(PAY_DOCS, PAY_PROMPT)
    before, _ = await _run(pid)
    spec = next(d for d in svc.active_documents(pid) if d.filename == "openapi.yaml")
    variant = REPO_ROOT / "evaluations/datasets/fixtures/payments-openapi-with-cancel.yaml"
    svc.add_document(pid, "openapi.yaml", variant.read_bytes(), source="test", replaces=spec.id)
    after, _ = await _run(pid, force=True)
    assert _cls(before, "cancel") == "NOT_DOCUMENTED"
    assert _cls(after, "cancel") == "SUPPORTED"
    assert any("/cancel" in e for m in after.assessment_json["capability_mapping"] for e in m["endpoints"])


async def test_duplicate_start_is_deduplicated() -> None:
    pid = make_project(PAY_DOCS, PAY_PROMPT)
    (r1, c1), (r2, c2) = await asyncio.gather(runs.start_run(pid), runs.start_run(pid))
    assert c1 != c2 or r1.id == r2.id
    await runs.wait_for(r1.id, timeout=120)


async def test_projects_are_isolated() -> None:
    a = make_project(["evaluations/datasets/fixtures/payments-cancellation-policy.md"] + PAY_DOCS, PAY_PROMPT, name="a")
    b = make_project(PAY_DOCS, PAY_PROMPT, name="b")
    run_b, _ = await _run(b)
    # project A's upload must not leak into B's evidence or classification
    assert _cls(run_b, "cancel") == "NOT_DOCUMENTED"
    assert not any("cancellation-policy" in (e.get("source_path") or "") for e in run_b.assessment_json["evidence"].values())
    run_a, _ = await _run(a)
    assert _cls(run_a, "cancel") == "EXPLICITLY_UNSUPPORTED"


async def test_unsupported_intent_stops_early() -> None:
    pid = make_project([], "Compare Northstar Payments and Atlas Payments for transfers in Canada.")
    run, _ = await _run(pid)
    assert run.assessment_json["intent"] == "vendor_comparison"
    assert run.assessment_json["run"]["status"] == "clarification_needed"
    assert not run.state_json.get("tool_calls")
