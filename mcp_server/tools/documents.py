"""parse_openapi and parse_document tools."""

from __future__ import annotations

import re

from app.parsers.documents import parse_file
from app.parsers.openapi import looks_like_openapi, parse_spec
from mcp_server.schemas import DocumentSection, EvidenceRef, ParseDocumentOutput, ParseOpenApiOutput, ToolError
from mcp_server.tools.common import DocumentAccessError, get_document

VAGUE_PATTERNS = [
    r"\bmay\b", r"\bmight\b", r"will attempt", r"contact (your|our) [a-z ]*(manager|support|team)", r"\bretry later\b",
    r"\bfor details\b", r"not specified", r"\bTBD\b", r"\bsubject to change\b", r"\bat our discretion\b", r"\bperiodically\b",
]
LIMITATION_PATTERNS = [r"\bnot supported\b", r"\bdoes not support\b", r"\bcannot be\b", r"\bunsupported\b", r"\bnot available\b", r"\bis not possible\b"]
QUANTIFIED = re.compile(r"\b\d+(\.\d+)?\s*(seconds?|minutes?|hours?|days?|business days|weeks?|attempts?|times|requests? per|req/s|rps|%)", re.I)


def section_signals(text: str) -> list[str]:
    signals = []
    if any(re.search(p, text, re.I) for p in VAGUE_PATTERNS):
        signals.append("vague_language")
    if any(re.search(p, text, re.I) for p in LIMITATION_PATTERNS):
        signals.append("explicit_limitation")
    if QUANTIFIED.search(text):
        signals.append("quantified")
    return signals


def parse_openapi(document_id: str) -> ParseOpenApiOutput:
    try:
        doc = get_document(document_id)
    except DocumentAccessError as exc:
        return ParseOpenApiOutput(ok=False, document_id=document_id, error=ToolError(code=exc.code, message=str(exc)))
    if not looks_like_openapi(doc.path):
        return ParseOpenApiOutput(ok=False, document_id=document_id, filename=doc.filename,
                                  error=ToolError(code="not_openapi", message="Document is not an OpenAPI YAML/JSON file"))
    try:
        parsed = parse_spec(doc.path, document_id)
    except Exception as exc:
        return ParseOpenApiOutput(ok=False, document_id=document_id, filename=doc.filename,
                                  error=ToolError(code="parse_error", message=str(exc)[:400]))
    return ParseOpenApiOutput(ok=True, filename=doc.filename, **{**parsed, "evidence": [EvidenceRef(**e) for e in parsed["evidence"]]})


def parse_document(document_id: str) -> ParseDocumentOutput:
    try:
        doc = get_document(document_id)
    except DocumentAccessError as exc:
        return ParseDocumentOutput(ok=False, document_id=document_id, error=ToolError(code=exc.code, message=str(exc)))
    try:
        parsed = parse_file(doc.path)
    except Exception as exc:
        return ParseDocumentOutput(ok=False, document_id=document_id, filename=doc.filename,
                                   error=ToolError(code="parse_error", message=str(exc)[:400]))
    sections = []
    for s in parsed["sections"]:
        if s.get("page") and not s.get("line_start"):
            eid = f"doc:{document_id}#p{s['page']}-{s['section_id']}"
        else:
            eid = f"doc:{document_id}#L{s.get('line_start')}-L{s.get('line_end')}"
        sections.append(DocumentSection(
            section_id=s["section_id"], evidence_id=eid, heading=s.get("heading", ""), heading_path=s.get("heading_path", []),
            level=s.get("level", 0), line_start=s.get("line_start"), line_end=s.get("line_end"), page=s.get("page"),
            text=s["text"][:6000], signals=section_signals(s["text"]),
        ))
    return ParseDocumentOutput(ok=True, document_id=document_id, filename=doc.filename, title=parsed.get("title", ""),
                               media_type=doc.media_type, sections=sections, unsupported=parsed.get("unsupported", []))
