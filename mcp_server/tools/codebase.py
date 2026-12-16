"""search_codebase: bounded, read-only ripgrep search over an allowlisted repository."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from app.core.config import get_settings
from mcp_server.schemas import CodeMatch, SearchCodebaseOutput, ToolError
from mcp_server.tools.common import allowed_repositories

GLOB_RE = re.compile(r"^[A-Za-z0-9_*.\-/{},]+$")
CODE_SUFFIXES = (".cs", ".ts", ".tsx", ".js", ".py", ".java", ".go", ".yaml", ".yml", ".json", ".md")
SYMBOL_RE = re.compile(
    r"\b(?:(interface|class|record|enum|struct|type)\s+([A-Z][A-Za-z0-9_]*))"
    r"|\b(?:public|private|internal|protected|static|async|export)[\w<>\[\],?\s]*?\s([A-Z][A-Za-z0-9_]*|[a-z][A-Za-z0-9_]*)\s*\(")


def _symbol(line: str) -> tuple[str | None, str | None]:
    m = SYMBOL_RE.search(line)
    if not m:
        return None, None
    if m.group(2):
        return m.group(2), m.group(1)
    return m.group(3), "method"


def _split_terms(query: str) -> list[str]:
    terms = [t.strip() for t in query.split("|")]
    return [t for t in dict.fromkeys(terms) if len(t) >= 2][:8]


def search_codebase(query: str, allowed_repository_id: str, file_filters: list[str] | None = None, max_results: int = 20,
                    context_lines: int = 2) -> SearchCodebaseOutput:
    repos = allowed_repositories()
    if allowed_repository_id not in repos:
        return SearchCodebaseOutput(ok=False, repository_id=allowed_repository_id,
                                    error=ToolError(code="forbidden", message=f"Repository '{allowed_repository_id}' is not authorised"))
    root = repos[allowed_repository_id].resolve()
    terms = _split_terms(query)
    if not terms:
        return SearchCodebaseOutput(ok=False, repository_id=allowed_repository_id, error=ToolError(code="invalid_query", message="No search terms"))
    for f in file_filters or []:
        if not GLOB_RE.match(f) or ".." in f or f.startswith("/"):
            return SearchCodebaseOutput(ok=False, repository_id=allowed_repository_id,
                                        error=ToolError(code="invalid_filter", message=f"File filter '{f}' is not allowed"))
    rg = shutil.which("rg")
    raw: list[tuple[str, int, str, str]] = []  # (relpath, line, text, term)
    engine = "ripgrep"
    timeout = get_settings().tool_timeout_seconds
    if rg:
        args = [rg, "--json", "--fixed-strings", "--ignore-case", "--max-count", "15", "--max-filesize", "1M", "--no-follow"]
        for f in file_filters or []:
            args += ["--glob", f]
        for t in terms:
            args += ["-e", t]
        args += ["--", str(root)]
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False, shell=False)
        except subprocess.TimeoutExpired:
            return SearchCodebaseOutput(ok=False, repository_id=allowed_repository_id, error=ToolError(code="timeout", message="Code search timed out"))
        for line in proc.stdout.splitlines():
            try:
                evt = json.loads(line)
            except json.JSONDecodeError:
                continue
            if evt.get("type") != "match":
                continue
            data = evt["data"]
            path = Path(data["path"]["text"]).resolve()
            if root not in path.parents:
                continue
            text = data["lines"].get("text", "").rstrip("\n")
            sub = data.get("submatches") or [{}]
            term = (sub[0].get("match") or {}).get("text", terms[0])
            raw.append((str(path.relative_to(root)), data["line_number"], text, term))
    else:  # pure-Python fallback with the same guarantees
        engine = "python"
        lowered = [t.lower() for t in terms]
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.is_symlink() or path.suffix not in CODE_SUFFIXES or path.stat().st_size > 1_000_000:
                continue
            for n, text in enumerate(path.read_text(errors="replace").splitlines(), start=1):
                hit = next((t for t, lt in zip(terms, lowered, strict=True) if lt in text.lower()), None)
                if hit:
                    raw.append((str(path.relative_to(root)), n, text, hit))

    matches: list[CodeMatch] = []
    file_cache: dict[str, list[str]] = {}
    for rel, lineno, text, term in raw:
        lines = file_cache.setdefault(rel, (root / rel).read_text(errors="replace").splitlines())
        lo, hi = max(1, lineno - context_lines), min(len(lines), lineno + context_lines)
        snippet = "\n".join(f"{i:>4}  {lines[i - 1]}" for i in range(lo, hi + 1))
        symbol, kind = _symbol(text)
        is_def = bool(symbol and kind in {"interface", "class", "record", "enum", "struct", "type"} and term.lower() in symbol.lower())
        matches.append(CodeMatch(evidence_id=f"code:{allowed_repository_id}:{rel}#L{lineno}", path=rel, line=lineno, snippet=snippet,
                                 matched_term=term, symbol=symbol, symbol_kind=kind, is_definition=is_def))
    # Rank: type definitions, then method declarations, then one plain match per (file, term), then repeats.
    defs = sorted([m for m in matches if m.is_definition], key=lambda m: (m.path, m.line))
    methods = sorted([m for m in matches if not m.is_definition and m.symbol_kind == "method"
                      and m.symbol and m.matched_term.lower() in m.symbol.lower()], key=lambda m: (m.path, m.line))
    taken = {id(m) for m in defs + methods}
    seen: set[tuple[str, str]] = set()
    primary, rest = [], []
    for m in sorted(matches, key=lambda m: (m.path, m.line)):
        if id(m) in taken:
            continue
        key = (m.path, m.matched_term.lower())
        (rest if key in seen else primary).append(m)
        seen.add(key)
    ordered = defs + methods + primary + rest
    return SearchCodebaseOutput(ok=True, repository_id=allowed_repository_id, query_terms=terms, engine=engine,
                                total_matches=len(ordered), truncated=len(ordered) > max_results, matches=ordered[:max_results])
