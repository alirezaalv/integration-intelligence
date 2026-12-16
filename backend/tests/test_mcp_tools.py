"""MCP tool contracts, called in-process (the stdio transport is covered in test_agent_integration.py)."""

import os

import pytest
from mcp_server.tools.codebase import search_codebase
from mcp_server.tools.evidence import validate_evidence
from mcp_server.tools.knowledge import find_similar_integrations, get_service_catalog, search_knowledge_base


def test_search_codebase_finds_provider_interface() -> None:
    out = search_codebase("IPaymentProvider", "harbor-platform", max_results=10)
    assert out.ok and out.matches
    assert any(m.path.endswith("IPaymentProvider.cs") for m in out.matches)
    assert all(m.evidence_id.startswith("code:harbor-platform:") for m in out.matches)


def test_search_codebase_rejects_unknown_repository() -> None:
    out = search_codebase("password", "/etc", max_results=5)
    assert not out.ok and out.error.code == "forbidden"


@pytest.mark.parametrize("filters", [["../../**"], ["/etc/*"]])
def test_search_codebase_rejects_traversal_filters(filters) -> None:
    out = search_codebase("token", "harbor-platform", file_filters=filters)
    assert not out.ok or not out.matches


def test_search_codebase_cannot_read_expected_results() -> None:
    out = search_codebase("critical_gaps", "harbor-platform", max_results=20)
    assert not any("expected_results" in m.path for m in out.matches)


def test_service_catalog_filters() -> None:
    out = get_service_catalog(domain="payments")
    names = {s["name"] for s in out.services}
    assert "payment-service" in names and "crm-service" not in names
    one = get_service_catalog(capability="idempotency")
    assert "payment-service" in [s["name"] for s in one.services]


def test_find_similar_integrations_uses_previous_prds() -> None:
    out = find_similar_integrations("payments", ["transfer_initiation", "webhook_signature_verification"])
    assert out.ok and out.integrations
    assert "atlas" in str(out.integrations[0]).lower()


def test_validate_evidence_reports_invalid_references() -> None:
    out = validate_evidence(claims=[{"claim_id": "c1", "text": "Idempotency keys are required for payment creation",
                                     "evidence_ids": ["kb:KB-STD-004#0", "doc:missing#L1-L2"]}],
                            evidence_ids=["catalog:payment-service", "catalog:does-not-exist"])
    by_id = {e.evidence_id: e.exists and e.location_valid for e in out.evidence}
    assert by_id["catalog:payment-service"] is True
    assert by_id["catalog:does-not-exist"] is False
    assert out.claims[0].reference_validity in {"partially_valid", "invalid"}


def test_knowledge_search_is_scoped_to_run_project(monkeypatch) -> None:
    monkeypatch.setenv("II_PROJECT_ID", "prj_a")
    out = search_knowledge_base("idempotency", project_id="prj_b")
    assert not out.ok and out.error.code == "forbidden"
    monkeypatch.setenv("II_PROJECT_ID", "prj_a")
    ok = search_knowledge_base("idempotency requirements", project_id="prj_a")
    assert ok.ok and any(r["document_id"] == "KB-STD-004" for r in ok.results)
    os.environ.pop("II_PROJECT_ID", None)
