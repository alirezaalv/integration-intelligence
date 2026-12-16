"""HTTP API. All analysis output comes from persisted runs; nothing here fabricates results."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sse_starlette.sse import EventSourceResponse

from app.agent.skills import SkillRegistry
from app.core.config import get_settings
from app.db import AnalysisRun, Artifact, Clarification, Document, EvalRun, Project, Review, RunEvent, SessionLocal, utcnow
from app.retrieval.embeddings import probe
from app.retrieval.ingest import index_stats, ingest_knowledge_base
from app.retrieval.search import search
from app.services import artifacts as art
from app.services import projects as svc
from app.services import runs as rm

router = APIRouter(prefix="/api")


async def _start(project_id: str, **kw: Any):
    try:
        return await rm.start_run(project_id, **kw)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


# ---------------------------------------------------------------- serialisers
def project_dict(p: Project, with_children: bool = False) -> dict[str, Any]:
    d = {"id": p.id, "name": p.name, "prompt": p.prompt, "scenario": p.scenario, "created_at": p.created_at.isoformat()}
    if with_children:
        with SessionLocal() as db:
            docs = db.scalars(select(Document).where(Document.project_id == p.id).order_by(Document.created_at)).all()
            runs = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == p.id).order_by(AnalysisRun.started_at.desc())).all()
            clar = db.scalars(select(Clarification).where(Clarification.project_id == p.id).order_by(Clarification.created_at)).all()
        d["documents"] = [doc_dict(x) for x in docs]
        d["runs"] = [run_summary(r) for r in runs]
        d["clarifications"] = [clar_dict(c) for c in clar]
    return d


def doc_dict(d: Document) -> dict[str, Any]:
    return {"id": d.id, "filename": d.filename, "kind": d.kind, "size": d.size, "status": d.status, "source": d.source, "version": d.version,
            "sha256": d.sha256[:12], "created_at": d.created_at.isoformat()}


def run_summary(r: AnalysisRun) -> dict[str, Any]:
    a = r.assessment_json or {}
    return {"id": r.id, "project_id": r.project_id, "parent_run_id": r.parent_run_id, "status": r.status, "analysis_mode": r.analysis_mode,
            "provider": r.provider, "retrieval_mode": r.retrieval_mode, "started_at": r.started_at.isoformat(),
            "finished_at": r.finished_at.isoformat() if r.finished_at else None, "error": r.error, "metrics": r.metrics_json,
            "coverage": (a.get("coverage") or {}).get("score"), "readiness": (a.get("readiness") or {}).get("state")}


def clar_dict(c: Clarification) -> dict[str, Any]:
    return {"id": c.id, "text": c.text, "source": c.source, "provenance": c.provenance, "status": c.status, "document_id": c.document_id,
            "related_finding": c.related_finding, "created_at": c.created_at.isoformat(),
            "reviewed_at": c.reviewed_at.isoformat() if c.reviewed_at else None}


def artifact_dict(a: Artifact) -> dict[str, Any]:
    return {"id": a.id, "run_id": a.run_id, "kind": a.kind, "title": a.title, "content_md": a.content_md, "generated_by": a.generated_by,
            "edited": a.edited, "has_rows": bool((a.content_json or {}).get("rows")), "created_at": a.created_at.isoformat(),
            "updated_at": a.updated_at.isoformat() if a.updated_at else None}


def _get_project(project_id: str) -> Project:
    with SessionLocal() as db:
        p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(404, "Project not found")
    return p


def _get_run(run_id: str) -> AnalysisRun:
    with SessionLocal() as db:
        r = db.get(AnalysisRun, run_id)
    if r is None:
        raise HTTPException(404, "Run not found")
    return r


# ---------------------------------------------------------------- health & settings
@router.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok"}


@router.get("/settings")
def settings_view() -> dict[str, Any]:
    s = get_settings()
    emb = probe()
    try:
        stats = index_stats()
    except Exception as exc:
        stats = {"error": f"index unavailable: {exc}"}
    return {
        "analysis_mode": s.analysis_mode, "ai_enabled": s.ai_enabled, "llm_provider": s.llm_provider if s.ai_enabled else None,
        "llm_model": s.effective_model if s.ai_enabled else None, "anthropic_key_configured": bool(s.anthropic_api_key),
        "allow_remote_llm": s.allow_remote_llm, "ollama_base_url": s.ollama_base_url, "embedding_model": s.embedding_model,
        "embeddings_available": emb.get("available"), "embedding_detail": emb.get("reason"), "ollama_models": emb.get("models"),
        "retrieval_mode_requested": s.retrieval_mode, "index": stats,
        "budgets": {"max_agent_iterations": s.max_agent_iterations, "max_tool_calls": s.max_tool_calls, "max_context_tokens": s.max_context_tokens,
                    "tool_timeout_seconds": s.tool_timeout_seconds, "analysis_timeout_seconds": s.analysis_timeout_seconds,
                    "max_tool_retries": s.max_tool_retries, "max_retrieved_documents": s.max_retrieved_documents, "max_upload_bytes": s.max_upload_bytes},
        "skills": SkillRegistry().catalog(),
        "data_handling": ("Documents and code stay on this machine in rules-only mode. They are sent to a remote model only when "
                          "ANALYSIS_MODE=ai, LLM_PROVIDER=anthropic, an API key is set and ALLOW_REMOTE_LLM=true."),
    }


# ---------------------------------------------------------------- projects & documents
@router.get("/demo/scenarios")
def demo_scenarios() -> list[dict[str, Any]]:
    return [{"key": k, "name": v["name"], "prompt": v["prompt"]} for k, v in svc.DEMO_SCENARIOS.items()]


@router.post("/demo/{scenario}")
async def start_demo(scenario: str) -> dict[str, Any]:
    if scenario not in svc.DEMO_SCENARIOS:
        raise HTTPException(404, "Unknown scenario")
    p = await asyncio.to_thread(svc.create_demo_project, scenario)
    run, _ = await _start(p.id)
    return {"project": project_dict(p), "run": run_summary(run)}


@router.get("/projects")
def list_projects() -> list[dict[str, Any]]:
    with SessionLocal() as db:
        rows = db.scalars(select(Project).order_by(Project.created_at.desc())).all()
        out = []
        for p in rows:
            last = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == p.id).order_by(AnalysisRun.started_at.desc())).first()
            out.append({**project_dict(p), "last_run": run_summary(last) if last else None})
    return out


@router.post("/projects")
async def create_project(prompt: str = Form(""), name: str = Form(""), files: list[UploadFile] = File(default=[]),
                         start: bool = Form(True)) -> dict[str, Any]:
    if len(prompt.strip()) < 10 and not files:
        raise HTTPException(422, "Describe the integration (at least one sentence) or attach documents")
    p = svc.create_project(name.strip() or (prompt.strip()[:60] or "Untitled analysis"), prompt.strip())
    errors = []
    for f in files:
        data = await f.read()
        try:
            await asyncio.to_thread(svc.add_document, p.id, f.filename or "upload.txt", data)
        except ValueError as exc:
            errors.append({"filename": f.filename, "error": str(exc)})
    if errors:  # all-or-nothing: no half-created projects
        svc.delete_project(p.id)
        raise HTTPException(400, "; ".join(f"{e['filename']}: {e['error']}" for e in errors))
    run = None
    if start:
        run, _ = await _start(p.id)
    return {"project": project_dict(p, True), "run": run_summary(run) if run else None, "errors": errors}


@router.get("/projects/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    return project_dict(_get_project(project_id), True)


@router.delete("/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, Any]:
    p = _get_project(project_id)
    svc.delete_project(p.id)
    return {"deleted": project_id}


class PromptUpdate(BaseModel):
    prompt: str = Field(min_length=1, max_length=8000)


@router.put("/projects/{project_id}/prompt")
def update_prompt(project_id: str, body: PromptUpdate) -> dict[str, Any]:
    _get_project(project_id)
    with SessionLocal() as db:
        p = db.get(Project, project_id)
        p.prompt = body.prompt
        db.commit()
        return project_dict(p)


@router.post("/projects/{project_id}/documents")
async def upload_document(project_id: str, file: UploadFile = File(...), replaces: str | None = Form(None)) -> dict[str, Any]:
    _get_project(project_id)
    data = await file.read()
    try:
        doc = await asyncio.to_thread(svc.add_document, project_id, file.filename or "upload.txt", data, "upload", None, replaces)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return doc_dict(doc)


@router.delete("/projects/{project_id}/documents/{doc_id}")
def delete_document(project_id: str, doc_id: str) -> dict[str, Any]:
    try:
        svc.remove_doc(project_id, doc_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"removed": doc_id}


@router.get("/projects/{project_id}/documents/{doc_id}/content", response_class=PlainTextResponse)
def document_content(project_id: str, doc_id: str) -> str:
    with SessionLocal() as db:
        d = db.get(Document, doc_id)
    if d is None or d.project_id != project_id:
        raise HTTPException(404, "Document not found")
    path = Path(d.path)
    if not path.resolve().is_relative_to(get_settings().uploads_dir.resolve()):
        raise HTTPException(403, "Forbidden")
    if path.suffix.lower() == ".pdf":
        from app.parsers.documents import parse_file

        return "\n\n".join(s["text"] for s in parse_file(path)["sections"])
    return path.read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- runs
class RunRequest(BaseModel):
    prompt: str | None = Field(None, max_length=8000)
    force: bool = False


@router.post("/projects/{project_id}/runs")
async def create_run(project_id: str, body: RunRequest | None = None) -> dict[str, Any]:
    _get_project(project_id)
    body = body or RunRequest()
    run, created = await _start(project_id, prompt=body.prompt, force=body.force)
    return {"run": run_summary(run), "created": created}


@router.get("/projects/{project_id}/runs")
def list_runs(project_id: str) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        return [run_summary(r) for r in db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id)
                                                   .order_by(AnalysisRun.started_at.desc()))]


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    r = _get_run(run_id)
    state = r.state_json or {}
    return {**run_summary(r), "assessment": r.assessment_json, "diff": r.diff_json,
            "trace": {k: state.get(k) for k in ("intent_info", "selected_skills", "investigation_plan", "tool_calls", "available_tools",
                                                "context_stats", "retrieved_documents", "unresolved_items", "iteration_count", "tool_call_count",
                                                "validation", "business_requirements")}}


@router.get("/runs/{run_id}/events/list")
def list_events(run_id: str) -> list[dict[str, Any]]:
    _get_run(run_id)
    with SessionLocal() as db:
        return [rm.event_to_dict(e) for e in db.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.id))]


@router.get("/runs/{run_id}/events")
async def stream_events(run_id: str, after: int = 0):
    """SSE: replays persisted events, then streams live ones until the run finishes."""
    _get_run(run_id)
    queue = rm.subscribe(run_id)

    async def gen():
        last = after
        try:
            with SessionLocal() as db:
                for e in db.scalars(select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.id > last).order_by(RunEvent.id)):
                    last = e.id
                    yield {"event": "event", "data": json.dumps(rm.event_to_dict(e))}
            if not rm.is_active(run_id):
                r = _get_run(run_id)
                yield {"event": "status", "data": json.dumps({"status": r.status, "final": True})}
                return
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield {"event": "ping", "data": "{}"}
                    if not rm.is_active(run_id):
                        r = _get_run(run_id)
                        yield {"event": "status", "data": json.dumps({"status": r.status, "final": True})}
                        return
                    continue
                if msg["type"] == "event":
                    if msg["event"]["id"] <= last:
                        continue
                    last = msg["event"]["id"]
                    yield {"event": "event", "data": json.dumps(msg["event"])}
                else:
                    yield {"event": "status", "data": json.dumps(msg)}
                    if msg.get("final"):
                        return
        finally:
            rm.unsubscribe(run_id, queue)

    return EventSourceResponse(gen())


@router.get("/runs/{run_id}/export")
def export_assessment(run_id: str, format: Literal["json", "md"] = "json"):
    r = _get_run(run_id)
    if not r.assessment_json:
        raise HTTPException(409, "Run has no assessment yet")
    if format == "json":
        return Response(json.dumps(r.assessment_json, indent=2), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="assessment-{run_id}.json"'})
    return Response(art.assessment_markdown(r.assessment_json), media_type="text/markdown",
                    headers={"Content-Disposition": f'attachment; filename="assessment-{run_id}.md"'})


# ---------------------------------------------------------------- reviews (human-in-the-loop)
class ReviewIn(BaseModel):
    finding_key: str = Field(min_length=1, max_length=160)
    finding_type: Literal["requirement", "mapping", "component", "risk", "question"]
    action: Literal["approve", "reject", "override", "resolve", "reopen", "edit", "add", "remove"]
    value: dict[str, Any] | None = None
    comment: str = Field("", max_length=2000)
    run_id: str | None = None


VALID_CLASSIFICATIONS = {"SUPPORTED", "PARTIALLY_SUPPORTED", "NOT_DOCUMENTED", "EXPLICITLY_UNSUPPORTED", "UNKNOWN", "CONFLICTING_EVIDENCE"}
VALID_ACTIONS = {"REUSE", "EXTEND", "BUILD", "REPLACE", "INVESTIGATE"}


@router.post("/projects/{project_id}/reviews")
def add_review(project_id: str, body: ReviewIn) -> dict[str, Any]:
    _get_project(project_id)
    v = body.value or {}
    if body.action == "override":
        if body.finding_type == "mapping" and v.get("classification") not in VALID_CLASSIFICATIONS:
            raise HTTPException(422, "Override needs a valid classification")
        if body.finding_type == "component" and v.get("action") not in VALID_ACTIONS:
            raise HTTPException(422, "Override needs a valid component action")
    if body.finding_type == "requirement" and body.action in {"edit", "add"}:
        if not str(v.get("text", "")).strip() or v.get("priority", "must") not in {"must", "should", "could"}:
            raise HTTPException(422, "Requirement edits need text and a must/should/could priority")
    with SessionLocal() as db:
        r = Review(project_id=project_id, run_id=body.run_id, finding_key=body.finding_key, finding_type=body.finding_type, action=body.action,
                   value_json=v, comment=body.comment)
        db.add(r)
        db.commit()
        return {"id": r.id, "finding_key": r.finding_key, "action": r.action, "created_at": r.created_at.isoformat()}


@router.get("/projects/{project_id}/reviews")
def list_reviews(project_id: str) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        return [{"id": r.id, "finding_key": r.finding_key, "finding_type": r.finding_type, "action": r.action, "value": r.value_json,
                 "comment": r.comment, "run_id": r.run_id, "created_at": r.created_at.isoformat()}
                for r in db.scalars(select(Review).where(Review.project_id == project_id).order_by(Review.created_at))]


# ---------------------------------------------------------------- clarifications
class ClarificationIn(BaseModel):
    text: str = Field(min_length=1, max_length=50000)
    source: str = Field("vendor", max_length=120)
    provenance: str = Field("", max_length=500)
    related_finding: str | None = Field(None, max_length=120)


@router.post("/projects/{project_id}/clarifications")
def add_clarification(project_id: str, body: ClarificationIn) -> dict[str, Any]:
    _get_project(project_id)
    try:
        return clar_dict(svc.add_clarification(project_id, body.text, body.source, body.provenance, body.related_finding))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class ClarificationReview(BaseModel):
    approve: bool


@router.post("/projects/{project_id}/clarifications/{clarification_id}/review")
async def review_clarification(project_id: str, clarification_id: str, body: ClarificationReview) -> dict[str, Any]:
    try:
        c = await asyncio.to_thread(svc.review_clarification, project_id, clarification_id, body.approve)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return clar_dict(c)


@router.get("/projects/{project_id}/clarifications/sample")
def sample_clarification(project_id: str) -> dict[str, Any]:
    """Demo projects only: the vendor's written answers, offered when the user chooses to add a clarification."""
    p = _get_project(project_id)
    if not p.scenario:
        raise HTTPException(404, "No sample clarification for this project")
    text = svc.demo_clarification_text(p.scenario)
    if not text:
        raise HTTPException(404, "No sample clarification for this project")
    return {"text": text, "source": "Vendor partner engineering (sample)", "provenance": "Sample vendor response bundled with the demo scenario"}


# ---------------------------------------------------------------- artifacts
@router.get("/artifacts/kinds")
def artifact_kinds() -> list[dict[str, str]]:
    return [{"kind": k, "title": v} for k, v in art.ARTIFACT_KINDS.items()]


@router.get("/runs/{run_id}/artifacts")
def list_artifacts(run_id: str) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        return [artifact_dict(a) for a in db.scalars(select(Artifact).where(Artifact.run_id == run_id).order_by(Artifact.created_at))]


@router.post("/runs/{run_id}/artifacts/{kind}")
def generate_artifact(run_id: str, kind: str) -> dict[str, Any]:
    r = _get_run(run_id)
    if not r.assessment_json or r.status not in {"completed", "partial"}:
        raise HTTPException(409, "Run has no completed assessment")
    try:
        out = art.generate(kind, r.assessment_json)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    with SessionLocal() as db:
        existing = db.scalars(select(Artifact).where(Artifact.run_id == run_id, Artifact.kind == kind)).first()
        if existing:  # regenerate replaces content and clears the edited flag
            existing.title, existing.content_md, existing.content_json = out["title"], out["content_md"], out["content_json"]
            existing.edited, existing.generated_by, existing.updated_at = False, "template", utcnow()
            a = existing
        else:
            a = Artifact(project_id=r.project_id, run_id=run_id, kind=kind, title=out["title"], content_md=out["content_md"],
                         content_json=out["content_json"], generated_by="template")
            db.add(a)
        db.commit()
        return artifact_dict(a)


class ArtifactEdit(BaseModel):
    content_md: str = Field(max_length=500000)
    title: str | None = Field(None, max_length=200)


@router.put("/artifacts/{artifact_id}")
def edit_artifact(artifact_id: str, body: ArtifactEdit) -> dict[str, Any]:
    with SessionLocal() as db:
        a = db.get(Artifact, artifact_id)
        if a is None:
            raise HTTPException(404, "Artifact not found")
        a.content_md = body.content_md
        if body.title:
            a.title = body.title
        a.edited = True
        a.updated_at = utcnow()
        db.commit()
        return artifact_dict(a)


@router.get("/artifacts/{artifact_id}/export")
def export_artifact(artifact_id: str, format: Literal["md", "json", "csv"] = "md"):
    with SessionLocal() as db:
        a = db.get(Artifact, artifact_id)
    if a is None:
        raise HTTPException(404, "Artifact not found")
    name = f"{a.kind}-{a.run_id}"
    if format == "md":
        return Response(a.content_md, media_type="text/markdown", headers={"Content-Disposition": f'attachment; filename="{name}.md"'})
    if format == "json":
        payload = {"kind": a.kind, "title": a.title, "generated_by": a.generated_by, "edited": a.edited, "content_md": a.content_md,
                   "data": a.content_json}
        return Response(json.dumps(payload, indent=2), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    try:
        csv_text = art.to_csv(a.content_json)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(csv_text, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


# ---------------------------------------------------------------- knowledge base
@router.get("/kb/status")
def kb_status() -> dict[str, Any]:
    s = get_settings()
    try:
        stats = index_stats()
    except Exception as exc:
        stats = {"error": f"index unavailable: {exc}"}
    return {"index": stats, "embeddings": probe(), "requested_mode": s.retrieval_mode}


@router.get("/kb/documents")
def kb_documents() -> list[dict[str, Any]]:
    from app.retrieval.store import connect

    try:
        with connect(readonly=True) as conn:
            rows = conn.execute("SELECT d.doc_id, d.title, d.category, d.status, d.version, d.source_path, d.superseded_by, "
                            "d.embedded, d.chunk_count AS chunks, d.updated_at FROM kb_documents d "
                                "WHERE d.project_scope = 'global' ORDER BY d.category, d.doc_id").fetchall()
    except FileNotFoundError:
        return []
    return [dict(r) for r in rows]


class KbQuery(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    category: str | None = None
    top_k: int = Field(8, ge=1, le=20)
    mode: Literal["hybrid", "lexical"] | None = None


@router.post("/kb/search")
def kb_search(body: KbQuery) -> dict[str, Any]:
    try:
        return search(body.query, project_id=None, category=body.category or None, top_k=body.top_k, mode=body.mode)
    except FileNotFoundError as exc:
        raise HTTPException(409, f"Index missing: {exc}. Run `make ingest`.") from exc


@router.post("/kb/reindex")
async def kb_reindex(force: bool = Query(False)) -> dict[str, Any]:
    return await asyncio.to_thread(ingest_knowledge_base, force)


# ---------------------------------------------------------------- evaluations
@router.get("/evals")
def list_evals() -> list[dict[str, Any]]:
    with SessionLocal() as db:
        rows = db.scalars(select(EvalRun).order_by(EvalRun.created_at.desc())).all()
    out = [{"id": e.id, "mode": e.mode, "created_at": e.created_at.isoformat(), "summary": e.summary_json, "report": Path(e.report_path).name}
           for e in rows]
    if not out:  # reports produced by `make eval` before the database existed
        for p in sorted((get_settings().evaluations_dir / "reports").glob("*.json"), reverse=True):
            try:
                rep = json.loads(p.read_text())
            except json.JSONDecodeError:
                continue
            out.append({"id": p.stem, "mode": rep.get("mode"), "created_at": rep.get("created_at"), "summary": rep.get("summary"), "report": p.name})
        out.sort(key=lambda e: e["created_at"] or "", reverse=True)  # newest first
    return out


@router.get("/evals/{report}")
def get_eval(report: str) -> dict[str, Any]:
    base = (get_settings().evaluations_dir / "reports").resolve()
    path = (base / report).resolve()
    if path.parent != base or path.suffix != ".json" or not path.exists():
        raise HTTPException(404, "Report not found")
    return json.loads(path.read_text())
