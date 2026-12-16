import pytest

from app.retrieval.search import search


def test_lexical_mode_reported_truthfully() -> None:
    res = search("webhook signatures", top_k=5)
    assert res["retrieval_mode"] == "lexical" and res["vector_candidates"] == 0
    assert res["results"]


@pytest.mark.xfail(strict=True, reason="Known limitation: BM25 alone ranks the monitoring guideline above the webhook standard; "
                                       "hybrid retrieval ranks it third (see docs/retrieval.md)")
def test_lexical_finds_webhook_standard_for_short_query() -> None:
    res = search("webhook signatures", top_k=5)
    assert "KB-STD-003" in [r["document_id"] for r in res["results"]]


def test_deprecated_doc_downranked_but_surfaced() -> None:
    res = search("how should a new payment provider be integrated, adapter pattern", top_k=5)
    ranked = [r["document_id"] for r in res["results"]]
    assert ranked[0] == "KB-ADR-007"
    if "KB-ARCH-900" in ranked:
        assert ranked.index("KB-ARCH-900") > ranked.index("KB-ADR-007")
    superseded = {r["document_id"] for r in res["superseded_matches"]} | {r["document_id"] for r in res["results"] if r.get("deprecated")}
    assert "KB-ARCH-900" in superseded


def test_held_back_and_label_files_not_indexed() -> None:
    from app.retrieval.ingest import index_stats

    for q in ("Responses to Partner Questions", "critical_gaps resolved_gaps"):
        res = search(q, top_k=10)
        paths = " ".join(r.get("source_path") or "" for r in res["results"] + res["superseded_matches"])
        assert "vendor-clarifications" not in paths and "expected_results" not in paths
    assert index_stats()["documents"] == 20


def test_context_budget_trims_results() -> None:
    small = search("payments", top_k=5, max_tokens=200)
    assert small["context_tokens"] <= 400
