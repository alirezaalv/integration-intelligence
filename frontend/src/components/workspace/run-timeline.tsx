"use client";

import { useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ChevronRight, Circle, CircleSlash, Info, Loader2, Wrench } from "lucide-react";
import { api, exportUrl } from "@/lib/api";
import type { RunEvent } from "@/lib/types";
import { cn } from "@/lib/utils";

type Step = { node: string; label: string; status: string; duration?: number | null; summary?: Record<string, unknown> | null; error?: string | null; tools: RunEvent[]; notes: RunEvent[] };

export function useRunEvents(runId: string | undefined, active: boolean) {
  // Events are stored per run so switching runs never shows another run's events (no reset inside the effect).
  const [store, setStore] = useState<{ runId?: string; events: RunEvent[] }>({ events: [] });
  const qc = useQueryClient();
  useEffect(() => {
    if (!runId) return;
    let closed = false;
    const push = (list: RunEvent[]) =>
      setStore((prev) => {
        const base = prev.runId === runId ? prev.events : [];
        const seen = new Set(base.map((e) => e.id));
        const merged = [...base, ...list.filter((e) => !seen.has(e.id))].sort((a, b) => a.id - b.id);
        return { runId, events: merged };
      });
    const loadAll = () => api.runEvents(runId).then((list) => !closed && push(list)).catch(() => {});
    if (!active) {
      loadAll();
      return () => {
        closed = true;
      };
    }
    const es = new EventSource(exportUrl.events(runId));
    es.addEventListener("event", (m) => push([JSON.parse((m as MessageEvent).data)]));
    es.addEventListener("status", (m) => {
      const s = JSON.parse((m as MessageEvent).data);
      if (s.final) {
        es.close();
        qc.invalidateQueries({ queryKey: ["run", runId] });
        qc.invalidateQueries({ queryKey: ["project"] });
      }
    });
    es.onerror = () => {
      // Connection dropped: fall back to the persisted list so nothing is lost.
      es.close();
      loadAll();
      qc.invalidateQueries({ queryKey: ["run", runId] });
    };
    return () => {
      closed = true;
      es.close();
    };
  }, [runId, active, qc]);
  return store.runId === runId ? store.events : [];
}

function buildSteps(events: RunEvent[]): Step[] {
  const steps: Step[] = [];
  let current: Step | null = null;
  for (const e of events) {
    if (e.tool) {
      if (current) current.tools.push(e);
      continue;
    }
    if (e.status === "started") {
      current = { node: e.node, label: e.label, status: "running", tools: [], notes: [] };
      steps.push(current);
    } else if (e.status === "info") {
      current?.notes.push(e);
    } else if (current && current.node === e.node) {
      current.status = e.status;
      current.duration = e.duration_ms;
      current.summary = e.result_summary;
      current.error = e.error;
    }
  }
  return steps;
}

function toolCalls(events: RunEvent[]) {
  const byCall = new Map<string, RunEvent>();
  for (const e of events) if (e.call_id) byCall.set(e.call_id, { ...(byCall.get(e.call_id) ?? {}), ...e } as RunEvent);
  return [...byCall.values()];
}

const SUMMARY_KEYS: Record<string, string[]> = {
  classify_intent: ["label", "domain", "explanation"],
  extract_requirements: ["requirements", "must", "constraints", "method"],
  select_skills: ["selected", "not_selected"],
  create_investigation_plan: ["planned_calls"],
  discover_tools: ["discovered", "allowlisted"],
  execute_tool_batch: ["iteration", "executed", "failed", "skipped_budget", "tool_calls_used", "budget"],
  assemble_context: ["context_tokens", "budget", "retrieval_modes"],
  evaluate_evidence: ["next_phase", "new_calls", "documentation_gaps", "insufficient"],
  decide_next_action: ["decision", "reason", "tool_budget_left"],
  generate_recommendation: ["coverage", "readiness", "summary_by"],
  validate_output: ["ok", "problems", "unverified", "evidence_validation"],
};

function fmt(v: unknown): string {
  if (Array.isArray(v)) return v.length ? v.join(", ") : "none";
  if (v && typeof v === "object") return Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k} ${fmt(x)}`).join(" · ");
  if (typeof v === "number" && v > 0 && v < 1) return `${Math.round(v * 100)}%`;
  return String(v);
}

export function RunTimeline({ events, running }: { events: RunEvent[]; running: boolean }) {
  const steps = useMemo(() => buildSteps(events), [events]);
  const [expanded, setExpanded] = useState(false);
  if (!events.length)
    return (
      <div className="flex items-center gap-2 py-3 text-sm text-muted-foreground">
        {running ? <Loader2 className="size-4 animate-spin" /> : <Circle className="size-4" />} {running ? "Starting analysis…" : "No events recorded."}
      </div>
    );
  // Finished runs collapse to one line; the full step list stays one click away.
  if (!running && !expanded) {
    const calls = toolCalls(events.filter((e) => e.tool));
    const failed = steps.some((s) => s.status === "failed");
    const ms = steps.reduce((t, s) => t + (s.duration ?? 0), 0);
    return (
      <button type="button" onClick={() => setExpanded(true)}
        className="flex w-full items-center gap-2 rounded-md border bg-card px-2.5 py-2 text-left text-sm hover:bg-muted/40">
        <StatusIcon status={failed ? "failed" : "completed"} />
        <span className="flex-1">
          {failed ? "Stopped with an error" : "Finished"} · {calls.length} tool calls · {(ms / 1000).toFixed(1)} s
        </span>
        <span className="text-xs text-primary">Show steps</span>
      </button>
    );
  }
  return (
    <ol className="relative space-y-1 text-sm" aria-label="Analysis progress">
      {!running && (
        <li>
          <button type="button" onClick={() => setExpanded(false)} className="mb-1 text-xs text-primary">
            Hide steps
          </button>
        </li>
      )}
      {steps.map((s, i) => (
        <TimelineStep key={`${s.node}-${i}`} step={s} />
      ))}
    </ol>
  );
}

function StatusIcon({ status }: { status: string }) {
  if (status === "running" || status === "started") return <Loader2 className="size-4 animate-spin text-primary" />;
  if (status === "failed") return <AlertTriangle className="size-4 text-red-600" />;
  if (status === "skipped") return <CircleSlash className="size-4 text-muted-foreground" />;
  return <CheckCircle2 className="size-4 text-emerald-600" />;
}

function TimelineStep({ step }: { step: Step }) {
  const [open, setOpen] = useState(false);
  const calls = toolCalls(step.tools);
  const keys = SUMMARY_KEYS[step.node] ?? [];
  const detail = step.summary ? keys.filter((k) => step.summary![k] !== undefined && step.summary![k] !== null).map((k) => `${k.replace(/_/g, " ")}: ${fmt(step.summary![k])}`) : [];
  return (
    <li className="rounded-md border bg-card">
      <button type="button" onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left">
        <StatusIcon status={step.status} />
        <span className="flex-1 font-medium">{step.label}</span>
        {calls.length > 0 && (
          <span className="flex items-center gap-1 text-[11px] text-muted-foreground">
            <Wrench className="size-3" />
            {calls.length}
          </span>
        )}
        {step.duration != null && <span className="text-[11px] tabular-nums text-muted-foreground">{step.duration} ms</span>}
        <ChevronRight className={cn("size-3.5 text-muted-foreground transition", open && "rotate-90")} />
      </button>
      {open && (detail.length > 0 || calls.length > 0 || step.notes.length > 0 || step.error) && (
        <div className="space-y-1.5 border-t px-2.5 py-2">
          {detail.map((d) => (
            <div key={d} className="text-xs text-muted-foreground">
              {d}
            </div>
          ))}
          {step.error && <div className="text-xs text-red-700">{step.error}</div>}
          {step.notes.map((n) => (
            <div key={n.id} className="flex gap-1.5 text-xs text-amber-800">
              <Info className="mt-0.5 size-3 shrink-0" /> {n.label} {n.error && <span className="text-amber-700/80">({n.error})</span>}
            </div>
          ))}
          {calls.map((c) => (
            <ToolCallRow key={c.call_id} call={c} />
          ))}
        </div>
      )}
    </li>
  );
}

function ToolCallRow({ call }: { call: RunEvent }) {
  const [open, setOpen] = useState(false);
  const sources = (call.result_summary?.sources as string[] | undefined) ?? [];
  return (
    <div className="rounded border bg-muted/30">
      <button type="button" onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-2 px-2 py-1 text-left text-xs">
        <StatusIcon status={call.status} />
        <span className="font-mono font-medium">{call.tool}</span>
        <span className="min-w-0 flex-1 truncate text-muted-foreground">{call.label}</span>
        {call.evidence_count > 0 && <span className="text-[10px] text-muted-foreground">{call.evidence_count} items</span>}
        {call.duration_ms != null && <span className="text-[10px] tabular-nums text-muted-foreground">{call.duration_ms} ms</span>}
      </button>
      {open && (
        <div className="space-y-1 border-t px-2 py-1.5 text-[11px]">
          <div>
            <span className="text-muted-foreground">input </span>
            <code className="break-all font-mono">{JSON.stringify(call.input_summary)}</code>
          </div>
          {call.error && <div className="text-red-700">error: {call.error}</div>}
          {sources.length > 0 && (
            <ul className="list-disc pl-4 text-muted-foreground">
              {sources.map((s) => (
                <li key={s} className="font-mono">
                  {s}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
