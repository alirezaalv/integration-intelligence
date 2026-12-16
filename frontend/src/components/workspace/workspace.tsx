"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Check,
  FileCode2,
  FileText,
  History,
  ListTree,
  Loader2,
  MessageSquarePlus,
  Pencil,
  RefreshCw,
  Replace,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { latestReviews } from "@/lib/review";
import type { DocumentInfo, Project } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { ReadinessBadge } from "@/components/app/badges";
import { EvidenceProvider } from "@/components/app/evidence";
import { cn } from "@/lib/utils";
import { RunTimeline, useRunEvents } from "./run-timeline";
import { OverviewTab } from "./overview-tab";
import { RequirementsTab } from "./requirements-tab";
import { ArchitectureTab } from "./architecture-tab";
import { RisksTab } from "./risks-tab";
import { DeliverablesTab } from "./deliverables-tab";
import { TraceSheet } from "./trace-sheet";
import { ClarificationDialog, PromptDialog } from "./dialogs";

const ACTIVE = new Set(["queued", "running"]);

export function Workspace({ projectId }: { projectId: string }) {
  const qc = useQueryClient();
  const [runId, setRunId] = useState<string | null>(null);
  const [tab, setTab] = useState("overview");
  const [traceOpen, setTraceOpen] = useState(false);
  const [clarOpen, setClarOpen] = useState(false);
  const [promptOpen, setPromptOpen] = useState(false);

  const project = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api.project(projectId),
    refetchInterval: (q) => (q.state.data?.runs?.some((r) => ACTIVE.has(r.status)) ? 2500 : false),
  });
  const runs = project.data?.runs ?? [];
  const selectedRunId = runId ?? runs[0]?.id;
  const run = useQuery({
    queryKey: ["run", selectedRunId],
    queryFn: () => api.run(selectedRunId!),
    enabled: !!selectedRunId,
    refetchInterval: (q) => (q.state.data && ACTIVE.has(q.state.data.status) ? 3000 : false),
  });
  const reviews = useQuery({ queryKey: ["reviews", projectId], queryFn: () => api.reviews(projectId) });

  const active = !!run.data && ACTIVE.has(run.data.status);
  const events = useRunEvents(selectedRunId, active);

  const reanalyze = useMutation({
    mutationFn: () => api.startRun(projectId),
    onSuccess: (res) => {
      if (!res.created) toast.info("An identical analysis is already running; showing it.");
      setRunId(res.run.id);
      qc.invalidateQueries({ queryKey: ["project", projectId] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  if (project.isError) return <ErrorState message={(project.error as Error).message} />;
  if (!project.data) return <div className="p-8 text-sm text-muted-foreground">Loading project…</div>;
  const p = project.data;
  const a = run.data?.assessment ?? null;
  const latest = latestReviews(reviews.data);

  return (
    <EvidenceProvider assessment={a}>
      <div className="mx-auto grid w-full max-w-[1600px] flex-1 gap-4 px-4 py-4 lg:grid-cols-[320px_1fr]">
          <div className="flex items-center gap-2 lg:col-span-2">
            <h1 className="min-w-0 flex-1 truncate text-lg font-semibold sm:flex-none" title={p.name}>
              {p.name}
            </h1>
            {runs.length > 1 && (
              <label className="flex items-center gap-1 text-xs text-muted-foreground">
                <History className="size-3.5" />
                <select
                  aria-label="Select run"
                  className="h-7 rounded-md border bg-background px-1 text-xs"
                  value={selectedRunId}
                  onChange={(e) => setRunId(e.target.value)}
                >
                  {runs.map((r, i) => (
                    <option key={r.id} value={r.id}>
                      Run {runs.length - i} · {r.status}
                      {r.coverage != null ? ` · ${Math.round(r.coverage * 100)}%` : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        {/* Inputs and run status */}
        <aside className="order-2 flex min-w-0 flex-col gap-3 lg:order-none lg:sticky lg:top-18 lg:max-h-[calc(100vh-5.5rem)] lg:overflow-y-auto lg:pr-1">

          <div className="rounded-xl border bg-card p-3">
            <div className="mb-1 flex items-center justify-between text-xs font-medium text-muted-foreground">
              Request
              <button type="button" onClick={() => setPromptOpen(true)} className="inline-flex items-center gap-1 font-normal hover:text-foreground">
                <Pencil className="size-3" /> Edit
              </button>
            </div>
            <p className="line-clamp-4 whitespace-pre-wrap text-sm" title={p.prompt}>
              {p.prompt || <span className="text-muted-foreground">(no description, documents only)</span>}
            </p>
          </div>

          <Documents project={p} />
          <Clarifications project={p} onAdd={() => setClarOpen(true)} />

          <div className="rounded-xl border bg-card p-3">
            <div className="mb-2 flex items-center gap-2 text-xs font-medium text-muted-foreground">
              Analysis
              {run.data && <span className="font-normal">· {run.data.analysis_mode === "ai" ? `AI mode (${run.data.provider})` : "Rules only"}</span>}
              {active && <Loader2 className="ml-auto size-3.5 animate-spin" />}
              {run.data && !active && (
                <button type="button" onClick={() => setTraceOpen(true)} className="ml-auto inline-flex items-center gap-1 font-normal hover:text-foreground">
                  <ListTree className="size-3" /> Trace
                </button>
              )}
            </div>
            {selectedRunId ? <RunTimeline events={events} running={active} /> : <p className="text-sm text-muted-foreground">No analysis yet.</p>}
          </div>

          <div className="flex flex-wrap gap-2">
            <Button onClick={() => reanalyze.mutate()} disabled={reanalyze.isPending || active}>
              {reanalyze.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />} Reanalyze
            </Button>
            <Button variant="outline" onClick={() => setClarOpen(true)}>
              <MessageSquarePlus /> Add clarification
            </Button>
          </div>
        </aside>

        {/* Assessment */}
        <section className="order-1 min-w-0 lg:order-none">
          {!run.data || (active && !a) ? (
            <InProgress running={active} />
          ) : run.data.status === "failed" ? (
            <ErrorState message={run.data.error ?? "The analysis failed."} />
          ) : a && a.run.status === "clarification_needed" ? (
            <ClarificationNeeded questions={a.clarification_questions} explanation={a.intent_explanation} onEdit={() => setPromptOpen(true)} />
          ) : a ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3 rounded-xl border bg-card px-4 py-3">
                <div className="mr-auto">
                  <div className="text-xs text-muted-foreground">{a.domain ? `${a.domain.length <= 3 ? a.domain.toUpperCase() : a.domain[0].toUpperCase() + a.domain.slice(1)} integration` : "Integration"}</div>
                  <div className="text-lg font-semibold">{a.vendor_name ?? "Vendor"}</div>
                </div>
                <Stat label="Coverage" value={a.coverage ? `${Math.round(a.coverage.score * 100)}%` : "—"} />
                <Stat label="Open questions" value={String(a.vendor_questions.filter((q) => q.status === "open").length)} />
                <div>
                  <div className="text-[11px] text-muted-foreground">Readiness</div>
                  <ReadinessBadge value={a.readiness?.state} large />
                </div>
                {run.data.status === "partial" && (
                  <span className="flex items-center gap-1 rounded-md bg-amber-50 px-2 py-1 text-xs text-amber-800">
                    <AlertTriangle className="size-3.5" /> Partial: budget reached
                  </span>
                )}
              </div>
              <Tabs value={tab} onValueChange={(v) => setTab(String(v))}>
                <TabsList className="max-w-full justify-start overflow-x-auto">
                  <TabsTrigger value="overview">Summary</TabsTrigger>
                  <TabsTrigger value="capabilities">Requirements</TabsTrigger>
                  <TabsTrigger value="risks">Questions &amp; risks</TabsTrigger>
                  <TabsTrigger value="architecture">Build plan</TabsTrigger>
                  <TabsTrigger value="deliverables">Export</TabsTrigger>
                </TabsList>
                <TabsContent value="overview">
                  <OverviewTab a={a} diff={run.data.diff} onTab={setTab} />
                </TabsContent>
                <TabsContent value="capabilities">
                  <RequirementsTab a={a} projectId={projectId} runId={run.data.id} runStartedAt={run.data.started_at} reviews={latest} />
                </TabsContent>
                <TabsContent value="risks">
                  <RisksTab a={a} projectId={projectId} runId={run.data.id} runStartedAt={run.data.started_at} reviews={latest} />
                </TabsContent>
                <TabsContent value="architecture">
                  <ArchitectureTab a={a} projectId={projectId} runId={run.data.id} runStartedAt={run.data.started_at} reviews={latest} />
                </TabsContent>
                <TabsContent value="deliverables">
                  <DeliverablesTab runId={run.data.id} />
                </TabsContent>
              </Tabs>
            </div>
          ) : null}
        </section>
      </div>
      {run.data && <TraceSheet run={run.data} open={traceOpen} onOpenChange={setTraceOpen} />}
      <ClarificationDialog projectId={projectId} open={clarOpen} onOpenChange={setClarOpen} hasSample={!!p.scenario} />
      <PromptDialog projectId={projectId} prompt={p.prompt} open={promptOpen} onOpenChange={setPromptOpen} onSaved={() => reanalyze.mutate()} />
    </EvidenceProvider>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-[11px] text-muted-foreground">{label}</div>
      <div className="text-lg font-semibold tabular-nums">{value}</div>
    </div>
  );
}

function Documents({ project }: { project: Project }) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [replacing, setReplacing] = useState<DocumentInfo | null>(null);
  const upload = useMutation({
    mutationFn: ({ file, replaces }: { file: File; replaces?: string }) => api.uploadDocument(project.id, file, replaces),
    onSuccess: (d) => {
      toast.success(`${d.filename} added as ${d.kind.replace("_", " ")}${d.version > 1 ? ` (version ${d.version})` : ""}. Reanalyze to use it.`);
      qc.invalidateQueries({ queryKey: ["project", project.id] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const remove = useMutation({
    mutationFn: (docId: string) => api.removeDocument(project.id, docId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["project", project.id] }),
  });
  const docs = (project.documents ?? []).filter((d) => d.status === "active");
  useEffect(() => {
    if (replacing) input.current?.click();
  }, [replacing]);
  return (
    <div className="rounded-xl border bg-card p-3">
      <div className="mb-1.5 flex items-center justify-between">
        <span className="text-xs font-medium text-muted-foreground">Documents ({docs.length})</span>
        <Button
          size="xs"
          variant="ghost"
          onClick={() => {
            setReplacing(null);
            input.current?.click();
          }}
        >
          <Upload /> Upload
        </Button>
        <input
          ref={input}
          type="file"
          className="hidden"
          accept=".yaml,.yml,.json,.md,.markdown,.txt,.pdf"
          data-testid="doc-upload"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) upload.mutate({ file: f, replaces: replacing?.id });
            setReplacing(null);
            e.target.value = "";
          }}
        />
      </div>
      <ul className="space-y-1">
        {docs.map((d) => (
          <li key={d.id} className="group flex items-center gap-2 text-sm">
            {d.kind === "openapi" ? <FileCode2 className="size-3.5 text-primary" /> : <FileText className="size-3.5 text-muted-foreground" />}
            <span className="min-w-0 flex-1 truncate" title={d.filename}>
              {d.filename}
            </span>
            <span className="rounded bg-muted px-1 text-[10px] text-muted-foreground">
              {d.kind.replace("_", " ")}
              {d.version > 1 ? ` v${d.version}` : ""}
            </span>
            <button type="button" aria-label={`Replace ${d.filename}`} className="opacity-0 group-hover:opacity-100" onClick={() => setReplacing(d)}>
              <Replace className="size-3.5 text-muted-foreground hover:text-foreground" />
            </button>
            <button
              type="button"
              aria-label={`Remove ${d.filename}`}
              className="opacity-0 group-hover:opacity-100"
              onClick={() => confirm(`Remove ${d.filename} from this analysis?`) && remove.mutate(d.id)}
            >
              <Trash2 className="size-3.5 text-muted-foreground hover:text-destructive" />
            </button>
          </li>
        ))}
        {upload.isPending && (
          <li className="flex items-center gap-2 text-xs text-muted-foreground">
            <Loader2 className="size-3 animate-spin" /> Uploading and indexing…
          </li>
        )}
      </ul>
    </div>
  );
}

function Clarifications({ project, onAdd }: { project: Project; onAdd: () => void }) {
  const qc = useQueryClient();
  const review = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) => api.reviewClarification(project.id, id, approve),
    onSuccess: (c) => {
      qc.invalidateQueries({ queryKey: ["project", project.id] });
      toast.success(c.status === "approved" ? "Clarification approved. Reanalyze to compare before and after." : "Clarification rejected.");
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const items = project.clarifications ?? [];
  if (!items.length) return null;
  return (
    <div className="rounded-xl border bg-card p-3">
      <div className="mb-1.5 flex items-center justify-between">
        <span className="text-xs font-medium text-muted-foreground">Vendor answers</span>
        <Button size="xs" variant="ghost" onClick={onAdd}>
          <MessageSquarePlus /> Add
        </Button>
      </div>
      <ul className="space-y-2">
        {items.map((c) => (
          <li key={c.id} className="rounded-md border p-2 text-xs" data-testid="clarification">
            <div className="flex items-center gap-2">
              <span className="font-medium">{c.source}</span>
              <span
                className={cn(
                  "rounded px-1 text-[10px]",
                  c.status === "pending" && "bg-amber-100 text-amber-800",
                  c.status === "approved" && "bg-emerald-100 text-emerald-800",
                  c.status === "rejected" && "bg-red-100 text-red-800",
                )}
              >
                {c.status}
              </span>
            </div>
            <p className="mt-0.5 line-clamp-2 text-muted-foreground" title={c.text}>
              {c.provenance}
            </p>
            {c.status === "pending" && (
              <div className="mt-1.5 flex gap-1.5">
                <Button size="xs" onClick={() => review.mutate({ id: c.id, approve: true })} disabled={review.isPending}>
                  <Check /> Approve as evidence
                </Button>
                <Button size="xs" variant="outline" onClick={() => review.mutate({ id: c.id, approve: false })} disabled={review.isPending}>
                  <X /> Reject
                </Button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function InProgress({ running }: { running: boolean }) {
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 rounded-xl border bg-card px-4 py-3 text-sm">
        {running && <Loader2 className="size-4 animate-spin text-primary" />}
        {running ? "Analyzing. Progress shows in the Analysis panel; the report appears here when it's done." : "Loading…"}
      </div>
      <Skeleton className="h-10 w-96" />
      <Skeleton className="h-40" />
      <div className="grid gap-3 md:grid-cols-2">
        <Skeleton className="h-48" />
        <Skeleton className="h-48" />
      </div>
    </div>
  );
}

function ClarificationNeeded({ questions, explanation, onEdit }: { questions: string[]; explanation: string; onEdit: () => void }) {
  return (
    <div className="rounded-xl border border-amber-200 bg-amber-50/50 p-5">
      <h2 className="font-semibold">More information needed</h2>
      <p className="mt-1 text-sm text-muted-foreground">{explanation}</p>
      <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
        {questions.map((q) => (
          <li key={q}>{q}</li>
        ))}
      </ul>
      <Button className="mt-4" onClick={onEdit}>
        <Pencil /> Edit request
      </Button>
    </div>
  );
}

function ErrorState({ message }: { message: string }) {
  return (
    <div className="m-4 rounded-xl border border-red-200 bg-red-50 p-5 text-sm text-red-800">
      <div className="flex items-center gap-2 font-medium">
        <AlertTriangle className="size-4" /> Something went wrong
      </div>
      <p className="mt-1">{message}</p>
      <Link href="/" className="mt-3 inline-block text-xs underline">
        Back to new analysis
      </Link>
    </div>
  );
}
