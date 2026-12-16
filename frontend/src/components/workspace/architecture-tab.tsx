"use client";

import { useState } from "react";
import { KeyRound, ShieldAlert } from "lucide-react";
import type { Assessment, ComponentAction, ReviewRecord } from "@/lib/types";
import { isPending } from "@/lib/review";
import { ActionBadge } from "@/components/app/badges";
import { EvidenceButton } from "@/components/app/evidence";
import { MermaidDiagram } from "@/components/app/mermaid-diagram";
import { cn } from "@/lib/utils";
import { ReviewChip, ReviewMenu } from "./review-menu";
import { Empty, More, Section } from "./section";

const ACTION_OPTIONS = (["REUSE", "EXTEND", "BUILD", "REPLACE", "INVESTIGATE"] as ComponentAction[]).map((a) => ({ value: a, label: a.charAt(0) + a.slice(1).toLowerCase() }));

const VIEWS = [
  { key: "proposed", label: "Proposed state" },
  { key: "current", label: "Current state" },
  { key: "sequence", label: "Main sequence" },
  { key: "failure", label: "Failure & recovery" },
];

const LEGEND = [
  { label: "Reuse as-is", cls: "bg-emerald-100 border-emerald-500" },
  { label: "Modify / extend", cls: "bg-blue-100 border-blue-500" },
  { label: "Proposed new", cls: "bg-amber-100 border-amber-500" },
  { label: "Unresolved", cls: "bg-red-100 border-red-500" },
  { label: "External vendor", cls: "bg-slate-100 border-slate-400 border-dashed" },
];

/** Joins required changes, ignoring placeholder "None" entries. */
const changes = (xs: string[]) => xs.filter((x) => x.trim().toLowerCase() !== "none").join(" · ");

export function ArchitectureTab({ a, projectId, runId, runStartedAt, reviews }: { a: Assessment; projectId: string; runId: string; runStartedAt: string; reviews: Record<string, ReviewRecord> }) {
  const [view, setView] = useState("proposed");
  const diagrams = a.architecture.diagrams;
  const problems = (a.validation.diagram_problems as Record<string, string[]> | undefined) ?? {};
  const chosen = a.implementation_options.find((o) => o.recommended) ?? a.implementation_options[0];
  const others = a.implementation_options.filter((o) => o !== chosen);
  const sm = a.validation.status_mapping;
  return (
    <div className="space-y-4">
      {chosen && (
        <Section title={`Recommended plan: ${chosen.title}`} description={chosen.description}>
          <ol className="space-y-1 text-sm">
            {a.implementation_plan.map((p, i) => (
              <li key={p.phase}>
                <span className="font-medium">
                  {i + 1}. {p.phase.replace(/^Phase \d+\s*[—-]\s*/, "")}
                </span>
                <span className="text-muted-foreground"> · {p.goal}</span>
              </li>
            ))}
          </ol>
          <details className="mt-2 text-xs">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">Show tasks for each step</summary>
            <ol className="mt-1 space-y-2">
              {a.implementation_plan.map((p, i) => (
                <li key={p.phase}>
                  <div className="font-medium">
                    {i + 1}. {p.phase.replace(/^Phase \d+\s*[—-]\s*/, "")}
                  </div>
                  <ul className="list-disc pl-5 leading-5">
                    {p.items.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>
          </details>
          {chosen.deferred.length > 0 && <p className="mt-2 text-xs text-muted-foreground">Left for later: {chosen.deferred.join("; ")}</p>}
          {others.map((o) => (
            <p key={o.key} className="mt-2 text-xs text-muted-foreground">
              Other option: <span className="text-foreground">{o.title}</span>. {o.description}
            </p>
          ))}
        </Section>
      )}

      <Section title="Components: reuse, extend or build" description="Existing ones were found in the service catalog and code. New ones don't exist yet.">
        <ul className="divide-y">
          {a.component_decisions.map((d) => {
            const pending = isPending(reviews[d.key], runStartedAt) ? reviews[d.key] : undefined;
            return (
              <li key={d.key} className="py-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <ActionBadge value={d.action} />
                  <span className="min-w-[12rem] flex-1 text-sm font-medium">
                    {d.name}
                    {!d.existing && <span className="ml-1.5 text-[11px] font-normal text-muted-foreground">new</span>}
                  </span>
                  <EvidenceButton ids={d.evidence_ids} title={d.name} />
                  <ReviewMenu projectId={projectId} runId={runId} findingKey={d.key} findingType="component" overrideField="action" overrideOptions={ACTION_OPTIONS} aiValue={d.action} />
                </div>
                {changes(d.required_changes) && <p className="mt-1 text-xs text-muted-foreground">{changes(d.required_changes)}</p>}
                {d.open_questions.length > 0 && <p className="mt-0.5 text-xs text-amber-800">Open: {d.open_questions.join("; ")}</p>}
                {(d.review || pending) && (
                  <div className="mt-1 flex gap-1">
                    {d.review && <ReviewChip review={d.review} aiValue={d.ai_action} />}
                    {pending && <ReviewChip review={pending} pending />}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </Section>

      <Section
        title="Diagram"
        action={
          <div className="flex rounded-lg bg-muted p-0.5 text-xs">
            {VIEWS.filter((v) => diagrams[v.key]).map((v) => (
              <button
                key={v.key}
                type="button"
                onClick={() => setView(v.key)}
                className={cn("rounded-md px-2 py-1", view === v.key ? "bg-background font-medium shadow-sm" : "text-muted-foreground")}
              >
                {v.label}
              </button>
            ))}
          </div>
        }
      >
        <div className="mb-3 flex flex-wrap gap-3 text-[11px]">
          {LEGEND.map((l) => (
            <span key={l.label} className="flex items-center gap-1.5">
              <span className={cn("size-3 rounded-sm border", l.cls)} /> {l.label}
            </span>
          ))}
        </div>
        {diagrams[view] ? <MermaidDiagram key={view} source={diagrams[view]} /> : <p className="text-sm text-muted-foreground">No diagram.</p>}
        {problems[view]?.length ? <p className="mt-2 text-xs text-amber-700">Diagram check: {problems[view].join("; ")}</p> : null}
      </Section>

      <More title="Technical details">
        <div>
          <div className="flex items-center gap-2 text-sm font-medium">
            Authentication <EvidenceButton ids={a.authentication.evidence_ids} title="Authentication" />
          </div>
          <div className="mt-1 flex flex-wrap gap-1.5 text-xs">
            {a.authentication.methods.length ? (
              a.authentication.methods.map((m) => (
                <span key={m.name} className="flex items-center gap-1 rounded border px-1.5 py-0.5">
                  <KeyRound className="size-3" />
                  {m.type} {m.flows?.join(", ")}
                </span>
              ))
            ) : (
              <span className="text-muted-foreground">Not documented</span>
            )}
            {a.authentication.scopes.length > 0 && <span className="font-mono text-muted-foreground">scopes: {a.authentication.scopes.join(" ")}</span>}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {a.authentication.token_lifecycle} {a.authentication.tenant_isolation}
          </p>
          {a.authentication.security_review_required && (
            <div className="mt-2 flex gap-1.5 text-xs text-red-800">
              <ShieldAlert className="mt-0.5 size-3.5 shrink-0" /> Security review needed: {a.authentication.security_review_reasons.join("; ")}
            </div>
          )}
        </div>

        <div>
          <div className="text-sm font-medium">Status mapping</div>
          {sm ? (
            <p className="mt-1 text-xs">
              Vendor statuses: {sm.vendor_statuses.join(", ")}. Need an explicit mapping: <b>{sm.needs_mapping.join(", ") || "none"}</b>.
            </p>
          ) : (
            <Empty>No vendor status list and platform state machine were both found.</Empty>
          )}
        </div>

        <div>
          <div className="text-sm font-medium">Vendor API operations</div>
          <ul className="mt-1 grid gap-1 text-xs md:grid-cols-2">
            {a.vendor_capabilities
              .filter((v) => v.kind !== "auth")
              .map((v) => (
                <li key={v.key} className="flex items-center gap-2">
                  <code className="font-mono">{v.method ? `${v.method} ${v.path}` : v.name}</code>
                  <span className="truncate text-muted-foreground">{v.summary}</span>
                  {v.source !== "contract" && <span className="rounded bg-amber-100 px-1 text-[10px] text-amber-800">{v.source}</span>}
                </li>
              ))}
          </ul>
        </div>

        <div>
          <div className="text-sm font-medium">Dependencies</div>
          <ul className="mt-1 space-y-0.5 text-xs">
            {a.dependencies.map((d) => (
              <li key={d.component}>
                {d.component} <span className="text-muted-foreground">→ {d.depends_on.join(", ") || "none"}</span>
              </li>
            ))}
          </ul>
        </div>

        <div>
          <div className="text-sm font-medium">Assumptions</div>
          <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs">
            {[...a.architecture.assumptions, ...a.assumptions].map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </div>

        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground">Diagram source (Mermaid)</summary>
          <pre className="mt-1 overflow-auto rounded bg-muted p-2 font-mono text-[11px]">{diagrams[view]}</pre>
        </details>
      </More>
    </div>
  );
}
