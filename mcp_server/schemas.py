"""Typed input/output contracts for the Integration Intelligence MCP tools."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ToolError(BaseModel):
    code: str
    message: str


class EvidenceRef(BaseModel):
    evidence_id: str
    location: str | None = None
    line: int | None = None
    excerpt: str = ""


# ---- parse_openapi -------------------------------------------------------------------------
class ParseOpenApiInput(BaseModel):
    document_id: str = Field(pattern=r"^doc_[a-f0-9]{12}$")


class ParseOpenApiOutput(BaseModel):
    ok: bool
    document_id: str
    filename: str | None = None
    metadata: dict[str, Any] = {}
    operations: list[dict[str, Any]] = []
    schemas: dict[str, Any] = {}
    auth_methods: list[dict[str, Any]] = []
    webhooks: list[dict[str, Any]] = []
    warnings: list[str] = []
    evidence: list[EvidenceRef] = []
    error: ToolError | None = None


# ---- parse_document ------------------------------------------------------------------------
class ParseDocumentInput(BaseModel):
    document_id: str = Field(pattern=r"^doc_[a-f0-9]{12}$")


class DocumentSection(BaseModel):
    section_id: str
    evidence_id: str
    heading: str
    heading_path: list[str]
    level: int
    line_start: int | None = None
    line_end: int | None = None
    page: int | None = None
    text: str
    signals: list[str] = []


class ParseDocumentOutput(BaseModel):
    ok: bool
    document_id: str
    filename: str | None = None
    title: str = ""
    media_type: str | None = None
    sections: list[DocumentSection] = []
    unsupported: list[str] = []
    error: ToolError | None = None


# ---- search_codebase -----------------------------------------------------------------------
class SearchCodebaseInput(BaseModel):
    query: str = Field(min_length=2, max_length=300, description="Literal text; use | to search several terms")
    allowed_repository_id: str = Field(pattern=r"^[a-z0-9\-]{2,40}$")
    file_filters: list[str] = Field(default_factory=list, max_length=8)
    max_results: int = Field(20, ge=1, le=50)
    context_lines: int = Field(2, ge=0, le=12)


class CodeMatch(BaseModel):
    evidence_id: str
    path: str
    line: int
    snippet: str
    matched_term: str
    symbol: str | None = None
    symbol_kind: str | None = None
    is_definition: bool = False


class SearchCodebaseOutput(BaseModel):
    ok: bool
    repository_id: str
    query_terms: list[str] = []
    engine: str = "ripgrep"
    total_matches: int = 0
    truncated: bool = False
    matches: list[CodeMatch] = []
    error: ToolError | None = None


# ---- search_knowledge_base -----------------------------------------------------------------
class SearchKnowledgeBaseInput(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    category: str | None = Field(None, max_length=40)
    project_id: str = Field(pattern=r"^prj_[a-f0-9]{12}$|^global$")
    top_k: int = Field(5, ge=1, le=20)


class SearchKnowledgeBaseOutput(BaseModel):
    ok: bool
    query: str
    retrieval_mode: str = "lexical"
    requested_mode: str | None = None
    fallback_reason: str | None = None
    lexical_candidates: int = 0
    vector_candidates: int = 0
    context_tokens: int = 0
    results: list[dict[str, Any]] = []
    superseded_matches: list[dict[str, Any]] = Field(default_factory=list, description="Deprecated sources that matched but were down-ranked")
    error: ToolError | None = None


# ---- get_service_catalog -------------------------------------------------------------------
class GetServiceCatalogInput(BaseModel):
    domain: str | None = Field(None, max_length=40)
    service_name: str | None = Field(None, max_length=80)
    capability: str | None = Field(None, max_length=80)


class GetServiceCatalogOutput(BaseModel):
    ok: bool
    catalog_version: str | None = None
    services: list[dict[str, Any]] = []
    error: ToolError | None = None


# ---- find_similar_integrations -------------------------------------------------------------
class FindSimilarIntegrationsInput(BaseModel):
    integration_domain: str = Field(min_length=2, max_length=40)
    required_capabilities: list[str] = Field(default_factory=list, max_length=30)


class FindSimilarIntegrationsOutput(BaseModel):
    ok: bool
    integrations: list[dict[str, Any]] = []
    error: ToolError | None = None


# ---- validate_evidence ---------------------------------------------------------------------
class Claim(BaseModel):
    claim_id: str = Field(max_length=120)
    text: str = Field(max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)
    claim_type: Literal["presence", "absence"] = "presence"
    quotes: dict[str, str] = Field(default_factory=dict)
    absent_terms: list[str] = Field(default_factory=list, max_length=10)


class ValidateEvidenceInput(BaseModel):
    claims: list[Claim] = Field(default_factory=list, max_length=200)
    evidence_ids: list[str] = Field(default_factory=list, max_length=400)


class EvidenceCheck(BaseModel):
    evidence_id: str
    exists: bool
    location_valid: bool
    source_type: str | None = None
    source_path: str | None = None
    version: str | None = None
    status: str | None = None
    version_mismatch: bool = False
    deprecated_source: bool = False
    issues: list[str] = []


class ClaimCheck(BaseModel):
    claim_id: str
    reference_validity: Literal["valid", "partially_valid", "invalid", "no_references"]
    semantic_support: Literal["supported", "weak", "not_supported", "contradicted", "unverifiable"]
    support_score: float = 0.0
    quote_matches: dict[str, bool] = {}
    issues: list[str] = []


class ValidateEvidenceOutput(BaseModel):
    ok: bool
    evidence: list[EvidenceCheck] = []
    claims: list[ClaimCheck] = []
    summary: dict[str, Any] = {}
    error: ToolError | None = None
