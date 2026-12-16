"""Deterministic requirement and constraint extraction from the prompt and requirement documents."""

from __future__ import annotations

import re
from typing import Any

from app.analysis.lexicon import config, detect_actions, detect_objects, phrase_in
from app.schemas import Constraint, Requirement

LIST_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(?:\*\*)?(MUST|SHOULD|COULD|MAY)?(?:\*\*)?\s*[:\-–]?\s*(.+?)\s*$", re.I)
REQ_HEADINGS = re.compile(r"requirement|user stor|capabilit|scope|must have|features", re.I)


def _priority(text: str, default: str = "must") -> str:
    lowered = text.lower()
    markers = config()["priority_markers"]
    for prio in ("could", "must", "should"):
        if any(phrase_in(m, lowered) for m in markers[prio]):
            return prio
    return default


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" .;")
    return text[:1].upper() + text[1:] if text else text


def split_capability_clauses(sentence: str) -> list[str]:
    """'Customers should be able to initiate transfers, track their status, cancel pending transfers and receive
    notifications' → ['initiate transfers', 'track their status', 'cancel pending transfers', 'receive notifications']."""
    # "We want to integrate X so (that) customers can A and B" -> the capabilities follow the purpose clause.
    purpose = re.search(r"\bso(?: that)?\b.*?\b(?:can|could|will be able to|are able to|be able to|able to)\s+(.+)", sentence, re.I)
    m = purpose or re.search(r"(?:(?:should|must|will|to) be able to|be able to|able to|needs? to|wants? to|can|should|must)\s+(.+)", sentence, re.I)
    body = m.group(1) if m else sentence
    parts = re.split(r",\s*(?:and\s+)?|\s+and\s+(?=[a-z]+\s)", body)
    return [p.strip(" .") for p in parts if len(p.strip().split()) >= 2]


def extract_from_documents(docs: list[dict[str, Any]], domain: str | None) -> list[Requirement]:
    reqs: list[Requirement] = []
    for doc in docs:
        in_req_section = False
        heading = ""
        for lineno, line in enumerate(doc["text"].splitlines(), start=1):
            h = re.match(r"^#{1,6}\s+(.*)", line)
            if h:
                heading = h.group(1)
                in_req_section = bool(REQ_HEADINGS.search(heading)) and not re.search(r"constraint|success|non-goal|out of scope", heading, re.I)
                continue
            if not in_req_section:
                continue
            m = LIST_ITEM.match(line)
            if not m:
                continue
            marker, body = m.group(1), m.group(2)
            prio = {"MUST": "must", "SHOULD": "should", "COULD": "could", "MAY": "could"}.get((marker or "").upper()) or _priority(body)
            actions = detect_actions(body)
            if not actions:
                continue
            reqs.append(Requirement(id="", text=_clean(body), priority=prio, concepts=actions, objects=detect_objects(body, domain),
                                    source=f"document:{doc['filename']}", evidence_ids=[f"doc:{doc['id']}#L{lineno}-L{lineno}"]))
    return reqs


def extract_from_prompt(prompt: str, domain: str | None) -> list[Requirement]:
    reqs: list[Requirement] = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", prompt):
        if not sentence.strip():
            continue
        prio = _priority(sentence)
        # Timeline/constraint-only clauses are handled by extract_constraints.
        clauses = split_capability_clauses(sentence)
        for clause in clauses:
            if re.search(r"\b(launch|go live|ship|deliver)\b.*\b(within|by)\b", clause, re.I):
                continue
            actions = detect_actions(clause)
            if not actions:
                continue
            reqs.append(Requirement(id="", text=_clean(clause), priority=prio, concepts=actions,
                                    objects=detect_objects(clause, domain), source="prompt"))
    return reqs


def merge_requirements(primary: list[Requirement], secondary: list[Requirement]) -> list[Requirement]:
    """Keep document requirements; add prompt requirements whose concept set is not already covered."""
    merged = list(primary)
    covered: set[str] = {c for r in primary for c in r.concepts}
    for r in secondary:
        if set(r.concepts) <= covered:
            continue
        merged.append(r)
        covered |= set(r.concepts)
    for i, r in enumerate(merged, start=1):
        r.id = f"REQ-{i}"
    return merged


def extract_constraints(prompt: str, docs: list[dict[str, Any]]) -> list[Constraint]:
    out: list[Constraint] = []
    sources = [("prompt", prompt)] + [(f"document:{d['filename']}", d["text"]) for d in docs]
    seen = set()
    for source, text in sources:
        for kind, patterns in config()["constraint_patterns"].items():
            for pat in patterns:
                for m in re.finditer(pat, text, re.I):
                    start = text.rfind("\n", 0, m.start()) + 1
                    end = text.find("\n", m.end())
                    sentence = text[start: end if end != -1 else len(text)].strip(" -*")
                    sentence = re.split(r"(?<=[.!?])\s+", sentence)
                    sentence = next((s for s in sentence if m.group(0).lower() in s.lower()), m.group(0))
                    key = (kind, sentence.lower() if isinstance(sentence, str) else m.group(0).lower())
                    if key in seen:
                        continue
                    seen.add(key)
                    value = " ".join(g for g in m.groups() if g) if m.groups() else None
                    out.append(Constraint(kind=kind, text=_clean(sentence), value=value, source=source))
    return out


def extract_success_criteria(docs: list[dict[str, Any]]) -> list[str]:
    out = []
    for doc in docs:
        in_section = False
        for line in doc["text"].splitlines():
            h = re.match(r"^#{1,6}\s+(.*)", line)
            if h:
                in_section = bool(re.search(r"success|metric|kpi", h.group(1), re.I))
                continue
            m = LIST_ITEM.match(line)
            if in_section and m:
                out.append(_clean(m.group(2)))
            elif in_section and line.strip() and not line.startswith("#"):
                out.append(_clean(line))
    return out


TIMELINE_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}


def timeline_weeks(constraints: list[Constraint]) -> float | None:
    for c in constraints:
        if c.kind != "timeline" or not c.value:
            continue
        parts = c.value.split()
        if len(parts) < 2:
            continue
        n = TIMELINE_WORDS.get(parts[0].lower()) or (int(parts[0]) if parts[0].isdigit() else None)
        if n is None:
            continue
        unit = parts[1].lower()
        return n / 7 if unit.startswith("day") else n * 4.3 if unit.startswith("month") else float(n)
    return None


def extract_objectives(prompt: str, docs: list[dict[str, Any]]) -> list[str]:
    out = []
    for doc in docs:
        in_section = False
        buf: list[str] = []
        for line in doc["text"].splitlines():
            h = re.match(r"^#{1,6}\s+(.*)", line)
            if h:
                if buf:
                    out.append(_clean(" ".join(buf)))
                    buf = []
                in_section = bool(re.search(r"goal|objective|problem|background", h.group(1), re.I))
                continue
            if in_section and line.strip():
                buf.append(line.strip(" -*"))
        if buf:
            out.append(_clean(" ".join(buf)))
    if not out:
        first = re.split(r"(?<=[.!?])\s+", prompt.strip())[0]
        if first:
            out.append(_clean(first))
    return out
