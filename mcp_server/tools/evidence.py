"""validate_evidence: reference validity and semantic support, reported separately."""

from __future__ import annotations

import json
import re
from typing import Any

import yaml

from app.parsers.openapi import resolve_pointer
from app.retrieval.store import connect
from mcp_server.schemas import ClaimCheck, EvidenceCheck, ValidateEvidenceOutput
from mcp_server.tools.common import DocumentAccessError, allowed_repositories, get_document, norm_ws, terms
from mcp_server.tools.knowledge import load_catalog

EVIDENCE_RE = re.compile(r"^(openapi|doc|code|kb|catalog):(.+)$")


def _resolve(evidence_id: str) -> tuple[EvidenceCheck, str, str]:
    """Return (check, local_text, whole_document_text)."""
    raw_id, _, expected_version = evidence_id.partition("@")
    m = EVIDENCE_RE.match(raw_id)
    check = EvidenceCheck(evidence_id=evidence_id, exists=False, location_valid=False)
    if not m:
        check.issues.append("Unrecognised evidence id format")
        return check, "", ""
    kind, rest = m.groups()
    check.source_type = kind
    try:
        if kind in {"openapi", "doc"}:
            doc_id, _, loc = rest.partition("#")
            doc = get_document(doc_id)
            check.exists = True
            check.source_path = doc.filename
            full = doc.path.read_text(encoding="utf-8", errors="replace") if doc.path.suffix != ".pdf" else ""
            if kind == "openapi":
                spec = yaml.safe_load(full) if doc.path.suffix != ".json" else json.loads(full)
                node = resolve_pointer(spec, loc)
                check.location_valid = True
                local = yaml.safe_dump(node, sort_keys=False, default_flow_style=False)[:8000] + "\n" + loc.replace("~1", "/")
                return check, local, full
            lm = re.match(r"^L(\d+)-L(\d+)$", loc)
            if lm:
                lines = full.splitlines()
                a, b = int(lm.group(1)), int(lm.group(2))
                if 1 <= a <= b <= len(lines) + 1:
                    check.location_valid = True
                    return check, "\n".join(lines[a - 1:b]), full
                check.issues.append(f"Line range {loc} outside document ({len(lines)} lines)")
                return check, "", full
            pm = re.match(r"^p(\d+)-", loc)
            if pm and doc.path.suffix == ".pdf":
                import pymupdf

                with pymupdf.open(doc.path) as pdf:
                    page = int(pm.group(1))
                    if 1 <= page <= pdf.page_count:
                        check.location_valid = True
                        text = pdf[page - 1].get_text()
                        return check, text, "\n".join(p.get_text() for p in pdf)
            check.issues.append(f"Unrecognised location '{loc}'")
            return check, "", full
        if kind == "code":
            repo_id, _, path_loc = rest.partition(":")
            path, _, loc = path_loc.partition("#")
            root = allowed_repositories().get(repo_id)
            if root is None:
                check.issues.append("Repository not authorised")
                return check, "", ""
            from app.core.security import resolve_within

            file = resolve_within(root, path)
            if not file.is_file():
                check.issues.append("File does not exist")
                return check, "", ""
            check.exists = True
            check.source_path = path
            lines = file.read_text(errors="replace").splitlines()
            lm = re.match(r"^L(\d+)(?:-L(\d+))?$", loc)
            if lm:
                a = int(lm.group(1))
                b = int(lm.group(2) or a)
                if 1 <= a <= b <= len(lines):
                    check.location_valid = True
                    return check, "\n".join(lines[max(0, a - 4):b + 3]), "\n".join(lines)
            check.issues.append(f"Line reference {loc} outside file ({len(lines)} lines)")
            return check, "", "\n".join(lines)
        if kind == "kb":
            with connect(readonly=True) as conn:
                row = conn.execute("""SELECT c.text, c.version, c.status, c.source_path, c.doc_id FROM kb_chunks c WHERE c.chunk_id=?""",
                                   (rest,)).fetchone()
                if row is None:
                    check.issues.append("Knowledge chunk not found (document may have been re-indexed or removed)")
                    return check, "", ""
                full = "\n".join(r[0] for r in conn.execute("SELECT text FROM kb_chunks WHERE doc_id=? ORDER BY chunk_index", (row["doc_id"],)))
            check.exists = check.location_valid = True
            check.version, check.status, check.source_path = row["version"], row["status"], row["source_path"]
            check.deprecated_source = (row["status"] or "") in {"deprecated", "superseded", "retired"}
            if check.deprecated_source:
                check.issues.append("Source document is deprecated")
            if expected_version and expected_version != row["version"]:
                check.version_mismatch = True
                check.issues.append(f"Cited version {expected_version} but current version is {row['version']}")
            return check, row["text"], full
        if kind == "catalog":
            svc = next((s for s in load_catalog().get("services", []) if s["name"] == rest), None)
            if svc is None:
                check.issues.append("Service not in catalog")
                return check, "", ""
            check.exists = check.location_valid = True
            check.source_path = "service-catalog.json"
            check.status = svc.get("lifecycle")
            text = json.dumps(svc).replace("_", " ")
            return check, text, text
    except DocumentAccessError as exc:
        check.issues.append(f"{exc.code}: {exc}")
    except (KeyError, ValueError) as exc:
        if check.exists:
            check.issues.append(f"Location not found: {exc}")
        else:
            check.issues.append(str(exc)[:200])
    return check, "", ""


def validate_evidence(claims: list[dict[str, Any]], evidence_ids: list[str]) -> ValidateEvidenceOutput:
    cache: dict[str, tuple[EvidenceCheck, str, str]] = {}

    def get(eid: str):
        if eid not in cache:
            cache[eid] = _resolve(eid)
        return cache[eid]

    for eid in evidence_ids:
        get(eid)
    claim_checks = []
    for c in claims:
        eids = c.get("evidence_ids") or []
        issues: list[str] = []
        if not eids:
            claim_checks.append(ClaimCheck(claim_id=c["claim_id"], reference_validity="no_references", semantic_support="unverifiable",
                                           issues=["Unsupported assertion: no evidence cited"]))
            continue
        resolved = [get(e) for e in eids]
        valid = [r for r in resolved if r[0].exists and r[0].location_valid]
        ref_validity = "valid" if len(valid) == len(resolved) else ("partially_valid" if valid else "invalid")
        for chk, _, _ in resolved:
            if not (chk.exists and chk.location_valid):
                issues.append(f"Invalid reference {chk.evidence_id}: {'; '.join(chk.issues) or 'not found'}")
        quote_matches = {}
        for eid, quote in (c.get("quotes") or {}).items():
            chk, local, full = get(eid)
            quote_matches[eid] = bool(quote) and norm_ws(quote) in norm_ws(local or full)
            if not quote_matches[eid]:
                issues.append(f"Quoted excerpt not found at {eid}")
        if not valid:
            claim_checks.append(ClaimCheck(claim_id=c["claim_id"], reference_validity=ref_validity, semantic_support="unverifiable",
                                           quote_matches=quote_matches, issues=issues))
            continue
        if c.get("claim_type") == "absence":
            absent = c.get("absent_terms") or []
            found = [t for t in absent for _, _, full in valid if norm_ws(t) in norm_ws(full)]
            support = "contradicted" if found else "supported"
            score = 0.0 if found else 1.0
            if found:
                issues.append("Claimed-absent terms present in source: " + ", ".join(sorted(set(found))))
        else:
            claim_terms = terms(c["text"])
            source_terms: set[str] = set()
            for _, local, _ in valid:
                source_terms |= terms(local)
            score = len(claim_terms & source_terms) / len(claim_terms) if claim_terms else 0.0
            support = "supported" if score >= 0.5 else ("weak" if score >= 0.25 else "not_supported")
            if any(r[0].deprecated_source for r in valid) and all(r[0].deprecated_source for r in valid):
                issues.append("Claim relies only on deprecated sources")
                if support == "supported":
                    support = "weak"
        claim_checks.append(ClaimCheck(claim_id=c["claim_id"], reference_validity=ref_validity, semantic_support=support,
                                       support_score=round(score, 3), quote_matches=quote_matches, issues=issues))
    ev = [v[0] for v in cache.values()]
    summary = {
        "evidence_checked": len(ev),
        "evidence_valid": sum(1 for e in ev if e.exists and e.location_valid),
        "claims_checked": len(claim_checks),
        "claims_reference_valid": sum(1 for c in claim_checks if c.reference_validity == "valid"),
        "claims_supported": sum(1 for c in claim_checks if c.semantic_support == "supported"),
        "claims_weak": sum(1 for c in claim_checks if c.semantic_support == "weak"),
        "claims_unsupported": sum(1 for c in claim_checks if c.semantic_support in {"not_supported", "contradicted", "unverifiable"}),
    }
    return ValidateEvidenceOutput(ok=True, evidence=ev, claims=claim_checks, summary=summary)
