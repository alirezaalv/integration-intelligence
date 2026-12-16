"use client";

import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";

export function SettingsView() {
  const s = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  if (s.isError) return <p className="p-8 text-sm text-destructive">{(s.error as Error).message}</p>;
  const d = s.data;
  return (
    <div className="mx-auto max-w-4xl space-y-4">
      {d && (
        <>
          <Card title="Analysis mode">
            <Row k="Mode" env="ANALYSIS_MODE" v={d.analysis_mode === "ai" ? "AI mode" : "Rules only (no AI model)"} />
            <Row k="AI model" env="LLM_PROVIDER, LLM_MODEL" v={d.ai_enabled ? `${d.llm_provider} / ${d.llm_model}` : "not used"} />
            <Row k="Claude API key set" env="ANTHROPIC_API_KEY" v={d.anthropic_key_configured ? "yes (kept on the server)" : "no"} />
            <Row k="Remote AI allowed" env="ALLOW_REMOTE_LLM" v={d.allow_remote_llm ? "yes" : "no"} />
            <div className="mt-2 flex gap-2 rounded-md border border-emerald-200 bg-emerald-50 p-2 text-xs text-emerald-900">
              <ShieldCheck className="size-4 shrink-0" /> {d.data_handling}
            </div>
          </Card>
          <Card title="Search">
            <Row k="Search mode" env="RETRIEVAL_MODE" v={d.retrieval_mode_requested === "hybrid" ? "Hybrid (keyword + meaning)" : "Keyword only"} />
            <Row k="Meaning search" env="EMBEDDING_MODEL" v={d.embeddings_available ? `available (${d.embedding_detail})` : `unavailable (${d.embedding_detail}); keyword search is used`} />
            <Row k="Ollama address" env="OLLAMA_BASE_URL" v={d.ollama_base_url} />
            <Row k="Index" v={d.index?.error ?? `${d.index?.documents} documents, ${d.index?.chunks} passages, ${d.index?.embedded_documents} searchable by meaning`} />
          </Card>
          <Card title="Agent limits" collapsed>
            {Object.entries(d.budgets).map(([k, v]) => (
              <Row key={k} k={LIMIT_LABELS[k] ?? k} env={k.toUpperCase()} v={String(v)} />
            ))}
          </Card>
          <Card title="Skills (from the skills/ folder)" collapsed>
            <ul className="space-y-2 text-sm">
              {d.skills.map((sk) => (
                <li key={sk.name}>
                  <span className="font-mono font-medium">{sk.name}</span> — {sk.description}
                  <div className="text-xs text-muted-foreground">tools: {sk.allowed_tools.join(", ")}</div>
                </li>
              ))}
            </ul>
          </Card>
        </>
      )}
    </div>
  );
}

function Card({ title, children, collapsed }: { title: string; children: React.ReactNode; collapsed?: boolean }) {
  if (collapsed)
    return (
      <details className="rounded-xl border bg-card">
        <summary className="cursor-pointer px-4 py-2.5 text-sm font-semibold">{title}</summary>
        <div className="space-y-1 border-t p-4">{children}</div>
      </details>
    );
  return (
    <section className="rounded-xl border bg-card">
      <h2 className="border-b px-4 py-2.5 text-sm font-semibold">{title}</h2>
      <div className="space-y-1 p-4">{children}</div>
    </section>
  );
}

const LIMIT_LABELS: Record<string, string> = {
  max_agent_iterations: "Rounds of tool calls",
  max_tool_calls: "Tool calls per run",
  max_context_tokens: "Retrieved text kept (tokens)",
  tool_timeout_seconds: "Time limit per tool call (s)",
  analysis_timeout_seconds: "Time limit per run (s)",
  max_tool_retries: "Retries per failed tool call",
  max_retrieved_documents: "Retrieved documents kept",
  max_upload_bytes: "Largest upload (bytes)",
};

function Row({ k, v, env }: { k: string; v: string; env?: string }) {
  return (
    <div className="grid grid-cols-[260px_1fr] gap-2 text-sm">
      <span className="text-muted-foreground">
        {k}
        {env && <span className="ml-1.5 font-mono text-[10px] text-muted-foreground/70">{env}</span>}
      </span>
      <span>{v}</span>
    </div>
  );
}
