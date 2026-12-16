"""OpenAPI 3.x parser: safe YAML/JSON loading, local-only $ref resolution, source locations.

No network access is ever performed. External references are reported as warnings.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

HTTP_METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
MAX_REF_DEPTH = 8


def _escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def pointer(*tokens: str | int) -> str:
    return "/" + "/".join(_escape(str(t)) for t in tokens) if tokens else ""


def _line_index_yaml(text: str) -> dict[str, int]:
    """Map JSON pointers to 1-based line numbers using the YAML node graph (SafeLoader)."""
    index: dict[str, int] = {}
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return index

    def walk(node: yaml.Node, path: tuple[str, ...]) -> None:
        index[pointer(*path)] = node.start_mark.line + 1
        if isinstance(node, yaml.MappingNode):
            for key_node, value_node in node.value:
                key = str(key_node.value)
                index[pointer(*path, key)] = key_node.start_mark.line + 1
                walk(value_node, (*path, key))
                index[pointer(*path, key)] = key_node.start_mark.line + 1
        elif isinstance(node, yaml.SequenceNode):
            for i, item in enumerate(node.value):
                walk(item, (*path, str(i)))

    if root is not None:
        walk(root, ())
    return index


@dataclass
class ParsedSpec:
    raw: dict[str, Any]
    text: str
    lines: dict[str, int]
    warnings: list[str] = field(default_factory=list)


def load_spec(path: Path) -> ParsedSpec:
    text = path.read_text(encoding="utf-8")
    warnings: list[str] = []
    if path.suffix.lower() == ".json":
        raw = json.loads(text)
        lines: dict[str, int] = {}
    else:
        raw = yaml.safe_load(text)
        lines = _line_index_yaml(text)
    if not isinstance(raw, dict):
        raise ValueError("Document is not an OpenAPI object")
    version = str(raw.get("openapi") or raw.get("swagger") or "")
    if not version:
        raise ValueError("Missing 'openapi' version field — not an OpenAPI document")
    if not version.startswith("3"):
        warnings.append(f"OpenAPI version {version} is not 3.x; parsing best-effort")
    try:
        from openapi_spec_validator import validate

        validate(raw)
    except Exception as exc:  # validation problems are warnings, parsing continues
        msg = str(exc).splitlines()[0][:300]
        warnings.append(f"Specification validation: {msg}")
    return ParsedSpec(raw=raw, text=text, lines=lines, warnings=warnings)


class RefResolver:
    def __init__(self, spec: ParsedSpec):
        self.spec = spec

    def resolve(self, node: Any, depth: int = 0) -> Any:
        if isinstance(node, dict) and "$ref" in node:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/"):
                self.spec.warnings.append(f"External reference not fetched: {ref}")
                return {"x-unresolved-ref": ref}
            if depth >= MAX_REF_DEPTH:
                return {"x-ref": ref, "x-truncated": True}
            target: Any = self.spec.raw
            for tok in ref[2:].split("/"):
                tok = tok.replace("~1", "/").replace("~0", "~")
                if not isinstance(target, dict) or tok not in target:
                    self.spec.warnings.append(f"Unresolvable local reference: {ref}")
                    return {"x-unresolved-ref": ref}
                target = target[tok]
            resolved = self.resolve(target, depth + 1)
            if isinstance(resolved, dict):
                resolved = {**resolved, "x-ref": ref}
            return resolved
        return node

    def deep(self, node: Any, depth: int = 0) -> Any:
        node = self.resolve(node, depth)
        if depth > MAX_REF_DEPTH:
            return node
        if isinstance(node, dict):
            return {k: self.deep(v, depth + 1) for k, v in node.items()}
        if isinstance(node, list):
            return [self.deep(v, depth + 1) for v in node]
        return node


def summarize_schema(schema: Any, resolver: RefResolver, depth: int = 0) -> dict[str, Any]:
    """Flatten a schema into {type, properties{name: {type, description, enum, format}}, required}."""
    schema = resolver.resolve(schema)
    if not isinstance(schema, dict):
        return {}
    out: dict[str, Any] = {}
    if "x-ref" in schema:
        out["ref"] = schema["x-ref"].split("/")[-1]
    if "allOf" in schema and depth < 4:
        props: dict[str, Any] = {}
        required: list[str] = []
        for part in schema["allOf"]:
            s = summarize_schema(part, resolver, depth + 1)
            props.update(s.get("properties", {}))
            required.extend(s.get("required", []))
        out.update({"type": "object", "properties": props, "required": required})
        return out
    out["type"] = schema.get("type", "object" if "properties" in schema else None)
    for key in ("description", "enum", "format"):
        if key in schema:
            out[key] = schema[key]
    if "properties" in schema and depth < 4:
        out["properties"] = {}
        for name, prop in schema["properties"].items():
            p = resolver.resolve(prop)
            if not isinstance(p, dict):
                continue
            entry: dict[str, Any] = {"type": p.get("type")}
            if "x-ref" in p:
                entry["ref"] = p["x-ref"].split("/")[-1]
                if "enum" in p:
                    entry["enum"] = p["enum"]
            for key in ("description", "enum", "format", "maxLength", "pattern"):
                if key in p:
                    entry[key] = p[key]
            if p.get("type") == "array" and isinstance(p.get("items"), dict):
                items = resolver.resolve(p["items"])
                entry["items"] = (items.get("x-ref", "").split("/")[-1] or items.get("type")) if isinstance(items, dict) else None
            out["properties"][name] = entry
        out["required"] = list(schema.get("required", []))
    if out.get("type") == "array" and "items" in schema:
        out["items"] = summarize_schema(schema["items"], resolver, depth + 1)
    return out


def _params(raw_params: list[Any], resolver: RefResolver) -> list[dict[str, Any]]:
    params = []
    for p in raw_params or []:
        p = resolver.resolve(p)
        if not isinstance(p, dict) or "name" not in p:
            continue
        schema = resolver.resolve(p.get("schema", {})) or {}
        params.append(
            {
                "name": p["name"],
                "in": p.get("in"),
                "required": bool(p.get("required", False)),
                "description": p.get("description", ""),
                "schema_type": schema.get("type") if isinstance(schema, dict) else None,
                "enum": schema.get("enum") if isinstance(schema, dict) else None,
            }
        )
    return params


def parse_spec(path: Path, document_id: str) -> dict[str, Any]:
    spec = load_spec(path)
    resolver = RefResolver(spec)
    raw = spec.raw
    info = raw.get("info", {}) or {}
    global_security = raw.get("security", []) or []

    def line_of(ptr: str) -> int | None:
        return spec.lines.get(ptr)

    def evidence_id(ptr: str) -> str:
        return f"openapi:{document_id}#{ptr}"

    operations: list[dict[str, Any]] = []
    for route, item in (raw.get("paths") or {}).items():
        item = resolver.resolve(item)
        if not isinstance(item, dict):
            continue
        shared = item.get("parameters", [])
        for method in HTTP_METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            ptr = pointer("paths", route, method)
            params = _params(list(shared) + list(op.get("parameters", [])), resolver)
            body = None
            rb = resolver.resolve(op.get("requestBody")) if op.get("requestBody") else None
            if isinstance(rb, dict):
                for media, content in (rb.get("content") or {}).items():
                    body = {"media_type": media, "required": bool(rb.get("required")), "schema": summarize_schema(content.get("schema", {}), resolver)}
                    break
            responses = {}
            for code, resp in (op.get("responses") or {}).items():
                r = resolver.resolve(resp)
                if not isinstance(r, dict):
                    continue
                schema = None
                for _media, content in (r.get("content") or {}).items():
                    schema = summarize_schema(content.get("schema", {}), resolver)
                    break
                responses[str(code)] = {
                    "description": r.get("description", ""),
                    "headers": sorted((r.get("headers") or {}).keys()),
                    "schema": schema,
                }
            security = op.get("security", global_security) or []
            operations.append(
                {
                    "operation_id": op.get("operationId") or f"{method}_{route}",
                    "method": method.upper(),
                    "path": route,
                    "summary": op.get("summary", ""),
                    "description": op.get("description", ""),
                    "tags": op.get("tags", []),
                    "parameters": params,
                    "required_headers": [p["name"] for p in params if p["in"] == "header" and p["required"]],
                    "request_body": body,
                    "responses": responses,
                    "security": [{"scheme": k, "scopes": v} for s in security for k, v in s.items()],
                    "pointer": ptr,
                    "line": line_of(ptr),
                    "evidence_id": evidence_id(ptr),
                    "deprecated": bool(op.get("deprecated", False)),
                    "callbacks": sorted((op.get("callbacks") or {}).keys()),
                }
            )

    webhooks: list[dict[str, Any]] = []
    for name, item in (raw.get("webhooks") or {}).items():
        item = resolver.resolve(item)
        for method in HTTP_METHODS:
            op = item.get(method) if isinstance(item, dict) else None
            if not isinstance(op, dict):
                continue
            ptr = pointer("webhooks", name, method)
            webhooks.append(
                {
                    "name": name,
                    "method": method.upper(),
                    "summary": op.get("summary", ""),
                    "description": op.get("description", ""),
                    "headers": [p["name"] for p in _params(op.get("parameters", []), resolver) if p["in"] == "header"],
                    "pointer": ptr,
                    "line": line_of(ptr),
                    "evidence_id": evidence_id(ptr),
                    "kind": "webhook",
                }
            )
    for op in operations:
        for cb in op["callbacks"]:
            ptr = op["pointer"] + "/callbacks/" + _escape(cb)
            webhooks.append({"name": cb, "method": "POST", "summary": f"Callback of {op['operation_id']}", "description": "",
                             "headers": [], "pointer": ptr, "line": line_of(ptr), "evidence_id": evidence_id(ptr), "kind": "callback"})

    components = raw.get("components", {}) or {}
    schemas = {}
    for name, schema in (components.get("schemas") or {}).items():
        ptr = pointer("components", "schemas", name)
        s = summarize_schema(schema, resolver)
        s.update({"pointer": ptr, "line": line_of(ptr), "evidence_id": evidence_id(ptr)})
        schemas[name] = s

    auth = []
    for name, scheme in (components.get("securitySchemes") or {}).items():
        scheme = resolver.resolve(scheme)
        ptr = pointer("components", "securitySchemes", name)
        flows = {}
        for flow_name, flow in (scheme.get("flows") or {}).items():
            flows[flow_name] = {
                "token_url": flow.get("tokenUrl"),
                "authorization_url": flow.get("authorizationUrl"),
                "refresh_url": flow.get("refreshUrl"),
                "scopes": sorted((flow.get("scopes") or {}).keys()),
            }
        auth.append(
            {
                "name": name,
                "type": scheme.get("type"),
                "scheme": scheme.get("scheme"),
                "in": scheme.get("in"),
                "header_name": scheme.get("name"),
                "description": scheme.get("description", ""),
                "flows": flows,
                "pointer": ptr,
                "line": line_of(ptr),
                "evidence_id": evidence_id(ptr),
            }
        )

    all_params = [p for op in operations for p in op["parameters"]]
    pagination_params = sorted({p["name"] for p in all_params if p["in"] == "query" and p["name"] in {
        "page", "cursor", "starting_after", "ending_before", "offset", "limit", "page_size", "per_page", "page_token", "next", "after", "before"}})
    version_headers = sorted({p["name"] for p in all_params if p["in"] == "header" and "version" in p["name"].lower()})
    has_429 = any("429" in op["responses"] for op in operations)
    retry_after = any("Retry-After" in r.get("headers", []) for op in operations for r in op["responses"].values())

    metadata = {
        "title": info.get("title", ""),
        "version": str(info.get("version", "")),
        "openapi_version": str(raw.get("openapi", "")),
        "description": info.get("description", ""),
        "servers": [s.get("url") for s in raw.get("servers", []) if isinstance(s, dict)],
        "pagination_parameters": pagination_params,
        "versioning_headers": version_headers,
        "rate_limit_signals": {"documents_429": has_429, "retry_after_header": retry_after},
        "operation_count": len(operations),
        "webhook_count": len(webhooks),
    }
    return {
        "document_id": document_id,
        "metadata": metadata,
        "operations": operations,
        "schemas": schemas,
        "auth_methods": auth,
        "webhooks": webhooks,
        "warnings": spec.warnings,
        "evidence": [
            {"evidence_id": op["evidence_id"], "location": op["pointer"], "line": op["line"],
             "excerpt": f"{op['method']} {op['path']} — {op['summary']}".strip(" —")}
            for op in operations
        ]
        + [{"evidence_id": w["evidence_id"], "location": w["pointer"], "line": w["line"], "excerpt": f"webhook {w['name']} — {w['summary']}"} for w in webhooks]
        + [{"evidence_id": a["evidence_id"], "location": a["pointer"], "line": a["line"], "excerpt": f"security scheme {a['name']} ({a['type']} {', '.join(a['flows'])})"} for a in auth],
    }


def resolve_pointer(raw: dict[str, Any], ptr: str) -> Any:
    target: Any = raw
    if ptr in ("", "/"):
        return raw
    for tok in ptr.lstrip("/").split("/"):
        tok = tok.replace("~1", "/").replace("~0", "~")
        if isinstance(target, dict) and tok in target:
            target = target[tok]
        elif isinstance(target, list) and tok.isdigit() and int(tok) < len(target):
            target = target[int(tok)]
        else:
            raise KeyError(ptr)
    return target


def looks_like_openapi(path: Path) -> bool:
    if path.suffix.lower() not in {".yaml", ".yml", ".json"}:
        return False
    try:
        head = path.read_text(encoding="utf-8")[:2000]
    except OSError:
        return False
    return "openapi" in head or "swagger" in head
