"""Markdown / text / PDF parsing into sections with headings, line ranges and page numbers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FRONT_MATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)
MAX_PDF_PAGES = 200


def split_front_matter(text: str) -> tuple[dict[str, Any], str, int]:
    """Return (front_matter, body, body_start_line)."""
    m = FRONT_MATTER_RE.match(text)
    if not m:
        return {}, text, 1
    try:
        meta = yaml.safe_load(m.group(1)) or {}
        if not isinstance(meta, dict):
            meta = {}
    except yaml.YAMLError:
        meta = {}
    consumed = text[: m.end()].count("\n")
    return meta, text[m.end():], consumed + 1


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "section"


def parse_markdown(text: str) -> dict[str, Any]:
    meta, body, start_line = split_front_matter(text)
    lines = body.split("\n")
    sections: list[dict[str, Any]] = []
    stack: list[tuple[int, str]] = []
    current: dict[str, Any] | None = None
    in_code = False

    def close(end_line: int) -> None:
        if current is not None:
            current["line_end"] = end_line
            current["text"] = current["text"].strip()
            if current["text"] or current["heading"]:
                sections.append(current)

    for i, line in enumerate(lines):
        lineno = start_line + i
        if line.strip().startswith("```"):
            in_code = not in_code
        m = None if in_code else HEADING_RE.match(line)
        if m:
            close(lineno - 1)
            level = len(m.group(1))
            heading = m.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, heading))
            current = {
                "heading": heading,
                "level": level,
                "heading_path": [h for _, h in stack],
                "line_start": lineno,
                "page": None,
                "text": "",
            }
        else:
            if current is None:
                current = {"heading": "", "level": 0, "heading_path": [], "line_start": lineno, "page": None, "text": ""}
            current["text"] += line + "\n"
    close(start_line + len(lines) - 1)
    for idx, s in enumerate(sections):
        s["section_id"] = f"s{idx}-{slugify(s['heading'] or 'intro')}"
    title = meta.get("title") or next((s["heading"] for s in sections if s["level"] == 1), "")
    return {"front_matter": meta, "title": title, "sections": sections, "unsupported": []}


def parse_text(text: str) -> dict[str, Any]:
    """Plain text: lines ending with ':' or in Title/UPPER case with no period are treated as headings."""
    sections: list[dict[str, Any]] = []
    current = {"heading": "", "level": 1, "heading_path": [], "line_start": 1, "page": None, "text": ""}
    lines = text.split("\n")
    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        is_heading = (
            0 < len(stripped) <= 80
            and not stripped.endswith(".")
            and (stripped.endswith(":") or stripped.isupper())
            and len(stripped.split()) <= 10
        )
        if is_heading:
            if current["text"].strip() or current["heading"]:
                current["line_end"] = i - 1
                current["text"] = current["text"].strip()
                sections.append(current)
            heading = stripped.rstrip(":")
            current = {"heading": heading, "level": 1, "heading_path": [heading], "line_start": i, "page": None, "text": ""}
        else:
            current["text"] += line + "\n"
    current["line_end"] = len(lines)
    current["text"] = current["text"].strip()
    if current["text"] or current["heading"]:
        sections.append(current)
    for idx, s in enumerate(sections):
        s["section_id"] = f"s{idx}-{slugify(s['heading'] or 'text')}"
    return {"front_matter": {}, "title": sections[0]["heading"] if sections else "", "sections": sections, "unsupported": []}


def parse_pdf(path: Path) -> dict[str, Any]:
    """Text-based PDFs only. Headings are detected from font size relative to the page body text."""
    import pymupdf

    sections: list[dict[str, Any]] = []
    unsupported: list[str] = []
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            return {"front_matter": {}, "title": "", "sections": [], "unsupported": ["Encrypted PDF is not supported"]}
        if doc.page_count > MAX_PDF_PAGES:
            unsupported.append(f"Only the first {MAX_PDF_PAGES} pages were parsed")
        current: dict[str, Any] | None = None
        for page_index in range(min(doc.page_count, MAX_PDF_PAGES)):
            page = doc[page_index]
            data = page.get_text("dict")
            spans = [(s["size"], s["text"]) for b in data.get("blocks", []) if b.get("type") == 0
                     for line in b["lines"] for s in line["spans"] if s["text"].strip()]
            if not spans:
                if page.get_images():
                    unsupported.append(f"Page {page_index + 1} contains only images (no OCR performed)")
                continue
            sizes = sorted(s for s, _ in spans)
            body_size = sizes[len(sizes) // 2]
            for b in data.get("blocks", []):
                if b.get("type") != 0:
                    continue
                for line in b["lines"]:
                    text = "".join(s["text"] for s in line["spans"]).strip()
                    if not text:
                        continue
                    size = max(s["size"] for s in line["spans"])
                    if size >= body_size * 1.15 and len(text) <= 120:
                        if current and (current["text"].strip() or current["heading"]):
                            current["text"] = current["text"].strip()
                            sections.append(current)
                        current = {"heading": text, "level": 1 if size >= body_size * 1.5 else 2, "heading_path": [text],
                                   "line_start": None, "line_end": None, "page": page_index + 1, "text": ""}
                    else:
                        if current is None:
                            current = {"heading": "", "level": 0, "heading_path": [], "line_start": None, "line_end": None,
                                       "page": page_index + 1, "text": ""}
                        current["text"] += text + "\n"
        if current and (current["text"].strip() or current["heading"]):
            current["text"] = current["text"].strip()
            sections.append(current)
    for idx, s in enumerate(sections):
        s["section_id"] = f"s{idx}-{slugify(s['heading'] or 'page')}"
    return {"front_matter": {}, "title": sections[0]["heading"] if sections else "", "sections": sections, "unsupported": unsupported}


def parse_file(path: Path) -> dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return parse_pdf(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if suffix in {".md", ".markdown"}:
        return parse_markdown(text)
    if suffix in {".txt"}:
        return parse_text(text)
    if suffix in {".yaml", ".yml", ".json"}:
        # Non-OpenAPI structured file: keep as one section so it is still searchable.
        return {"front_matter": {}, "title": path.name, "unsupported": ["Structured file parsed as plain text"],
                "sections": [{"section_id": "s0-content", "heading": path.name, "level": 1, "heading_path": [path.name],
                              "line_start": 1, "line_end": text.count("\n") + 1, "page": None, "text": text}]}
    return {"front_matter": {}, "title": "", "sections": [], "unsupported": [f"Unsupported file type {suffix}"]}
