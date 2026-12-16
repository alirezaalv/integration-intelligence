"""Evidence registry shared by analyzers: every finding refers to registered evidence ids."""

from __future__ import annotations

from app.schemas import Evidence


class EvidenceRegistry:
    def __init__(self) -> None:
        self.items: dict[str, Evidence] = {}

    def add(self, evidence: Evidence) -> str:
        existing = self.items.get(evidence.evidence_id)
        if existing is None or (not existing.excerpt and evidence.excerpt):
            self.items[evidence.evidence_id] = evidence
        return evidence.evidence_id

    def has(self, evidence_id: str) -> bool:
        return evidence_id in self.items

    def filter_known(self, ids: list[str]) -> list[str]:
        return [i for i in dict.fromkeys(ids) if i in self.items]
