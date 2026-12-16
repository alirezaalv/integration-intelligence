from app.analysis.scoring import coverage, readiness
from app.schemas import CapabilityMapping, Risk


def _m(i: int, priority: str, cls: str) -> CapabilityMapping:
    return CapabilityMapping(requirement_id=f"REQ-{i}", requirement=f"r{i}", priority=priority, classification=cls)


def test_coverage_formula() -> None:
    cov = coverage([_m(1, "must", "SUPPORTED"), _m(2, "must", "PARTIALLY_SUPPORTED"), _m(3, "should", "NOT_DOCUMENTED"), _m(4, "could", "SUPPORTED")])
    # (5*1 + 5*0.5 + 3*0 + 1*1) / (5+5+3+1) = 8.5/14
    assert cov.numerator == 8.5 and cov.denominator == 14
    assert round(cov.score, 4) == round(8.5 / 14, 4)


def test_missing_docs_never_blocked_as_unsupported() -> None:
    r = readiness([_m(1, "must", "NOT_DOCUMENTED")], [], auth_known=True, critical_dependencies=[])
    assert r.state == "Needs clarification"


def test_explicitly_unsupported_must_blocks() -> None:
    r = readiness([_m(1, "must", "EXPLICITLY_UNSUPPORTED")], [], auth_known=True, critical_dependencies=[])
    assert r.state == "Blocked"


def test_ready_when_supported_and_no_open_high_risk() -> None:
    assert readiness([_m(1, "must", "SUPPORTED")], [], auth_known=True, critical_dependencies=[]).state == "Ready for engineering review"
    risk = Risk(id="RISK-1", title="t", description="d", severity="high", category="security", mitigation="m")
    assert readiness([_m(1, "must", "SUPPORTED")], [risk], auth_known=True, critical_dependencies=[]).state != "Ready for engineering review"
