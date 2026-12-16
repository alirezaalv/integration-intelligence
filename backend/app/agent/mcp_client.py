"""MCP client: spawns the local MCP server over stdio for one analysis run and calls tools through the protocol."""

from __future__ import annotations

import asyncio
import os
import sys
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from app.core.config import REPO_ROOT


@dataclass
class ToolResult:
    ok: bool
    data: dict[str, Any]
    error: str | None
    duration_ms: int
    attempts: int = 1


class McpToolSession:
    """Async context manager owning the server process lifecycle."""

    def __init__(self, project_id: str, allowed_tools: set[str] | None = None, env: dict[str, str] | None = None):
        self.project_id = project_id
        self.allowed_tools = allowed_tools
        self._stack = AsyncExitStack()
        self.session: ClientSession | None = None
        self.tools: list[dict[str, Any]] = []
        self.server_info: dict[str, Any] = {}
        self._extra_env = env or {}

    async def __aenter__(self) -> McpToolSession:
        env = {
            "PYTHONPATH": os.pathsep.join([str(REPO_ROOT / "backend"), str(REPO_ROOT)]),
            "II_PROJECT_ID": self.project_id,
            "PATH": os.environ.get("PATH", ""),
            **{k: v for k, v in os.environ.items() if k in {"DATA_DIR", "RETRIEVAL_MODE", "OLLAMA_BASE_URL", "EMBEDDING_MODEL", "HOME"}},
            **self._extra_env,
        }
        params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"], env=env, cwd=str(REPO_ROOT))
        devnull = open(os.devnull, "w")  # noqa: SIM115 - closed by the exit stack
        self._stack.callback(devnull.close)
        read, write = await self._stack.enter_async_context(stdio_client(params, errlog=devnull))
        self.session = await self._stack.enter_async_context(ClientSession(read, write))
        init = await self.session.initialize()
        self.server_info = {"name": getattr(init.server_info, "name", None), "version": getattr(init.server_info, "version", None),
                            "protocol_version": getattr(init, "protocol_version", None)}
        return self

    async def __aexit__(self, *exc) -> None:
        await self._stack.aclose()

    async def discover(self) -> list[dict[str, Any]]:
        assert self.session is not None
        listed = await self.session.list_tools()
        self.tools = [{"name": t.name, "description": t.description or "", "input_schema": t.input_schema or {},
                       "read_only": bool(getattr(t.annotations, "read_only_hint", False)) if t.annotations else False}
                      for t in listed.tools]
        return self.tools

    async def call(self, name: str, arguments: dict[str, Any], timeout: float, retries: int = 0) -> ToolResult:
        assert self.session is not None
        if self.allowed_tools is not None and name not in self.allowed_tools:
            return ToolResult(False, {}, f"Tool '{name}' is not allowlisted for this run", 0)
        if self.tools and name not in {t["name"] for t in self.tools}:
            return ToolResult(False, {}, f"Tool '{name}' is not offered by the MCP server", 0)
        attempt = 0
        start = time.perf_counter()
        last_error = None
        while attempt <= retries:
            attempt += 1
            try:
                res = await asyncio.wait_for(self.session.call_tool(name, arguments, read_timeout_seconds=timeout), timeout=timeout + 2)
                data = res.structured_content or {}
                if res.is_error:
                    text = res.content[0].text if res.content and hasattr(res.content[0], "text") else "tool error"
                    last_error = text[:400]
                    break  # protocol-level tool errors are not transient
                if data.get("ok") is False:
                    err = data.get("error") or {}
                    return ToolResult(False, data, f"{err.get('code')}: {err.get('message')}", int((time.perf_counter() - start) * 1000), attempt)
                return ToolResult(True, data, None, int((time.perf_counter() - start) * 1000), attempt)
            except TimeoutError:
                last_error = f"Timed out after {timeout:.0f}s"
            except Exception as exc:  # transport errors: retry within bounds
                last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
        return ToolResult(False, {}, last_error, int((time.perf_counter() - start) * 1000), attempt)
