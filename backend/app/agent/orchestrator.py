"""LangGraph orchestrator: one agent, explicit plan-and-execute graph with a bounded tool loop over MCP.

Nodes: validate_input → classify_intent → extract_requirements → select_skills → create_investigation_plan →
discover_tools → execute_tool_batch → assemble_context → evaluate_evidence → decide_next_action →
(execute_tool_batch | generate_recommendation) → validate_output → persist_assessment → await_human_feedback.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent import planner
from app.agent.context import build_analysis_context, context_categories, render_context
from app.agent.mcp_client import McpToolSession
from app.agent.skills import SkillRegistry
from app.agent.state import AgentState
from app.agent.validators import build_claims, validate_output
from app.analysis.builder import analysis_draft, build_assessment, requirement_key
from app.analysis.intent import INTENT_LABELS, classify_intent, detect_domain
from app.analysis.lexicon import detect_actions, detect_objects
from app.analysis.requirements import (
    extract_constraints,
    extract_from_documents,
    extract_from_prompt,
    extract_objectives,
    extract_success_criteria,
    merge_requirements,
)
from app.core.config import Settings
from app.core.security import redact_args
from app.providers.base import NarrativeSummary, RequirementExtraction

Emit = Callable[..., Awaitable[None]]


def summarize_result(tool: str, data: dict[str, Any]) -> dict[str, Any]:
    """Compact, non-sensitive result summary for the execution timeline."""
    if tool == "parse_openapi":
        return {"title": data.get("metadata", {}).get("title"), "operations": len(data.get("operations", [])), "webhooks": len(data.get("webhooks", [])),
                "auth_schemes": len(data.get("auth_methods", [])), "warnings": len(data.get("warnings", [])),
                "sources": [f"{o['method']} {o['path']}" for o in data.get("operations", [])][:8]}
    if tool == "parse_document":
        return {"title": data.get("title"), "sections": len(data.get("sections", [])), "file": data.get("filename"),
                "flagged_sections": sum(1 for s in data.get("sections", []) if "vague_language" in s.get("signals", [])),
                "sources": [" > ".join(s["heading_path"]) for s in data.get("sections", [])][:6]}
    if tool == "search_codebase":
        return {"matches": data.get("total_matches", 0), "returned": len(data.get("matches", [])), "engine": data.get("engine"),
                "definitions": [f"{m['symbol']} ({m['path']}:{m['line']})" for m in data.get("matches", []) if m.get("is_definition")][:8],
                "sources": list(dict.fromkeys(f"{m['path']}:{m['line']}" for m in data.get("matches", [])))[:8]}
    if tool == "search_knowledge_base":
        return {"results": len(data.get("results", [])), "retrieval_mode": data.get("retrieval_mode"), "fallback_reason": data.get("fallback_reason"),
                "sources": [f"{r['document_id']} · {r.get('section')}" + (" (deprecated)" if r.get("deprecated") else "") for r in data.get("results", [])][:8]}
    if tool == "get_service_catalog":
        return {"services": len(data.get("services", [])), "sources": [s["name"] for s in data.get("services", [])]}
    if tool == "find_similar_integrations":
        return {"integrations": len(data.get("integrations", [])),
                "sources": [f"{i['integration']} (similarity {i['similarity']})" for i in data.get("integrations", [])]}
    if tool == "validate_evidence":
        return {**data.get("summary", {}), "sources": []}
    return {}


def evidence_count(tool: str, data: dict[str, Any]) -> int:
    return {"parse_openapi": len(data.get("operations", [])) + len(data.get("webhooks", [])), "parse_document": len(data.get("sections", [])),
            "search_codebase": len(data.get("matches", [])), "search_knowledge_base": len(data.get("results", [])),
            "get_service_catalog": len(data.get("services", [])), "find_similar_integrations": len(data.get("integrations", [])),
            "validate_evidence": len(data.get("evidence", []))}.get(tool, 0)


class AnalysisAgent:
    def __init__(self, settings: Settings, emit: Emit, persist: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
                 provider: Any = None, registry: SkillRegistry | None = None, mcp_env: dict[str, str] | None = None):
        self.settings = settings
        self.emit = emit
        self.persist = persist
        self.provider = provider
        self.registry = registry or SkillRegistry()
        self.session: McpToolSession | None = None
        self.mcp_env = mcp_env or {}
        self.cache: dict[str, dict[str, Any]] = {}
        self.graph = self._build_graph()

    # ------------------------------------------------------------------ graph
    def _build_graph(self):
        g = StateGraph(AgentState)
        for name in ["validate_input", "classify_intent", "extract_requirements", "select_skills", "create_investigation_plan", "discover_tools",
                     "execute_tool_batch", "assemble_context", "evaluate_evidence", "decide_next_action", "generate_recommendation",
                     "validate_output", "persist_assessment", "await_human_feedback"]:
            g.add_node(name, self._wrap(name, getattr(self, name)))
        g.add_edge(START, "validate_input")
        g.add_conditional_edges("validate_input", lambda s: "generate_recommendation" if s.get("assessment_status") == "invalid_input" else "classify_intent")
        g.add_conditional_edges("classify_intent", lambda s: "extract_requirements" if s["intent_info"]["supported"] else "generate_recommendation")
        g.add_edge("extract_requirements", "select_skills")
        g.add_edge("select_skills", "create_investigation_plan")
        g.add_edge("create_investigation_plan", "discover_tools")
        g.add_edge("discover_tools", "execute_tool_batch")
        g.add_edge("execute_tool_batch", "assemble_context")
        g.add_edge("assemble_context", "evaluate_evidence")
        g.add_edge("evaluate_evidence", "decide_next_action")
        g.add_conditional_edges("decide_next_action", lambda s: s["next_action"], {"execute": "execute_tool_batch", "generate": "generate_recommendation"})
        g.add_edge("generate_recommendation", "validate_output")
        g.add_edge("validate_output", "persist_assessment")
        g.add_edge("persist_assessment", "await_human_feedback")
        g.add_edge("await_human_feedback", END)
        return g.compile()

    def _wrap(self, name: str, fn):
        async def node(state: AgentState) -> dict[str, Any]:
            start = time.perf_counter()
            await self.emit(node=name, status="started", label=NODE_LABELS.get(name, name))
            try:
                update = await fn(state) or {}
            except Exception as exc:
                await self.emit(node=name, status="failed", label=NODE_LABELS.get(name, name), error=f"{type(exc).__name__}: {exc}",
                                duration_ms=int((time.perf_counter() - start) * 1000))
                raise
            summary = update.pop("_summary", None)
            await self.emit(node=name, status="completed", label=NODE_LABELS.get(name, name), duration_ms=int((time.perf_counter() - start) * 1000),
                            result_summary=summary)
            return update
        return node

    async def run(self, inputs: dict[str, Any]) -> dict[str, Any]:
        state: dict[str, Any] = {**inputs, "started_at": time.time(), "iteration_count": 0, "tool_call_count": 0, "tool_calls": [],
                                 "tool_results": {}, "errors": [], "unresolved_items": [], "token_usage": {}, "investigation_plan": []}
        async with McpToolSession(inputs["project_id"], env=self.mcp_env) as session:
            self.session = session
            try:
                final = await asyncio.wait_for(self.graph.ainvoke(state, {"recursion_limit": 80}), timeout=self.settings.analysis_timeout_seconds)
            finally:
                self.session = None
        return final

    # ------------------------------------------------------------------ nodes
    async def validate_input(self, s: AgentState) -> dict[str, Any]:
        prompt = (s.get("user_prompt") or "").strip()
        docs = s.get("documents", [])
        problems = []
        if len(prompt) < 10 and not any(d["kind"] == "requirements" for d in docs):
            problems.append("Describe what you want to integrate (at least one sentence) or attach a requirements document.")
        if len(prompt) > 8000:
            problems.append("Prompt is longer than 8000 characters.")
        for d in docs:
            if not Path(d["path"]).is_file():
                problems.append(f"Document {d['filename']} is missing on disk.")
        fp = hashlib.sha256(json.dumps({"prompt": prompt, "docs": sorted(d["sha256"] for d in docs),
                                        "reviews": [r["id"] for r in s.get("reviews", [])], "mode": self.settings.analysis_mode},
                                       sort_keys=True).encode()).hexdigest()
        update = {"input_fingerprint": fp, "document_ids": [d["id"] for d in docs],
                  "_summary": {"documents": len(docs), "kinds": sorted({d["kind"] for d in docs}), "prompt_chars": len(prompt)}}
        if problems:
            update.update(assessment_status="invalid_input", errors=problems, intent="ambiguous",
                          intent_info={"intent": "ambiguous", "supported": False, "explanation": " ".join(problems)})
        return update

    async def classify_intent(self, s: AgentState) -> dict[str, Any]:
        docs = s.get("documents", [])
        req_texts = [Path(d["path"]).read_text(encoding="utf-8", errors="replace") for d in docs if d["kind"] == "requirements"]
        info = classify_intent(s["user_prompt"], has_vendor_docs=any(d["kind"] in {"openapi", "vendor_doc"} for d in docs))
        vendor_texts = []
        for d in docs:
            if d["kind"] == "openapi":
                vendor_texts.append(Path(d["path"]).read_text(encoding="utf-8", errors="replace")[:4000])
        dom = detect_domain([s["user_prompt"]] + req_texts + vendor_texts)
        update = {"intent": info["intent"], "intent_info": info, "domain": dom.get("domain"), "domain_label": dom.get("label"),
                  "_summary": {"intent": info["intent"], "label": INTENT_LABELS.get(info["intent"]), "supported": info["supported"],
                               "domain": dom.get("domain"), "method": "rules", "explanation": info["explanation"]}}
        if not info["supported"]:
            update["assessment_status"] = "clarification_needed"
        return update

    async def extract_requirements(self, s: AgentState) -> dict[str, Any]:
        docs = [{"id": d["id"], "filename": d["filename"], "text": Path(d["path"]).read_text(encoding="utf-8", errors="replace")}
                for d in s.get("documents", []) if d["kind"] == "requirements"]
        domain = s.get("domain")
        reqs = merge_requirements(extract_from_documents(docs, domain), extract_from_prompt(s["user_prompt"], domain))
        method = "rules"
        if self.provider is not None:
            try:
                user = f"Business request:\n{s['user_prompt']}\n\n" + "\n\n".join(f"Requirements document {d['filename']}:\n{d['text'][:4000]}" for d in docs)
                out: RequirementExtraction = await self.provider.structured(
                    "requirement_extraction", "Extract atomic business requirements with MoSCoW priority (must/should/could). Do not invent "
                    "requirements that are not stated.", user, RequirementExtraction)
                llm_reqs = []
                for item in out.requirements[:15]:
                    concepts = detect_actions(item.text)
                    if not concepts:
                        continue  # requirements must map to an analysable capability
                    from app.schemas import Requirement

                    prio = item.priority.lower() if item.priority.lower() in {"must", "should", "could"} else "should"
                    llm_reqs.append(Requirement(id="", text=item.text.strip()[:300], priority=prio, concepts=concepts,
                                                objects=detect_objects(item.text, domain), source="prompt", extracted_by="llm"))
                if llm_reqs:
                    reqs = merge_requirements([r for r in reqs if r.source.startswith("document:")], llm_reqs)
                    method = "llm+rules"
            except Exception as exc:
                await self.emit(node="extract_requirements", status="info", label="LLM extraction failed; using rule-based extraction", error=str(exc)[:300])
        reqs = self._apply_requirement_edits(reqs, s.get("requirement_edits", []), domain)
        constraints = extract_constraints(s["user_prompt"], docs)
        return {"business_requirements": [r.model_dump() for r in reqs], "business_constraints": [c.model_dump() for c in constraints],
                "objectives": extract_objectives(s["user_prompt"], docs), "success_criteria": extract_success_criteria(docs),
                "_summary": {"requirements": len(reqs), "must": sum(1 for r in reqs if r.priority == "must"), "constraints": len(constraints),
                             "method": method, "sources": [f"{r.id} [{r.priority}] {r.text}" for r in reqs]}}

    def _apply_requirement_edits(self, reqs, edits, domain):
        from app.schemas import Requirement

        by_key = {requirement_key(r.text): r for r in reqs}
        for e in sorted(edits, key=lambda e: e["created_at"]):
            v = e.get("value") or {}
            target = by_key.get(e["finding_key"])
            if e["action"] == "remove" and target:
                reqs = [r for r in reqs if r is not target]
            elif e["action"] == "edit" and target:
                target.text = v.get("text", target.text)
                target.priority = v.get("priority", target.priority)
                target.concepts = detect_actions(target.text) or target.concepts
                target.objects = detect_objects(target.text, domain)
                target.edited, target.extracted_by = True, "user"
            elif e["action"] == "add" and v.get("text"):
                concepts = detect_actions(v["text"])
                reqs.append(Requirement(id="", text=v["text"], priority=v.get("priority", "must"), concepts=concepts or ["read"],
                                        objects=detect_objects(v["text"], domain), source="user", edited=True, extracted_by="user"))
        for i, r in enumerate(reqs, start=1):
            r.id = f"REQ-{i}"
        return reqs

    async def select_skills(self, s: AgentState) -> dict[str, Any]:
        kinds = {d["kind"] for d in s.get("documents", [])}
        kinds = {"openapi" if k == "openapi" else "vendor_doc" for k in kinds if k in {"openapi", "vendor_doc", "vendor_clarification"}} | (
            {"openapi"} if "openapi" in kinds else set())
        chosen = self.registry.select(s["intent"], kinds, s.get("domain"), bool(s.get("business_requirements")))
        selected = []
        for skill, reason in chosen:
            body = skill.instructions()  # full instructions loaded only for selected skills
            selected.append({"name": skill.name, "reason": reason, "allowed_tools": skill.allowed_tools, "analyzers": skill.analyzers,
                             "instructions_chars": len(body)})
        not_selected = [n for n in self.registry.skills if n not in {x["name"] for x in selected}]
        return {"selected_skills": selected,
                "_summary": {"selected": [x["name"] for x in selected], "not_selected": not_selected,
                             "sources": [f"{x['name']}: {x['reason']}" for x in selected]}}

    def _skills(self, s: AgentState):
        return [self.registry.get(x["name"]) for x in s.get("selected_skills", [])]

    def _allowed(self, s: AgentState) -> set[str]:
        return {t for x in s.get("selected_skills", []) for t in x["allowed_tools"]}

    async def create_investigation_plan(self, s: AgentState) -> dict[str, Any]:
        calls = planner.discovery_calls(s, self._skills(s))
        return {"investigation_plan": calls, "phase": "discovery",
                "_summary": {"phase": "discovery", "planned_calls": len(calls), "sources": [f"{c['tool']}: {c['reason']}" for c in calls]}}

    async def discover_tools(self, s: AgentState) -> dict[str, Any]:
        assert self.session is not None
        tools = await self.session.discover()
        allowed = self._allowed(s)
        self.session.allowed_tools = allowed
        available = [t for t in tools if t["name"] in allowed]
        plan = []
        for c in s["investigation_plan"]:
            if c["tool"] not in {t["name"] for t in available}:
                c = {**c, "status": "skipped", "error": "tool not available or not allowlisted"}
            plan.append(c)
        return {"available_tools": [{"name": t["name"], "description": t["description"][:200], "read_only": t["read_only"]} for t in available],
                "investigation_plan": plan,
                "_summary": {"server": self.session.server_info, "discovered": len(tools), "allowlisted": len(available),
                             "sources": [t["name"] for t in available]}}

    async def execute_tool_batch(self, s: AgentState) -> dict[str, Any]:
        assert self.session is not None
        plan = list(s["investigation_plan"])
        tool_calls = list(s.get("tool_calls", []))
        results = dict(s.get("tool_results", {}))
        count = s.get("tool_call_count", 0)
        executed_sigs = {c["signature"] for c in tool_calls if c["status"] in {"done", "cached", "failed"}}
        batch = sorted([c for c in plan if c["status"] == "pending"], key=lambda c: c.get("priority", 2))
        runnable, skipped = [], []
        for c in batch:
            if c["signature"] in executed_sigs:
                c.update(status="cached", error=None)
                src = next(tc for tc in tool_calls if tc["signature"] == c["signature"])
                results[c["call_id"]] = results.get(src["call_id"], {})
                await self.emit(node="execute_tool_batch", tool=c["tool"], call_id=c["call_id"], status="skipped",
                                label=f"Duplicate call prevented ({c['tool']})", input_summary=redact_args(c["args"]))
                continue
            reserve = 0 if c["tool"] == "validate_evidence" else 1  # keep one call for evidence validation
            if count + len(runnable) >= self.settings.max_tool_calls - reserve:
                c.update(status="skipped", error="tool-call budget reached")
                skipped.append(c)
                continue
            runnable.append(c)
        iteration = s.get("iteration_count", 0) + 1

        async def run_one(c):
            c["status"], c["iteration"] = "running", iteration
            await self.emit(node="execute_tool_batch", tool=c["tool"], call_id=c["call_id"], status="started", label=c["reason"],
                            input_summary=redact_args(c["args"]))
            res = await self.session.call(c["tool"], c["args"], timeout=self.settings.tool_timeout_seconds, retries=self.settings.max_tool_retries)
            c["duration_ms"] = res.duration_ms
            if res.ok:
                c.update(status="done", error=None, result_summary=summarize_result(c["tool"], res.data))
                results[c["call_id"]] = res.data
                await self.emit(node="execute_tool_batch", tool=c["tool"], call_id=c["call_id"], status="completed", label=c["reason"],
                                duration_ms=res.duration_ms, input_summary=redact_args(c["args"]), result_summary=c["result_summary"],
                                evidence_count=evidence_count(c["tool"], res.data))
            else:
                c.update(status="failed", error=res.error)
                await self.emit(node="execute_tool_batch", tool=c["tool"], call_id=c["call_id"], status="failed", label=c["reason"],
                                duration_ms=res.duration_ms, input_summary=redact_args(c["args"]), error=res.error)

        await asyncio.gather(*(run_one(c) for c in runnable))
        for c in skipped:
            await self.emit(node="execute_tool_batch", tool=c["tool"], call_id=c["call_id"], status="skipped", label=f"Budget reached: {c['reason']}",
                            input_summary=redact_args(c["args"]))
        tool_calls.extend(c for c in batch if c["status"] in {"done", "failed", "cached", "skipped"})
        unresolved = list(s.get("unresolved_items", [])) + [f"Not executed (tool budget): {c['tool']} — {c['reason']}" for c in skipped] + [
            f"Tool failed: {c['tool']} — {c['error']}" for c in runnable if c["status"] == "failed"]
        return {"investigation_plan": plan, "tool_calls": tool_calls, "tool_results": results, "tool_call_count": count + len(runnable),
                "iteration_count": iteration, "unresolved_items": unresolved,
                "_summary": {"iteration": iteration, "executed": len(runnable), "failed": sum(1 for c in runnable if c["status"] == "failed"),
                             "skipped_budget": len(skipped), "tool_calls_used": count + len(runnable), "budget": self.settings.max_tool_calls}}

    async def assemble_context(self, s: AgentState) -> dict[str, Any]:
        ctx = build_analysis_context(s)
        cats = context_categories(ctx, self.settings.max_context_tokens)
        stats = {"categories": cats["stats"], "total_tokens": cats["total_tokens"], "budget_tokens": cats["budget_tokens"],
                 "retrieval_modes": ctx["retrieval_modes"], "retrieval_fallback_reason": ctx["retrieval_fallback_reason"],
                 "code_matches": len(ctx["code_matches"]), "kb_chunks": len(ctx["kb_results_flat"]),
                 "deprecated_chunks": sum(1 for k in ctx["kb_results_flat"] if k.get("deprecated"))}
        retrieved = [{"evidence_id": k["evidence_id"], "document_id": k["document_id"], "title": k.get("title"), "status": k.get("status"),
                      "deprecated": k.get("deprecated")} for k in ctx["kb_results_flat"]]
        return {"context_stats": stats, "retrieved_documents": retrieved,
                "existing_services": [{"name": x["name"], "domain": x.get("domain")} for x in ctx["catalog_services"]],
                "existing_integrations": [{"integration": x["integration"], "similarity": x["similarity"]} for x in ctx["similar"]],
                "_summary": {"context_tokens": cats["total_tokens"], "budget": cats["budget_tokens"],
                             "categories": {k: v["kept"] for k, v in cats["stats"].items()}, "retrieval_modes": ctx["retrieval_modes"]}}

    async def evaluate_evidence(self, s: AgentState) -> dict[str, Any]:
        ctx = build_analysis_context(s)
        draft = analysis_draft(ctx)
        # Conflicts: deprecated documents whose superseding document has not been retrieved.
        retrieved_ids = {k["document_id"] for k in ctx["kb_results_flat"]}
        draft["unresolved_conflicts"] = [{"document_id": k["document_id"], "superseded_by": k["superseded_by"]} for k in ctx["kb_results_flat"]
                                         if k.get("deprecated") and k.get("superseded_by") and k["superseded_by"] not in retrieved_ids]
        draft["conflicts_seen"] = [k["document_id"] for k in ctx["kb_results_flat"] if k.get("deprecated")]
        phase = s.get("phase", "discovery")
        plan = list(s["investigation_plan"])
        known = {p["signature"] for p in plan}
        added: list[dict[str, Any]] = []
        start_phase = phase
        # Advance through phases until one yields new calls (or investigation is complete).
        while phase not in {"verification", "done"} and not added:
            if phase == "discovery":
                new_calls, phase = planner.investigation_calls(s, self._skills(s), draft), "investigation"
            elif phase == "investigation":
                new_calls = planner.followup_calls(s, draft)
                if self.provider is not None:
                    new_calls += await self._llm_followups(s, ctx, draft)
                phase = "followup"
            else:  # followup: re-check for newly discovered follow-ups (e.g. superseding documents)
                new_calls = planner.followup_calls(s, draft)
                phase = "followup" if any(c["signature"] not in known for c in new_calls) else "verification"
            added = [c for c in new_calls if c["signature"] not in known]
            known |= {c["signature"] for c in added}
        next_phase = phase
        plan.extend(added)
        insufficient = []
        if not draft["vendor_analysed"]:
            insufficient.append("No vendor documentation could be analysed")
        if draft["missing_concepts"]:
            insufficient.append("Requirements without vendor evidence: " + ", ".join(draft["missing_concepts"]))
        return {"investigation_plan": plan, "phase": next_phase, "draft": draft, "conflicting_evidence": draft["unresolved_conflicts"],
                "_summary": {"phase_completed": start_phase, "next_phase": next_phase, "new_calls": len(added), "documentation_gaps": draft["gap_topics"],
                             "insufficient": insufficient, "sources": [f"{c['tool']}: {c['reason']}" for c in added]}}

    async def _llm_followups(self, s: AgentState, ctx: dict[str, Any], draft: dict[str, Any]) -> list[dict[str, Any]]:
        """AI mode: the model may propose up to 3 extra read-only calls; each is validated before planning."""
        remaining = self.settings.max_tool_calls - s.get("tool_call_count", 0) - 1
        if remaining <= 0:
            return []
        tools = [t for t in self.session.tools if t["name"] in self._allowed(s) and t["name"] not in {"validate_evidence", "parse_openapi", "parse_document"}]
        skills_text = "\n\n".join(self.registry.get(x["name"]).instructions()[:1500] for x in s.get("selected_skills", []))
        cats = context_categories(ctx, min(6000, self.settings.max_context_tokens // 2))
        user = (f"Requirements: {json.dumps([r['text'] for r in s['business_requirements']])}\nDocumentation gaps: {draft['gap_topics']}\n"
                f"Requirements lacking vendor evidence: {draft['missing_concepts']}\nRemaining tool budget: {min(3, remaining)}\n"
                f"Project id: {s['project_id']}. Repository id: harbor-platform.\n\nEvidence so far:\n{render_context(cats)[:12000]}")
        system = ("Decide whether additional internal investigation would materially improve the assessment. Call at most "
                  f"{min(3, remaining)} tools, or none if evidence is sufficient.\n\nSkill instructions:\n{skills_text}")
        try:
            proposals = await self.provider.select_tools(system, user, tools)
        except Exception as exc:
            await self.emit(node="evaluate_evidence", status="info", label="LLM tool selection failed; continuing with rule-based plan", error=str(exc)[:300])
            return []
        calls = []
        for p in proposals[: min(3, remaining)]:
            args = dict(p["arguments"])
            if p["tool"] == "search_codebase":
                args["allowed_repository_id"] = "harbor-platform"
            if p["tool"] == "search_knowledge_base":
                args["project_id"] = s["project_id"]
            schema = next((t["input_schema"] for t in tools if t["name"] == p["tool"]), None)
            if schema is None or any(k not in args for k in schema.get("required", [])):
                await self.emit(node="evaluate_evidence", status="info", label=f"Rejected model-proposed call {p['tool']} (invalid arguments)")
                continue
            calls.append(planner.make_call(p["tool"], {k: v for k, v in args.items() if k in schema.get("properties", {})}, "followup",
                                           "llm-selected", f"Model-selected: {p['tool']}", 2))
        return calls

    async def decide_next_action(self, s: AgentState) -> dict[str, Any]:
        elapsed = time.time() - s["started_at"]
        plan = s["investigation_plan"]
        pending = [c for c in plan if c["status"] == "pending"]
        budget_left = self.settings.max_tool_calls - s.get("tool_call_count", 0)
        iterations_left = self.settings.max_agent_iterations - s.get("iteration_count", 0)
        reason = ""
        unresolved = list(s.get("unresolved_items", []))
        if elapsed > self.settings.analysis_timeout_seconds * 0.8:
            action, reason = "generate", "overall time budget nearly exhausted"
            unresolved += [f"Not executed (time budget): {c['tool']} — {c['reason']}" for c in pending]
        elif s.get("phase") in {"verification", "done"} and not any(c["tool"] == "validate_evidence" for c in plan) and budget_left > 0 and iterations_left > 0:
            ctx = build_analysis_context(s)
            draft_assessment = build_assessment({**ctx, "run_info": {"analysis_mode": self.settings.analysis_mode, "status": "complete"}})
            claims, ids = build_claims(draft_assessment, s.get("documents", []))
            call = planner.make_call("validate_evidence", {"claims": claims, "evidence_ids": ids}, "verification", "gap-analysis",
                                     f"Validate {len(claims)} claims and {len(ids)} evidence references", 1)
            plan = [*plan, call]
            action, reason = "execute", "evidence gathered; validating claims before generating the assessment"
            return {"investigation_plan": plan, "next_action": action, "phase": "done",
                    "_summary": {"decision": action, "reason": reason, "tool_budget_left": budget_left, "iterations_left": iterations_left}}
        elif pending and iterations_left > 0 and budget_left > 0:
            action, reason = "execute", f"{len(pending)} planned call(s) pending"
        elif pending:
            action, reason = "generate", "iteration or tool budget reached"
            for c in pending:
                c["status"], c["error"] = "skipped", "budget reached"
            unresolved += [f"Not executed (budget): {c['tool']} — {c['reason']}" for c in pending]
        elif s.get("phase") not in {"verification", "done"}:
            # No new calls this phase: advance and re-evaluate.
            action, reason = "generate", "no further investigation planned"
        else:
            action, reason = "generate", "evidence sufficient"
        return {"next_action": action, "investigation_plan": plan, "unresolved_items": unresolved,
                "_summary": {"decision": action, "reason": reason, "tool_budget_left": budget_left, "iterations_left": iterations_left}}

    async def generate_recommendation(self, s: AgentState) -> dict[str, Any]:
        mode = "ai" if self.provider is not None else "deterministic"
        if not s.get("intent_info", {}).get("supported", False):
            return self._clarification_only(s, mode)
        ctx = build_analysis_context(s)
        skipped_budget = [u for u in s.get("unresolved_items", []) if "budget" in u]
        status = "partial" if skipped_budget else "complete"
        run_info = {"analysis_mode": mode, "provider": getattr(self.provider, "name", None), "model": getattr(self.provider, "model", None),
                    "retrieval_mode": (ctx["retrieval_modes"] or ["lexical"])[0] if len(ctx["retrieval_modes"]) <= 1 else "mixed",
                    "retrieval_fallback_reason": ctx["retrieval_fallback_reason"], "status": status, "iterations": s.get("iteration_count", 0),
                    "tool_calls": s.get("tool_call_count", 0), "unresolved_items": s.get("unresolved_items", []),
                    "budget": {"max_tool_calls": self.settings.max_tool_calls, "max_iterations": self.settings.max_agent_iterations,
                               "max_context_tokens": self.settings.max_context_tokens},
                    "selected_skills": [x["name"] for x in s.get("selected_skills", [])]}
        assessment = build_assessment({**ctx, "run_info": run_info})
        citations: list[str] = []
        if self.provider is not None:
            try:
                cats = context_categories(ctx, self.settings.max_context_tokens)
                digest = {"requirements": [(m.requirement_id, m.priority, m.classification, m.vendor_capability[:160]) for m in assessment.capability_mapping],
                          "components": [(d.action, d.name) for d in assessment.component_decisions], "readiness": assessment.readiness.model_dump(),
                          "coverage": assessment.coverage.score, "open_questions": [q.question for q in assessment.vendor_questions if q.status == "open"][:6]}
                out: NarrativeSummary = await self.provider.structured(
                    "summary", "Write the executive summary and recommended approach for this integration assessment. Use only facts in the "
                    "structured findings and context. Cite evidence ids in square brackets. Label new components as proposals.",
                    f"Structured findings:\n{json.dumps(digest)}\n\nContext:\n{render_context(cats)[:14000]}", NarrativeSummary)
                citations = [c for c in out.cited_evidence_ids]
                import re as _re

                citations += _re.findall(r"\[([A-Za-z]+[:-][^\]\s]+)\]", out.executive_summary + " " + out.recommended_approach)
                # Citations may name evidence ids or finding ids (requirements, risks, questions) that exist in this assessment.
                finding_ids = ({m.requirement_id for m in assessment.capability_mapping} | {r.id for r in assessment.risks}
                               | {q.id for q in assessment.vendor_questions} | {g.id for g in assessment.missing_information})
                citations = list(dict.fromkeys(citations))
                bad = [c for c in citations if c not in assessment.evidence and c not in finding_ids]
                citations = [c for c in citations if c in assessment.evidence]
                too_thin = len(out.executive_summary.strip()) < 120 or out.executive_summary.count(".") < 2
                if not bad and not too_thin:
                    assessment.executive_summary = out.executive_summary.strip()
                    assessment.recommended_approach = out.recommended_approach.strip()
                    assessment.summary_generated_by = "llm"
                else:
                    await self.emit(node="generate_recommendation", status="info",
                                    label="LLM summary rejected; using template summary",
                                    error=f"unknown citations: {bad[:5]}" if bad else "summary too short to be useful")
                    citations = []
            except Exception as exc:
                await self.emit(node="generate_recommendation", status="info", label="LLM summary failed; using template summary", error=str(exc)[:300])
        if self.provider is not None:
            assessment.run.token_usage = {k: v for k, v in self.provider.usage.as_dict().items() if isinstance(v, int)}
        return {"assessment": assessment.model_dump(mode="json"), "assessment_status": status, "validation": {"llm_citations": citations},
                "recommendations": {"approach": assessment.recommended_approach},
                "risks": [r.model_dump() for r in assessment.risks], "unresolved_questions": [q.question for q in assessment.vendor_questions if q.status == "open"],
                "_summary": {"classifications": {m.requirement_id: m.classification for m in assessment.capability_mapping},
                             "coverage": assessment.coverage.score, "readiness": assessment.readiness.state, "summary_by": assessment.summary_generated_by}}

    def _clarification_only(self, s: AgentState, mode: str) -> dict[str, Any]:
        from app.schemas import Assessment, RunInfo

        info = s.get("intent_info", {})
        label = INTENT_LABELS.get(info.get("intent", "ambiguous"), "Unknown")
        questions = list(s.get("errors", []))
        if info.get("intent") == "ambiguous":
            questions += ["Which vendor or system do you want to integrate?", "What should customers or internal users be able to do?",
                          "Do you have vendor API documentation (OpenAPI, guides) to attach?"]
        else:
            questions += [f"'{label}' analysis is not supported yet. This version analyses new third-party vendor integrations. "
                          "Rephrase as a new integration (what should the vendor enable?) or attach the new vendor's documentation."]
        a = Assessment(run=RunInfo(analysis_mode=mode, status="clarification_needed", iterations=s.get("iteration_count", 0)), intent=info.get("intent", "ambiguous"),
                       intent_explanation=info.get("explanation", ""), domain=s.get("domain"),
                       executive_summary=f"Analysis not started: {label.lower()}. {info.get('explanation', '')}", clarification_questions=questions)
        return {"assessment": a.model_dump(mode="json"), "assessment_status": "clarification_needed",
                "_summary": {"status": "clarification_needed", "intent": info.get("intent")}}

    async def validate_output(self, s: AgentState) -> dict[str, Any]:
        from app.schemas import Assessment

        a = Assessment.model_validate(s["assessment"])  # schema validation
        report = validate_output(a, (s.get("validation") or {}).get("llm_citations"))
        report["evidence_validation"] = (a.validation or {}).get("summary") or build_analysis_context(s)["validation"].get("summary", {})
        a.validation = {**a.validation, "output_checks": report}
        return {"assessment": a.model_dump(mode="json"), "validation": report,
                "_summary": {"ok": report["ok"], "problems": report["problems"][:5], "unverified": report["unverified_findings"],
                             "evidence_validation": report["evidence_validation"]}}

    async def persist_assessment(self, s: AgentState) -> dict[str, Any]:
        elapsed = time.time() - s["started_at"]
        a = dict(s["assessment"])
        a["run"] = {**a["run"], "duration_ms": int(elapsed * 1000)}
        out = {"assessment": a, "execution_time": elapsed}
        if self.persist:
            await self.persist({**s, **out})
        out["_summary"] = {"persisted": bool(self.persist), "duration_s": round(elapsed, 2)}
        return out

    async def await_human_feedback(self, s: AgentState) -> dict[str, Any]:
        open_q = [q for q in (s["assessment"].get("vendor_questions") or []) if q.get("status") == "open"]
        return {"_summary": {"awaiting": "human review", "open_vendor_questions": len(open_q),
                             "actions": ["approve/reject findings", "add vendor clarification", "edit requirements", "reanalyze"]}}


NODE_LABELS = {
    "validate_input": "Validating inputs",
    "classify_intent": "Understanding the request",
    "extract_requirements": "Extracting business requirements",
    "select_skills": "Selecting integration skills",
    "create_investigation_plan": "Planning the investigation",
    "discover_tools": "Discovering MCP tools",
    "execute_tool_batch": "Running tools",
    "assemble_context": "Assembling context",
    "evaluate_evidence": "Evaluating evidence",
    "decide_next_action": "Deciding next step",
    "generate_recommendation": "Generating recommendation",
    "validate_output": "Validating output",
    "persist_assessment": "Saving assessment",
    "await_human_feedback": "Ready for review",
}
