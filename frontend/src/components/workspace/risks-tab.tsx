"use client";

import { CheckCircle2, CircleDot, Copy, GitCompareArrows } from "lucide-react";
import { toast } from "sonner";
import type { Assessment, ReviewRecord } from "@/lib/types";
import { isPending } from "@/lib/review";
import { Button } from "@/components/ui/button";
import { SeverityBadge } from "@/components/app/badges";
import { EvidenceButton } from "@/components/app/evidence";
import { ReviewChip, useAddReview } from "./review-menu";
import { Empty, More, Section } from "./section";

export function RisksTab({ a, projectId, runId, runStartedAt, reviews }: { a: Assessment; projectId: string; runId: string; runStartedAt: string; reviews: Record<string, ReviewRecord> }) {
  const add = useAddReview(projectId, runId);
  const openQ = a.vendor_questions.filter((q) => q.status === "open");
  const answered = a.vendor_questions.filter((q) => q.status === "answered");
  const statusOf = (r: Assessment["risks"][number]) => {
    const key = r.source || r.id;
    const pending = isPending(reviews[key], runStartedAt) ? reviews[key] : undefined;
    return pending ? (pending.action === "resolve" ? "resolved" : pending.action === "reopen" ? "open" : r.status) : r.status;
  };
  const openRisks = a.risks.filter((r) => statusOf(r) !== "resolved");
  const doneRisks = a.risks.filter((r) => statusOf(r) === "resolved");
  const renderRisk = (r: Assessment["risks"][number]) => {
              const key = r.source || r.id;
              const pending = isPending(reviews[key], runStartedAt) ? reviews[key] : undefined;
              const status = statusOf(r);
              return (
                <li key={r.id} className="flex items-start gap-3 py-2.5 text-sm" data-testid={`risk-${r.id}`}>
                  {status === "resolved" ? <CheckCircle2 className="mt-0.5 size-4 text-emerald-600" /> : <CircleDot className="mt-0.5 size-4 text-amber-600" />}
                  <div className="flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={status === "resolved" ? "font-medium text-muted-foreground line-through" : "font-medium"}>{r.title}</span>
                      <SeverityBadge value={r.severity} />
                      {r.review && <ReviewChip review={r.review} />}
                      {pending && <ReviewChip review={pending} pending />}
                    </div>
                    <p className="mt-0.5 text-xs">
                      <span className="text-muted-foreground">What to do: </span>
                      {r.mitigation}
                    </p>
                    <details className="mt-0.5 text-xs text-muted-foreground">
                      <summary className="cursor-pointer hover:text-foreground">Why</summary>
                      {r.description}
                    </details>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    <EvidenceButton ids={r.evidence_ids} title={r.title} />
                    <Button size="xs" variant="outline" onClick={() => add.mutate({ finding_key: key, finding_type: "risk", action: status === "resolved" ? "reopen" : "resolve" })}>
                      {status === "resolved" ? "Reopen" : "Resolve"}
                    </Button>
                  </div>
                </li>
              );
            };
  return (
    <div className="space-y-4">
      <Section
        title={`Questions for the vendor (${openQ.length})`}
        description="Send these to the vendor. Add their answers with Add clarification, then reanalyze."
        action={
          openQ.length > 0 && (
            <Button
              size="xs"
              variant="outline"
              onClick={() =>
                navigator.clipboard
                  .writeText(openQ.map((q, i) => `${i + 1}. ${q.question}`).join("\n"))
                  .then(() => toast.success("Questions copied"), () => toast.error("Could not copy"))
              }
            >
              <Copy /> Copy questions
            </Button>
          )
        }
      >
        {openQ.length === 0 ? (
          <Empty>No open questions.</Empty>
        ) : (
          <ol className="space-y-3">
            {openQ.map((q, i) => (
              <li key={q.id} className="flex gap-3 text-sm">
                <span className="w-5 shrink-0 text-right text-muted-foreground tabular-nums">{i + 1}.</span>
                <div className="min-w-0 flex-1">
                  <p>{q.question}</p>
                  {q.rationale && <p className="mt-0.5 text-xs text-muted-foreground">Why: {q.rationale}</p>}
                </div>
                {q.priority === "P1" && <span className="h-fit rounded bg-amber-100 px-1.5 text-[11px] text-amber-800">High priority</span>}
                <EvidenceButton ids={q.evidence_ids} title={q.question} />
              </li>
            ))}
          </ol>
        )}
        {answered.length > 0 && (
          <details className="mt-3 text-xs">
            <summary className="cursor-pointer text-muted-foreground">Already answered ({answered.length})</summary>
            <ul className="mt-1 list-disc pl-4">
              {answered.map((q) => (
                <li key={q.id}>{q.question}</li>
              ))}
            </ul>
          </details>
        )}
      </Section>

      <Section title="Risks" description="Severity comes from fixed rules; a matching past incident raises it.">
        {openRisks.length === 0 ? (
          <Empty>No open risks.</Empty>
        ) : (
          <ul className="divide-y">{openRisks.map(renderRisk)}</ul>
        )}
        {doneRisks.length > 0 && (
          <details className="mt-2 text-xs">
            <summary className="cursor-pointer text-muted-foreground">Resolved ({doneRisks.length})</summary>
            <ul className="divide-y">{doneRisks.map(renderRisk)}</ul>
          </details>
        )}
      </Section>

      {a.conflicts.length > 0 && (
        <Section title="Conflicting sources" description="Internal documents that disagree. Follow the current one.">
          <ul className="space-y-2 text-sm">
            {a.conflicts.map((c) => (
              <li key={c.id} className="flex items-start gap-2">
                <GitCompareArrows className="mt-0.5 size-4 shrink-0 text-orange-600" />
                <div className="min-w-0 flex-1">
                  <div className="font-medium">{c.topic}</div>
                  <p className="text-xs">
                    {c.sources.map((s) => `${s.document_id} (${s.status})`).join(" vs ")}. {c.resolution}
                  </p>
                </div>
                <EvidenceButton ids={c.sources.map((s) => s.evidence_id)} title={c.topic} />
              </li>
            ))}
          </ul>
        </Section>
      )}

      <More title={`What the vendor docs leave out (${a.missing_information.length})`}>
        <ul className="divide-y">
          {a.missing_information.map((g) => (
            <li key={g.id} className="flex items-start gap-3 py-2 text-sm">
              {g.resolved ? <CheckCircle2 className="mt-0.5 size-4 text-emerald-600" /> : <CircleDot className="mt-0.5 size-4 text-slate-500" />}
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  <span className={g.resolved ? "text-muted-foreground" : "font-medium"}>{g.title}</span>
                  <SeverityBadge value={g.severity} />
                  {g.resolved && <span className="text-[11px] text-emerald-700">resolved by clarification</span>}
                </div>
                <p className="text-xs text-muted-foreground">{g.detail}</p>
              </div>
              <EvidenceButton ids={[...g.evidence_ids, ...g.knowledge_refs, ...g.resolved_by]} title={g.title} />
            </li>
          ))}
        </ul>
      </More>
    </div>
  );
}
