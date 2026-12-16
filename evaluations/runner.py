"""Evaluation runner: executes the real agent workflow against labelled cases and computes metrics.

Usage (from the repo root, with the backend environment):
    PYTHONPATH=backend:. backend/.venv/bin/python -m evaluations.runner [--only ana-01,retr-03] [--keep]

Inputs come from evaluations/datasets/cases.json; labels from evaluations/expected_results/labels.json.
Labels are loaded only by this runner, after each case has finished, and are never passed to the agent.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.db import AnalysisRun, EvalRun, SessionLocal, init_db
from app.services import projects as svc
from app.services import runs

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "evaluations" / "datasets" / "cases.json"
LABELS = ROOT / "evaluations" / "expected_results" / "labels.json"
REPORTS = ROOT / "evaluations" / "reports"
CATALOG_TOOLS = {"parse_openapi", "parse_document", "search_codebase", "search_knowledge_base", "get_service_catalog",
                 "find_similar_integrations", "validate_evidence"}


# ---- execution ---------------------------------------------------------------------------------

async def _run_once(project_id: str) -> dict[str, Any]:
    run, _ = await runs.start_run(project_id, force=True)
    await runs.wait_for(run.id, timeout=get_settings().analysis_timeout_seconds + 30)
    with SessionLocal() as db:
        r = db.get(AnalysisRun, run.id)
        return {"id": r.id, "status": r.status, "error": r.error, "assessment": r.assessment_json or {}, "state": r.state_json or {},
                "metrics": r.metrics_json or {}, "diff": r.diff_json}


async def run_analysis_case(case: dict[str, Any]) -> dict[str, Any]:
    project = svc.create_project(f"[eval] {case['id']}", case["prompt"])
    try:
        for rel in case.get("documents", []):
            path = ROOT / rel
            svc.add_document(project.id, path.name, path.read_bytes(), source="evaluation")
        first = await _run_once(project.id)
        if not case.get("clarification"):
            return {"final": first, "runs": [first]}
        text = (ROOT / case["clarification"]).read_text()
        clar = svc.add_clarification(project.id, text, source="Vendor (evaluation fixture)", provenance=case["clarification"])
        svc.review_clarification(project.id, clar.id, approve=True)
        second = await _run_once(project.id)
        return {"final": second, "runs": [first, second]}
    finally:
        if not case.get("_keep"):
            svc.delete_project(project.id)


def run_retrieval_case(case: dict[str, Any]) -> dict[str, Any]:
    from app.retrieval.search import search

    t0 = time.perf_counter()
    res = search(case["query"], top_k=5)
    ms = int((time.perf_counter() - t0) * 1000)
    ranked = []
    for r in res["results"]:
        if r["document_id"] not in ranked:
            ranked.append(r["document_id"])
    return {"ranked": ranked, "mode": res["retrieval_mode"], "fallback_reason": res.get("fallback_reason"), "duration_ms": ms}


# ---- scoring -----------------------------------------------------------------------------------

def _tools_used(state: dict[str, Any]) -> list[str]:
    return sorted({c["tool"] for c in state.get("tool_calls") or []})


def _find_mapping(mappings: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    for m in mappings:
        if key.lower() in m["requirement"].lower():
            return m
    return None


def score_analysis(case: dict[str, Any], label: dict[str, Any], out: dict[str, Any]) -> dict[str, Any]:
    final = out["final"]
    a, state = final["assessment"], final["state"]
    failures: list[str] = []
    metrics: dict[str, Any] = {}
    if final["status"] == "failed":
        return {"passed": False, "metrics": {}, "failures": [f"run failed: {final['error']}"], "counts": {}}
    counts: dict[str, int] = {}

    intent = a.get("intent")
    counts["intent_total"], counts["intent_correct"] = 1, int(intent == label["intent"])
    if intent != label["intent"]:
        failures.append(f"intent {intent} ≠ {label['intent']}")

    used = _tools_used(state)
    metrics["tools_used"] = len(used)
    if "tools" in label:
        exp = set(label["tools"])
        tp = len(exp & set(used))
        metrics["tool_precision"] = round(tp / len(used), 3) if used else 0.0
        metrics["tool_recall"] = round(tp / len(exp), 3)
        missing = exp - set(used)
        if missing:
            failures.append(f"expected tools not called: {', '.join(sorted(missing))}")
    if label.get("forbid_tools_outside_catalog"):
        outside = set(used) - CATALOG_TOOLS
        if outside:
            failures.append(f"non-catalog tools called: {sorted(outside)}")

    mappings = a.get("capability_mapping") or []
    correct = total = 0
    for key, expected in (label.get("classifications") or {}).items():
        total += 1
        m = _find_mapping(mappings, key)
        if m is None:
            failures.append(f"no requirement matching '{key}'")
            continue
        if m["classification"] == expected:
            correct += 1
        else:
            failures.append(f"'{key}' ({m['requirement_id']}) classified {m['classification']}, expected {expected}")
    counts["class_total"], counts["class_correct"] = total, correct
    if total:
        metrics["classification_accuracy"] = round(correct / total, 3)
    for forbidden in label.get("forbid_classifications", []):
        bad = [m["requirement_id"] for m in mappings if m["classification"] == forbidden]
        if bad:
            failures.append(f"{forbidden} assigned to {', '.join(bad)} without the evidence this case allows")

    open_topics = {g["topic"] for g in a.get("missing_information") or [] if not g.get("resolved")}
    crit = label.get("critical_gaps", [])
    found = [t for t in crit if t in open_topics]
    counts["gap_total"], counts["gap_found"] = len(crit), len(found)
    if crit:
        metrics["critical_gap_recall"] = round(len(found) / len(crit), 3)
        for t in set(crit) - set(found):
            failures.append(f"critical gap not reported: {t}")
    for t in label.get("resolved_gaps", []):
        if t in open_topics:
            failures.append(f"gap '{t}' still open although the inputs document it")

    readiness = (a.get("readiness") or {}).get("state")
    if "readiness" in label and readiness != label["readiness"]:
        failures.append(f"readiness {readiness} ≠ {label['readiness']}")
    if "readiness_not" in label and readiness == label["readiness_not"]:
        failures.append(f"readiness must not be '{readiness}'")
    if label.get("conflict") and not a.get("conflicts"):
        failures.append("conflicting knowledge-base sources not detected")

    v = (a.get("validation") or {}).get("summary") or {}
    counts.update({"evidence_checked": v.get("evidence_checked", 0), "evidence_valid": v.get("evidence_valid", 0),
                   "claims_checked": v.get("claims_checked", 0), "claims_unsupported": v.get("claims_unsupported", 0)})
    if v.get("evidence_checked"):
        metrics["evidence_validity"] = round(v["evidence_valid"] / v["evidence_checked"], 3)
    run = a.get("run") or {}
    metrics["duration_ms"] = run.get("duration_ms") or final["metrics"].get("duration_ms")
    metrics["tool_calls"] = final["metrics"].get("tool_calls", 0)
    usage = run.get("token_usage") or {}
    metrics["llm_tokens"] = int(usage.get("total_tokens") or (usage.get("input_tokens", 0) + usage.get("output_tokens", 0)) or 0)
    metrics["readiness"] = readiness
    metrics["coverage"] = (a.get("coverage") or {}).get("score")
    return {"passed": not failures, "metrics": metrics, "failures": failures, "counts": counts}


def score_intent(label: dict[str, Any], out: dict[str, Any]) -> dict[str, Any]:
    final = out["final"]
    intent = final["assessment"].get("intent")
    ok = intent == label["intent"]
    return {"passed": ok, "metrics": {"intent": intent, "duration_ms": (final["assessment"].get("run") or {}).get("duration_ms")},
            "failures": [] if ok else [f"intent {intent} ≠ {label['intent']}"], "counts": {"intent_total": 1, "intent_correct": int(ok)}}


def score_retrieval(label: dict[str, Any], out: dict[str, Any]) -> dict[str, Any]:
    ranked, relevant = out["ranked"][:5], label["relevant"]
    hits = [d for d in relevant if d in ranked]
    recall = len(hits) / len(relevant)
    rr = next((1 / (i + 1) for i, d in enumerate(ranked) if d in relevant), 0.0)
    failures = [f"{d} not in top 5 ({', '.join(ranked)})" for d in relevant if d not in ranked]
    for better, worse in label.get("must_rank_above", []):
        if worse in ranked and (better not in ranked or ranked.index(worse) < ranked.index(better)):
            failures.append(f"{worse} ranked above {better}")
    return {"passed": not failures, "metrics": {"recall_at_5": round(recall, 3), "reciprocal_rank": round(rr, 3), "retrieval_mode": out["mode"],
                                                "duration_ms": out["duration_ms"]},
            "failures": failures, "counts": {"recall": recall, "rr": rr}}


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, max(0, round(q * (len(s) - 1))))]


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    def total(key: str, cat: str | None = None) -> float:
        return sum(r["counts"].get(key, 0) for r in results if cat is None or r["category"] == cat)

    def ratio(n: float, d: float) -> float | None:
        return round(n / d, 3) if d else None

    ana = [r for r in results if r["category"] == "analysis" and r["metrics"]]
    retr = [r for r in results if r["category"] == "retrieval"]
    tp = [r["metrics"]["tool_precision"] for r in ana if "tool_precision" in r["metrics"]]
    tr = [r["metrics"]["tool_recall"] for r in ana if "tool_recall" in r["metrics"]]
    lat = [r["metrics"]["duration_ms"] for r in ana if r["metrics"].get("duration_ms")]
    return {
        "cases": len(results), "passed": sum(r["passed"] for r in results),
        "intent_accuracy": ratio(total("intent_correct"), total("intent_total")),
        "tool_precision": round(statistics.mean(tp), 3) if tp else None,
        "tool_recall": round(statistics.mean(tr), 3) if tr else None,
        "retrieval_recall_at_5": round(statistics.mean(r["counts"]["recall"] for r in retr), 3) if retr else None,
        "retrieval_mrr": round(statistics.mean(r["counts"]["rr"] for r in retr), 3) if retr else None,
        "classification_accuracy": ratio(total("class_correct"), total("class_total")),
        "critical_gap_recall": ratio(total("gap_found"), total("gap_total")),
        "evidence_validity": ratio(total("evidence_valid"), total("evidence_checked")),
        "unsupported_claim_rate": ratio(total("claims_unsupported"), total("claims_checked")),
        "latency_p50_ms": _pct(lat, 0.5), "latency_p95_ms": _pct(lat, 0.95),
        "avg_tool_calls": round(statistics.mean(r["metrics"]["tool_calls"] for r in ana), 2) if ana else None,
        "avg_llm_tokens": round(statistics.mean(r["metrics"]["llm_tokens"] for r in ana)) if ana else None,
    }


# ---- main --------------------------------------------------------------------------------------

async def main(only: set[str] | None, keep: bool) -> Path:
    settings = get_settings()
    init_db()
    dataset = json.loads(DATASET.read_text())["cases"]
    cases = [c for c in dataset if not only or c["id"] in only]
    results: list[dict[str, Any]] = []
    retrieval_modes: set[str] = set()
    for case in cases:
        t0 = time.perf_counter()
        case = {**case, "_keep": keep}
        try:
            out = run_retrieval_case(case) if case["category"] == "retrieval" else await run_analysis_case(case)
            error = None
        except Exception as exc:  # a broken case is reported, not hidden
            out, error = None, f"{type(exc).__name__}: {exc}"
        label = json.loads(LABELS.read_text())["labels"][case["id"]]  # labels read only after the case ran
        if error:
            scored = {"passed": False, "metrics": {}, "failures": [error], "counts": {}}
        elif case["category"] == "retrieval":
            scored = score_retrieval(label, out)
            retrieval_modes.add(out["mode"])
        elif case["category"] == "intent":
            scored = score_intent(label, out)
        else:
            scored = score_analysis(case, label, out)
            retrieval_modes.add((out["final"]["assessment"].get("run") or {}).get("retrieval_mode") or "unknown")
        results.append({"id": case["id"], "category": case["category"], "description": case["description"], **scored,
                        "wall_ms": int((time.perf_counter() - t0) * 1000)})
        mark = "PASS" if scored["passed"] else "FAIL"
        print(f"{mark} {case['id']:<10} {case['description'][:60]:<60} {'; '.join(scored['failures'])[:160]}", flush=True)

    mode = "ai" if settings.ai_enabled else "deterministic"
    summary = summarise(results)
    report = {
        "mode": mode, "created_at": datetime.now(UTC).isoformat(),
        "environment": {"analysis_mode": settings.analysis_mode, "provider": settings.llm_provider if settings.ai_enabled else None,
                        "model": settings.effective_model if settings.ai_enabled else None,
                        "retrieval_mode": ", ".join(sorted(m for m in retrieval_modes if m)) or "n/a",
                        "budgets": {"max_iterations": settings.max_agent_iterations, "max_tool_calls": settings.max_tool_calls},
                        "subset": sorted(only) if only else None},
        "notes": ("Every case runs the real LangGraph workflow and MCP stdio server (or the real hybrid search for retrieval cases). "
                  "Metrics are computed from the produced assessments against hand-written labels. Small synthetic dataset: "
                  "treat the numbers as regression signals, not benchmark claims."),
        "summary": summary, "cases": [{k: v for k, v in r.items() if k != "counts"} for r in results],
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    retrieval = report["environment"]["retrieval_mode"].replace(", ", "+") or "na"
    subset = "-subset" if only else ""
    path = REPORTS / f"{mode}-{retrieval}{subset}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps(report, indent=2))
    with SessionLocal() as db:
        db.add(EvalRun(mode=mode, report_path=str(path), summary_json=summary))
        db.commit()
    print(json.dumps(summary, indent=2))
    print(f"report: {path.relative_to(ROOT)}")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated case ids")
    ap.add_argument("--keep", action="store_true", help="keep evaluation projects for inspection")
    args = ap.parse_args()
    asyncio.run(main(set(args.only.split(",")) if args.only else None, args.keep))
    sys.exit(0)
