"""Path guards, redaction and input limits shared by the API, agent and MCP server."""

from __future__ import annotations

import re
from pathlib import Path

ALLOWED_UPLOAD_SUFFIXES = {".yaml", ".yml", ".json", ".md", ".markdown", ".txt", ".pdf"}

_SECRET_PATTERNS = [
    (re.compile(r"(?i)(api[_-]?key|secret|password|token|authorization)(\"?\s*[:=]\s*\"?)([^\s\",}]+)"), r"\1\2[REDACTED]"),
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}"), "[REDACTED]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{8,}"), "Bearer [REDACTED]"),
]

SENSITIVE_ARG_KEYS = {"api_key", "token", "secret", "password", "authorization", "client_secret"}


class PathNotAllowed(ValueError):
    pass


def resolve_within(root: Path, relative: str | Path) -> Path:
    """Resolve *relative* under *root*, rejecting traversal, absolute paths and symlink escapes."""
    rel = Path(relative)
    if rel.is_absolute() or any(part == ".." for part in rel.parts):
        raise PathNotAllowed(f"Path '{relative}' is not allowed")
    root_resolved = root.resolve()
    candidate = (root_resolved / rel).resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise PathNotAllowed(f"Path '{relative}' escapes the allowed root")
    return candidate


def is_within(root: Path, path: Path) -> bool:
    root_resolved = root.resolve()
    p = path.resolve()
    return p == root_resolved or root_resolved in p.parents


def redact(text: str) -> str:
    for pattern, repl in _SECRET_PATTERNS:
        text = pattern.sub(repl, text)
    return text


def redact_args(args: dict) -> dict:
    out: dict = {}
    for k, v in args.items():
        if k.lower() in SENSITIVE_ARG_KEYS:
            out[k] = "[REDACTED]"
        elif isinstance(v, str):
            out[k] = redact(v)
        elif isinstance(v, dict):
            out[k] = redact_args(v)
        else:
            out[k] = v
    return out


def validate_upload(filename: str, size: int, max_bytes: int) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise ValueError(f"File type '{suffix}' is not supported. Allowed: {sorted(ALLOWED_UPLOAD_SUFFIXES)}")
    if size > max_bytes:
        raise ValueError(f"File exceeds the {max_bytes // 1024} KiB limit")
    if size == 0:
        raise ValueError("File is empty")
    name = Path(filename).name
    if not re.fullmatch(r"[A-Za-z0-9._\- ]{1,128}", name):
        raise ValueError("File name contains unsupported characters")
    return name
