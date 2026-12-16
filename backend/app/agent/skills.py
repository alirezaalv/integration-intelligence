"""Skill registry: discovers trusted, application-owned SKILL.md files; loads full instructions only when selected."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.parsers.documents import split_front_matter


@dataclass
class Skill:
    name: str
    description: str
    path: Path
    meta: dict[str, Any]
    _body: str | None = field(default=None, repr=False)

    @property
    def allowed_tools(self) -> list[str]:
        return list(self.meta.get("allowed_tools", []))

    @property
    def tool_plan(self) -> list[dict[str, Any]]:
        return list(self.meta.get("tool_plan", []))

    @property
    def analyzers(self) -> list[str]:
        return list(self.meta.get("analyzers", []))

    def instructions(self) -> str:
        """Full Markdown body (loaded lazily, only for selected skills)."""
        if self._body is None:
            _, body, _ = split_front_matter(self.path.read_text(encoding="utf-8"))
            self._body = body.strip()
        return self._body


class SkillRegistry:
    def __init__(self, root: Path | None = None):
        self.root = (root or get_settings().skills_dir).resolve()
        self.skills: dict[str, Skill] = {}
        self.discover()

    def discover(self) -> None:
        for path in sorted(self.root.glob("*/SKILL.md")):
            # Only files physically inside the trusted skills directory; symlinks out are ignored.
            if path.is_symlink() or self.root not in path.resolve().parents:
                continue
            text = path.read_text(encoding="utf-8")
            meta, _, _ = split_front_matter(text)
            if not meta.get("name") or not meta.get("allowed_tools"):
                continue
            self.skills[meta["name"]] = Skill(name=meta["name"], description=meta.get("description", ""), path=path, meta=meta)

    def catalog(self) -> list[dict[str, Any]]:
        return [{"name": s.name, "description": s.description, "allowed_tools": s.allowed_tools, "triggers": s.meta.get("triggers", {})}
                for s in self.skills.values()]

    def select(self, intent: str, doc_kinds: set[str], domain: str | None, has_requirements: bool) -> list[tuple[Skill, str]]:
        """Return (skill, reason) for skills whose trigger conditions match."""
        chosen = []
        for s in self.skills.values():
            t = s.meta.get("triggers", {})
            if intent not in t.get("intents", []):
                continue
            reasons = []
            kinds = set(t.get("document_kinds", []))
            if kinds:
                matched = kinds & doc_kinds
                if not matched:
                    continue
                reasons.append(f"vendor documents present ({', '.join(sorted(matched))})")
            if t.get("always_for_domains"):
                if not domain:
                    continue
                reasons.append(f"integration domain identified ({domain})")
            if t.get("requires_requirements"):
                if not has_requirements:
                    continue
                reasons.append("requirements extracted")
            reasons.append(f"intent {intent}")
            chosen.append((s, "; ".join(reasons)))
        return chosen

    def get(self, name: str) -> Skill:
        return self.skills[name]
