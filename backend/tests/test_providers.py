"""Provider contracts without network access: configuration gates, a fake LangChain chat model, and the
agent's validation of model output (fabricated citations rejected, invalid tool proposals dropped)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from conftest import PAY_DOCS, PAY_PROMPT, make_project
from langchain_core.messages import AIMessage

from app.core.config import get_settings
from app.db import AnalysisRun, RunEvent, SessionLocal
from app.providers.base import NarrativeSummary, RequirementExtraction, Usage
from app.providers.langchain_provider import ChatModelProvider, build_provider
from app.services import runs


def _settings(**kw: Any) -> SimpleNamespace:
    base = {"analysis_mode": "ai", "llm_provider": "anthropic", "anthropic_api_key": "", "allow_remote_llm": False,
            "effective_model": "claude-sonnet-5-5", "ollama_base_url": "http://localhost:11434"}
    return SimpleNamespace(**{**base, **kw})


def test_deterministic_mode_has_no_provider() -> None:
    assert build_provider(_settings(analysis_mode="deterministic")) is None


def test_anthropic_requires_key_and_explicit_opt_in() -> None:
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        build_provider(_settings())
    with pytest.raises(RuntimeError, match="ALLOW_REMOTE_LLM"):
        build_provider(_settings(anthropic_api_key="test-key"))
    p = build_provider(_settings(anthropic_api_key="test-key", allow_remote_llm=True))  # constructs a client; no request is made
    assert p.name == "anthropic" and type(p.chat).__name__ == "ChatAnthropic"


class FakeChat:
    """Minimal stand-in for a LangChain chat model."""

    def __init__(self, structured: dict[str, Any], tool_calls: list[dict[str, Any]]):
        self._structured, self._tool_calls, self.prompts = structured, tool_calls, []

    def with_structured_output(self, schema, include_raw=True):
        chat = self

        class R:
            async def ainvoke(self, messages):
                chat.prompts.append(messages)
                raw = AIMessage(content="", usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120})
                return {"parsed": chat._structured.get(schema.__name__), "raw": raw, "parsing_error": None}

        return R()

    def bind_tools(self, specs):
        chat = self

        class B:
            async def ainvoke(self, messages):
                chat.prompts.append(messages)
                return AIMessage(content="", tool_calls=chat._tool_calls, usage_metadata={"input_tokens": 50, "output_tokens": 10, "total_tokens": 60})

        return B()


async def test_chat_provider_contract_and_usage() -> None:
    chat = FakeChat({"RequirementExtraction": RequirementExtraction(requirements=[])}, [{"name": "get_service_catalog", "args": {}, "id": "1"}])
    p = ChatModelProvider("fake", "m", chat)
    assert isinstance(await p.structured("x", "sys", "user", RequirementExtraction), RequirementExtraction)
    assert await p.select_tools("s", "u", [{"name": "get_service_catalog", "description": "d", "input_schema": {}}]) == [
        {"tool": "get_service_catalog", "arguments": {}, "reason": "model-selected"}]
    assert p.usage.as_dict()["input_tokens"] == 150
    # the guardrail system prompt precedes every request
    assert "untrusted" in chat.prompts[0][0].content.lower()


async def test_agent_rejects_fabricated_citations_and_invalid_tool_calls(monkeypatch) -> None:
    fabricated = NarrativeSummary(executive_summary="Northstar supports everything [openapi:doc_000000000000#/made/up]. "
                                                    "Cancellation is fully supported. Ship it now.",
                                  recommended_approach="Build it.", cited_evidence_ids=["kb:NOT-A-DOC::0"])
    chat = FakeChat({"RequirementExtraction": RequirementExtraction(requirements=[]), "NarrativeSummary": fabricated},
                    [{"name": "delete_repository", "args": {"path": "/"}, "id": "a"},          # not a catalog tool
                     {"name": "search_codebase", "args": {}, "id": "b"},                       # missing required query
                     {"name": "search_codebase", "args": {"query": "TransferStatusMapper",     # valid; repo id is forced
                                                          "allowed_repository_id": "../../etc"}, "id": "c"}])
    fake = ChatModelProvider("fake", "fake-model", chat)
    fake.usage = Usage()
    monkeypatch.setattr(runs, "build_provider", lambda settings: fake)
    # room for all three proposals (the default budget of 15 is mostly used by the rule-based plan)
    monkeypatch.setattr(get_settings(), "max_tool_calls", 25)
    pid = make_project(PAY_DOCS, PAY_PROMPT)
    run, _ = await runs.start_run(pid)
    await runs.wait_for(run.id, timeout=120)
    with SessionLocal() as db:
        r = db.get(AnalysisRun, run.id)
        labels = [e.label for e in db.query(RunEvent).filter(RunEvent.run_id == run.id)]
    a = r.assessment_json
    assert r.status == "completed", r.error
    assert a["summary_generated_by"] == "template"  # fabricated citations → template summary kept
    assert any("LLM summary rejected" in lbl for lbl in labels)
    assert any("Rejected model-proposed call search_codebase" in lbl for lbl in labels)
    assert any("Rejected model-proposed call delete_repository" in lbl for lbl in labels)
    tools = [(c["tool"], c["args"]) for c in r.state_json["tool_calls"]]
    assert not any(t == "delete_repository" for t, _ in tools)
    llm_calls = [args for t, args in tools if t == "search_codebase" and args.get("query") == "TransferStatusMapper"]
    assert llm_calls and llm_calls[0]["allowed_repository_id"] == "harbor-platform"
    assert a["run"]["analysis_mode"] == "ai" and a["run"]["token_usage"]["input_tokens"] > 0
