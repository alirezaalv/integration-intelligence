"""Ollama embedding client (nomic-embed-text). Returns None when embeddings are unavailable."""

from __future__ import annotations

import logging

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)
_status: dict[str, object] = {"available": None, "reason": "not checked"}


def embedding_status() -> dict[str, object]:
    return dict(_status)


def embed(texts: list[str], kind: str = "document", timeout: float = 60.0) -> list[list[float]] | None:
    """Embed texts with the configured Ollama model. `kind` selects the nomic task prefix."""
    settings = get_settings()
    prefix = "search_query: " if kind == "query" else "search_document: "
    try:
        resp = httpx.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/embed",
            json={"model": settings.embedding_model, "input": [prefix + t for t in texts]},
            timeout=timeout,
        )
        resp.raise_for_status()
        vectors = resp.json().get("embeddings")
        if not vectors or len(vectors) != len(texts):
            raise ValueError("embedding response size mismatch")
        _status.update(available=True, reason=f"ollama:{settings.embedding_model}")
        return vectors
    except Exception as exc:  # network down, model missing, etc.
        _status.update(available=False, reason=f"{type(exc).__name__}: {str(exc)[:160]}")
        log.info("Embeddings unavailable: %s", _status["reason"])
        return None


def probe() -> dict[str, object]:
    """Live check: is the Ollama server reachable and is the embedding model pulled?"""
    settings = get_settings()
    try:
        resp = httpx.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags", timeout=3)
        resp.raise_for_status()
        names = {m.get("name", "").split(":")[0] for m in resp.json().get("models", [])}
        ok = settings.embedding_model.split(":")[0] in names
        return {"available": ok, "reason": f"ollama:{settings.embedding_model}" if ok else f"model {settings.embedding_model} not pulled",
                "models": sorted(names)}
    except Exception as exc:
        return {"available": False, "reason": f"Ollama unreachable at {settings.ollama_base_url} ({type(exc).__name__})", "models": []}
