"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

const HEADLINE = ["classification_accuracy", "critical_gap_recall", "evidence_validity"];

const METRICS: { key: string; label: string; help: string; pct?: boolean; unit?: string }[] = [
  { key: "intent_accuracy", label: "Intent accuracy", help: "Cases whose classified intent matches the label", pct: true },
  { key: "tool_precision", label: "Tool precision", help: "Expected tools ÷ tools called (per case, averaged)", pct: true },
  { key: "tool_recall", label: "Tool recall", help: "Expected tools that were called", pct: true },
  { key: "retrieval_recall_at_5", label: "Retrieval Recall@5", help: "Relevant KB documents found in the top 5", pct: true },
  { key: "retrieval_mrr", label: "Retrieval MRR", help: "Mean reciprocal rank of the first relevant document" },
  { key: "classification_accuracy", label: "Classification accuracy", help: "Requirement classifications matching labels", pct: true },
  { key: "critical_gap_recall", label: "Critical gap recall", help: "Labelled critical gaps the analysis reported", pct: true },
  { key: "evidence_validity", label: "Evidence validity", help: "Cited references that resolve to real sources", pct: true },
  { key: "unsupported_claim_rate", label: "Unsupported claim rate", help: "Claims whose evidence does not support them", pct: true },
  { key: "latency_p50_ms", label: "Latency p50", help: "Median end-to-end case duration", unit: "ms" },
  { key: "latency_p95_ms", label: "Latency p95", help: "95th percentile case duration", unit: "ms" },
  { key: "avg_tool_calls", label: "Avg tool calls", help: "MCP tool calls per analysis case" },
  { key: "avg_llm_tokens", label: "Avg LLM tokens", help: "Language-model tokens per case (0 in deterministic mode)" },
];

/** "deterministic-hybrid-subset-2026…json" → "16 Dec 2026, 00:08 · Rules only · hybrid search · subset" */
function reportLabel(name: string, created?: string | null) {
  const parts = name.replace(/\.json$/, "").split("-");
  const mode = parts[0] === "deterministic" ? "Rules only" : "AI mode";
  const search = parts.includes("lexical") ? "keyword search" : "hybrid search";
  const when = created ? new Date(created).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "";
  return [when, mode, search, parts.includes("subset") ? "subset" : ""].filter(Boolean).join(" · ");
}

function fmt(v: unknown, pct?: boolean, unit?: string) {
  if (v === null || v === undefined) return "n/a";
  if (typeof v !== "number") return String(v);
  if (pct) return `${(v * 100).toFixed(1)}%`;
  return `${Number.isInteger(v) ? v : v.toFixed(3)}${unit ? ` ${unit}` : ""}`;
}

export function Evaluations() {
  const list = useQuery({ queryKey: ["evals"], queryFn: api.evals });
  const [selected, setSelected] = useState<string | null>(null);
  const reportName = selected ?? (list.data?.find((e) => !e.report.includes("subset")) ?? list.data?.[0])?.report;
  const report = useQuery({ queryKey: ["eval", reportName], queryFn: () => api.evalReport(reportName!), enabled: !!reportName });
  const r = report.data;
  return (
    <div className="space-y-4">
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="text-sm text-muted-foreground">
            Run <code className="rounded bg-muted px-1">make eval</code> to make a new report.
          </p>
        </div>
        {(list.data?.length ?? 0) > 0 && (
          <select aria-label="Report" className="h-8 rounded-lg border bg-background px-2 text-sm" value={reportName} onChange={(e) => setSelected(e.target.value)}>
            {list.data!.map((e) => (
              <option key={e.report} value={e.report}>
                {reportLabel(e.report, e.created_at)}
              </option>
            ))}
          </select>
        )}
      </div>
      {list.data?.length === 0 && (
        <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">
          No evaluation reports yet. Run <code className="rounded bg-muted px-1">make eval</code> to produce one.
        </div>
      )}
      {r && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border bg-card p-3">
              <div className="text-xs text-muted-foreground">Cases passed</div>
              <div className="text-2xl font-semibold tabular-nums">
                {r.summary.passed} / {r.summary.cases}
              </div>
              <div className="text-[11px] text-muted-foreground">
                {r.mode === "deterministic" ? "Rules only" : r.mode} · {r.environment?.retrieval_mode} search · {new Date(r.created_at).toLocaleDateString()}
              </div>
            </div>
            {METRICS.filter((m) => HEADLINE.includes(m.key)).map((m) => (
              <Metric key={m.key} m={m} v={r.summary[m.key]} />
            ))}
          </div>
          <details className="rounded-xl border bg-card">
            <summary className="cursor-pointer px-4 py-2.5 text-sm text-muted-foreground hover:text-foreground">All metrics and notes</summary>
            <div className="space-y-3 border-t p-4">
              {r.notes && <p className="text-xs text-muted-foreground">{r.notes}</p>}
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {METRICS.filter((m) => !HEADLINE.includes(m.key)).map((m) => (
                  <Metric key={m.key} m={m} v={r.summary[m.key]} />
                ))}
              </div>
            </div>
          </details>
          {r.cases.some((c) => !c.passed) && (
            <div className="rounded-xl border border-red-200 bg-red-50/40 p-4 text-sm">
              <div className="mb-1 font-medium">Failed cases</div>
              <ul className="space-y-1">
                {r.cases
                  .filter((c) => !c.passed)
                  .map((c) => (
                    <li key={c.id}>
                      <span className="font-mono text-xs">{c.id}</span> {c.description}: <span className="text-red-700">{(c.failures ?? []).join("; ")}</span>
                    </li>
                  ))}
              </ul>
            </div>
          )}
          <details className="overflow-x-auto rounded-xl border bg-card">
            <summary className="cursor-pointer px-4 py-2.5 text-sm text-muted-foreground hover:text-foreground">All {r.cases.length} cases</summary>
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 font-normal">Case</th>
                  <th className="px-3 font-normal">Category</th>
                  <th className="px-3 font-normal">Result</th>
                  <th className="px-3 font-normal">Metrics</th>
                  <th className="pr-3 font-normal">Failures</th>
                </tr>
              </thead>
              <tbody>
                {r.cases.map((c) => (
                  <tr key={c.id} className="border-t align-top">
                    <td className="px-3 py-2">
                      <div className="font-mono text-xs">{c.id}</div>
                      <div className="text-xs text-muted-foreground">{c.description}</div>
                    </td>
                    <td className="px-3 py-2 text-xs">{c.category}</td>
                    <td className="px-3 py-2">{c.passed ? <CheckCircle2 className="size-4 text-emerald-600" /> : <XCircle className="size-4 text-red-600" />}</td>
                    <td className="px-3 py-2 text-[11px] text-muted-foreground">
                      {Object.entries(c.metrics ?? {})
                        .map(([k, v]) => `${k} ${typeof v === "number" && v <= 1 && !k.includes("ms") && !k.includes("calls") ? `${Math.round(v * 100)}%` : v}`)
                        .join(" · ")}
                    </td>
                    <td className={cn("px-3 py-2 text-xs", c.failures?.length && "text-red-700")}>{(c.failures ?? []).join("; ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </div>
  );
}

function Metric({ m, v }: { m: (typeof METRICS)[number]; v: unknown }) {
  return (
    <div className="rounded-xl border bg-card p-3" title={m.help}>
      <div className="text-xs text-muted-foreground">{m.label}</div>
      <div className="text-2xl font-semibold tabular-nums">{fmt(v, m.pct, m.unit)}</div>
      <div className="text-[11px] text-muted-foreground">{m.help}</div>
    </div>
  );
}
