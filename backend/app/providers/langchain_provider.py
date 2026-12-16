"""Anthropic and Ollama providers built on LangChain chat models (structured output + tool calling)."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from app.providers.base import SYSTEM_GUARDRAIL, Usage


class ChatModelProvider:
    def __init__(self, name: str, model: str, chat_model: Any):
        self.name = name
        self.model = model
        self.chat = chat_model
        self.usage = Usage()

    def _record(self, purpose: str, msg: Any) -> None:
        meta = getattr(msg, "usage_metadata", None) or {}
        self.usage.add(purpose, int(meta.get("input_tokens", 0)), int(meta.get("output_tokens", 0)))

    async def structured(self, purpose: str, system: str, user: str, schema: type[BaseModel]) -> BaseModel:
        runnable = self.chat.with_structured_output(schema, include_raw=True)
        out = await runnable.ainvoke([SystemMessage(SYSTEM_GUARDRAIL + "\n\n" + system), HumanMessage(user)])
        self._record(purpose, out.get("raw"))
        if out.get("parsing_error") or out.get("parsed") is None:
            raise ValueError(f"Structured output failed: {out.get('parsing_error')}")
        return out["parsed"]

    async def select_tools(self, system: str, user: str, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        specs = [{"type": "function", "function": {"name": t["name"], "description": t["description"][:900],
                                                   "parameters": t["input_schema"] or {"type": "object", "properties": {}}}} for t in tools]
        bound = self.chat.bind_tools(specs)
        msg = await bound.ainvoke([SystemMessage(SYSTEM_GUARDRAIL + "\n\n" + system), HumanMessage(user)])
        self._record("tool_selection", msg)
        return [{"tool": tc["name"], "arguments": tc.get("args") or {}, "reason": "model-selected"} for tc in (getattr(msg, "tool_calls", None) or [])]


def build_provider(settings) -> ChatModelProvider | None:
    """Return a provider when AI mode is configured and allowed; None means rules-only mode."""
    if settings.analysis_mode != "ai":
        return None
    if settings.llm_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("ANALYSIS_MODE=ai with LLM_PROVIDER=anthropic requires ANTHROPIC_API_KEY")
        if not settings.allow_remote_llm:
            raise RuntimeError("Sending documents to a remote LLM requires ALLOW_REMOTE_LLM=true (explicit opt-in)")
        from langchain_anthropic import ChatAnthropic

        model = settings.effective_model
        return ChatModelProvider("anthropic", model, ChatAnthropic(model=model, api_key=settings.anthropic_api_key, max_tokens=2048,
                                                                   temperature=0, timeout=60, max_retries=1))
    from langchain_ollama import ChatOllama

    model = settings.effective_model
    return ChatModelProvider("ollama", model, ChatOllama(model=model, base_url=settings.ollama_base_url, temperature=0, num_ctx=8192))
