"""Background execution of analysis runs: persistence, event streaming, deduplication and failure isolation."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from sqlalchemy import select

from app.agent.orchestrator import AnalysisAgent
from app.analysis.diff import diff_assessments
from app.core.config import get_settings
from app.db import AnalysisRun, Project, Review, RunEvent, SessionLocal, utcnow
from app.providers.langchain_provider import build_provider
from app.services.projects import active_documents

log = logging.getLogger("integration_intelligence.runs")

_tasks: dict[str, asyncio.Task] = {}
_listeners: dict[str, list[asyncio.Queue]] = {}

STATE_KEYS = ["intent", "intent_info", "domain", "business_requirements", "business_constraints", "selected_skills", "investigation_plan",
              "tool_calls", "available_tools", "context_stats", "retrieved_documents", "unresolved_items", "iteration_count",
              "tool_call_count", "input_fingerprint", "phase", "validation", "errors"]


def event_to_dict(e: RunEvent) -> dict[str, Any]:
    return {"id": e.id, "ts": e.ts.isoformat() if e.ts else None, "node": e.node, "tool": e.tool, "call_id": e.call_id, "status": e.status,
            "label": e.label, "duration_ms": e.duration_ms, "input_summary": e.input_summary, "result_summary": e.result_summary,
            "evidence_count": e.evidence_count, "error": e.error, "tokens": e.tokens_json}


def subscribe(run_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue()
    _listeners.setdefault(run_id, []).append(q)
    return q


def unsubscribe(run_id: str, q: asyncio.Queue) -> None:
    if q in _listeners.get(run_id, []):
        _listeners[run_id].remove(q)


def _publish(run_id: str, payload: dict[str, Any]) -> None:
    for q in list(_listeners.get(run_id, [])):
        q.put_nowait(payload)


def is_active(run_id: str) -> bool:
    t = _tasks.get(run_id)
    return t is not None and not t.done()


def _reviews(project_id: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    with SessionLocal() as db:
        rows = list(db.scalars(select(Review).where(Review.project_id == project_id).order_by(Review.created_at)))
    items = [{"id": r.id, "finding_key": r.finding_key, "finding_type": r.finding_type, "action": r.action, "value": r.value_json or {},
              "comment": r.comment, "created_at": r.created_at.isoformat()} for r in rows]
    return [r for r in items if r["finding_type"] != "requirement"], [r for r in items if r["finding_type"] == "requirement"]


async def start_run(project_id: str, prompt: str | None = None, parent_run_id: str | None = None, force: bool = False) -> tuple[AnalysisRun, bool]:
    """Create and schedule a run. Returns (run, created). An identical in-flight run is reused instead of duplicated."""
    settings = get_settings()
    with SessionLocal() as db:
        project = db.get(Project, project_id)
        if project is None:
            raise ValueError("Project not found")
        if prompt is not None and prompt != project.prompt:
            project.prompt = prompt
            db.commit()
        prompt = project.prompt
        if parent_run_id is None:
            last = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id, AnalysisRun.status.in_(["completed", "partial"]))
                              .order_by(AnalysisRun.started_at.desc())).first()
            parent_run_id = last.id if last else None
        running = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id, AnalysisRun.status.in_(["queued", "running"]))).all()
    docs = [{"id": d.id, "filename": d.filename, "path": d.path, "kind": d.kind, "sha256": d.sha256, "version": d.version}
            for d in active_documents(project_id)]
    reviews, req_edits = _reviews(project_id)
    import hashlib
    import json

    fingerprint = hashlib.sha256(json.dumps({"prompt": prompt, "docs": sorted(d["sha256"] for d in docs), "reviews": [r["id"] for r in reviews + req_edits],
                                             "mode": settings.analysis_mode}, sort_keys=True).encode()).hexdigest()
    if not force:
        for r in running:
            if r.input_fingerprint == fingerprint and is_active(r.id):
                return r, False
    try:
        provider = build_provider(settings)
    except RuntimeError as exc:  # misconfigured AI mode is a user-facing configuration error
        raise ValueError(str(exc)) from exc
    with SessionLocal() as db:
        run = AnalysisRun(project_id=project_id, parent_run_id=parent_run_id, status="queued", prompt=prompt, input_fingerprint=fingerprint,
                          analysis_mode="ai" if provider else "deterministic",
                          provider=f"{provider.name}:{provider.model}" if provider else None)
        db.add(run)
        db.commit()
    inputs = {"project_id": project_id, "analysis_run_id": run.id, "user_prompt": prompt, "documents": docs, "reviews": reviews,
              "requirement_edits": req_edits}
    _tasks[run.id] = asyncio.create_task(_execute(run.id, inputs, provider))
    return run, True


async def _execute(run_id: str, inputs: dict[str, Any], provider: Any) -> None:
    settings = get_settings()

    async def emit(**kw: Any) -> None:
        with SessionLocal() as db:
            ev = RunEvent(run_id=run_id, node=kw.get("node", ""), tool=kw.get("tool"), call_id=kw.get("call_id"), status=kw.get("status", "info"),
                          label=(kw.get("label") or "")[:200], duration_ms=kw.get("duration_ms"), input_summary=kw.get("input_summary"),
                          result_summary=kw.get("result_summary"), evidence_count=kw.get("evidence_count") or 0, error=kw.get("error"),
                          tokens_json=kw.get("tokens"))
            db.add(ev)
            db.commit()
            payload = event_to_dict(ev)
        _publish(run_id, {"type": "event", "event": payload})

    async def persist(state: dict[str, Any]) -> None:
        assessment = state["assessment"]
        with SessionLocal() as db:
            run = db.get(AnalysisRun, run_id)
            parent = db.get(AnalysisRun, run.parent_run_id) if run.parent_run_id else None
            run.assessment_json = assessment
            run.diff_json = diff_assessments(parent.assessment_json if parent else None, assessment) or None
            run.state_json = {k: state.get(k) for k in STATE_KEYS}
            run.retrieval_mode = assessment["run"].get("retrieval_mode")
            status = assessment["run"]["status"]
            run.status = {"complete": "completed", "partial": "partial", "clarification_needed": "completed"}[status]
            run.metrics_json = {"tool_calls": state.get("tool_call_count", 0), "iterations": state.get("iteration_count", 0),
                                "duration_ms": assessment["run"].get("duration_ms"), "token_usage": assessment["run"].get("token_usage", {}),
                                "context_tokens": (state.get("context_stats") or {}).get("total_tokens"),
                                "failed_tool_calls": sum(1 for c in state.get("tool_calls", []) if c["status"] == "failed")}
            run.finished_at = utcnow()
            db.commit()

    with SessionLocal() as db:
        run = db.get(AnalysisRun, run_id)
        run.status = "running"
        db.commit()
    _publish(run_id, {"type": "status", "status": "running"})
    start = time.perf_counter()
    try:
        agent = AnalysisAgent(settings, emit=emit, persist=persist, provider=provider)
        await agent.run(inputs)
        with SessionLocal() as db:
            run = db.get(AnalysisRun, run_id)
            final_status = run.status
    except Exception as exc:  # isolate failures to this run
        log.exception("run %s failed", run_id)
        msg = "Analysis timed out" if isinstance(exc, TimeoutError) else f"{type(exc).__name__}: {str(exc)[:500]}"
        with SessionLocal() as db:
            run = db.get(AnalysisRun, run_id)
            run.status = "failed"
            run.error = msg
            run.finished_at = utcnow()
            run.metrics_json = {"duration_ms": int((time.perf_counter() - start) * 1000)}
            db.commit()
        final_status = "failed"
    _publish(run_id, {"type": "status", "status": final_status, "final": True})
    _tasks.pop(run_id, None)


async def wait_for(run_id: str, timeout: float = 300) -> None:
    t = _tasks.get(run_id)
    if t is not None:
        await asyncio.wait_for(asyncio.shield(t), timeout=timeout)


async def cancel_active_runs() -> None:
    """Cancel in-flight runs on shutdown; they are marked failed (interrupted) on next start."""
    tasks = list(_tasks.values())
    for t in tasks:
        t.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


def mark_orphans_failed() -> int:
    """Runs left 'running' by a previous process cannot resume; mark them failed on startup."""
    with SessionLocal() as db:
        rows = db.scalars(select(AnalysisRun).where(AnalysisRun.status.in_(["queued", "running"]))).all()
        for r in rows:
            r.status, r.error, r.finished_at = "failed", "Interrupted: the server restarted while this run was in progress", utcnow()
        db.commit()
        return len(rows)

