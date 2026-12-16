"""Project and document management (uploads, demo scenarios, replacement, clarifications)."""

from __future__ import annotations

import hashlib
import logging
import mimetypes
import re
import shutil
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import validate_upload
from app.db import Clarification, Document, Project, SessionLocal, new_id, utcnow
from app.parsers.openapi import looks_like_openapi

log = logging.getLogger("integration_intelligence")

DEMO_SCENARIOS = {
    "payments": {
        "name": "Northstar Payments integration",
        "folder": "payments",
        "prompt": ("We want to integrate a new payment provider into our existing platform. Customers should be able to initiate transfers, "
                   "track their status, cancel pending transfers and receive notifications. We need to support multiple financial "
                   "institutions and launch within six weeks."),
    },
    "crm": {
        "name": "Orbit CRM synchronisation",
        "folder": "crm",
        "prompt": ("We want to integrate Orbit CRM so that Harbor customer profiles stay in sync with the CRM our tenants use. We need to "
                   "create and update contacts without creating duplicates, pull changes made in the CRM, receive contact update "
                   "notifications from Orbit and support tenant-specific configuration."),
    },
}
# Held back from the initial run: only becomes available through the clarification workflow.
HELD_BACK = {"vendor-clarifications.md"}


def classify_kind(path: Path, filename: str) -> str:
    if looks_like_openapi(path):
        return "openapi"
    head = path.read_text(encoding="utf-8", errors="replace")[:600].lower() if path.suffix.lower() != ".pdf" else ""
    if re.search(r"requirement", filename, re.I) or re.search(r"^#\s*business requirements", head, re.M):
        return "requirements"
    return "vendor_doc"


def _store_file(project_id: str, doc_id: str, filename: str, data: bytes) -> Path:
    folder = get_settings().uploads_dir / project_id / doc_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / filename
    path.write_bytes(data)
    return path


def add_document(project_id: str, filename: str, data: bytes, source: str = "upload", kind: str | None = None,
                 replaces: str | None = None) -> Document:
    settings = get_settings()
    name = validate_upload(filename, len(data), settings.max_upload_bytes)
    if name.lower().endswith(".pdf") and not data.startswith(b"%PDF"):
        raise ValueError("File has a .pdf extension but is not a PDF")
    if not name.lower().endswith(".pdf"):
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Text documents must be UTF-8") from exc
    doc_id = new_id("doc")
    path = _store_file(project_id, doc_id, name, data)
    kind = kind or classify_kind(path, name)
    with SessionLocal() as db:
        version = 1
        if replaces:
            old = db.get(Document, replaces)
            if old is None or old.project_id != project_id:
                raise ValueError("Document to replace not found in this project")
            old.status = "replaced"
            version = old.version + 1
        doc = Document(id=doc_id, project_id=project_id, filename=name, path=str(path), kind=kind,
                       media_type=mimetypes.guess_type(name)[0] or "text/plain", sha256=hashlib.sha256(data).hexdigest(),
                       size=len(data), source=source, version=version)
        db.add(doc)
        db.commit()
    if kind != "requirements":
        _index(doc)
    if replaces:
        from app.retrieval.ingest import remove_document

        remove_document(replaces)
    return doc


def _index(doc: Document) -> None:
    from app.retrieval.ingest import index_project_document

    try:
        index_project_document(doc.id, Path(doc.path), doc.project_id, doc.kind, doc.filename)
    except Exception:  # indexing failure must not block analysis; documents are still parsed via MCP
        log.warning("Could not index %s for retrieval", doc.filename, exc_info=True)


def remove_doc(project_id: str, doc_id: str) -> None:
    from app.retrieval.ingest import remove_document

    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        if doc is None or doc.project_id != project_id:
            raise ValueError("Document not found")
        doc.status = "removed"
        db.commit()
    remove_document(doc_id)


def create_project(name: str, prompt: str = "", scenario: str | None = None) -> Project:
    with SessionLocal() as db:
        p = Project(name=name[:200] or "Untitled analysis", prompt=prompt, scenario=scenario)
        db.add(p)
        db.commit()
        return p


def create_demo_project(scenario: str) -> Project:
    spec = DEMO_SCENARIOS[scenario]
    project = create_project(spec["name"], spec["prompt"], scenario)
    folder = get_settings().vendor_examples_dir / spec["folder"]
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.name not in HELD_BACK:
            add_document(project.id, path.name, path.read_bytes(), source="demo")
    return project


def active_documents(project_id: str) -> list[Document]:
    with SessionLocal() as db:
        return list(db.scalars(select(Document).where(Document.project_id == project_id, Document.status == "active").order_by(Document.created_at)))


def demo_clarification_text(scenario: str) -> str | None:
    path = get_settings().vendor_examples_dir / DEMO_SCENARIOS[scenario]["folder"] / "vendor-clarifications.md"
    return path.read_text(encoding="utf-8") if path.exists() else None


def add_clarification(project_id: str, text: str, source: str, provenance: str, related_finding: str | None = None) -> Clarification:
    if not text.strip():
        raise ValueError("Clarification text is empty")
    with SessionLocal() as db:
        c = Clarification(project_id=project_id, text=text.strip()[:20000], source=source[:120] or "vendor", provenance=provenance[:2000],
                          related_finding=related_finding, status="pending")
        db.add(c)
        db.commit()
        return c


def review_clarification(project_id: str, clarification_id: str, approve: bool) -> Clarification:
    with SessionLocal() as db:
        c = db.get(Clarification, clarification_id)
        if c is None or c.project_id != project_id:
            raise ValueError("Clarification not found")
        if c.status != "pending":
            raise ValueError(f"Clarification already {c.status}")
        c.status = "approved" if approve else "rejected"
        c.reviewed_at = utcnow()
        db.commit()
    if approve:
        header = f"# Vendor clarification ({c.source})\n\nProvenance: {c.provenance or 'not recorded'}\n\n"
        doc = add_document(project_id, f"clarification-{c.id}.md", (header + c.text).encode("utf-8"), source="clarification",
                           kind="vendor_clarification")
        with SessionLocal() as db:
            c = db.get(Clarification, clarification_id)
            c.document_id = doc.id
            db.commit()
    return c


def delete_upload_tree(project_id: str) -> None:
    folder = get_settings().uploads_dir / project_id
    if folder.exists():
        shutil.rmtree(folder)


def delete_project(project_id: str) -> None:
    """Delete a project with its documents, index entries, runs, events, reviews, clarifications and artifacts."""
    from app.db import AnalysisRun, Artifact, Review, RunEvent
    from app.retrieval.ingest import remove_document

    with SessionLocal() as db:
        for d in db.scalars(select(Document).where(Document.project_id == project_id)).all():
            remove_document(d.id)
        run_ids = [r.id for r in db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id))]
        for e in db.scalars(select(RunEvent).where(RunEvent.run_id.in_(run_ids))).all():
            db.delete(e)
        for model in (Artifact, Review, Clarification, AnalysisRun, Document):
            for row in db.scalars(select(model).where(model.project_id == project_id)).all():
                db.delete(row)
        project = db.get(Project, project_id)
        if project is not None:
            db.delete(project)
        db.commit()
    delete_upload_tree(project_id)
