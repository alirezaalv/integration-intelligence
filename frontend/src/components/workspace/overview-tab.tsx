"use client";

import { ArrowRight, Sparkles, TriangleAlert } from "lucide-react";
import type { Assessment, Classification, RunDiff } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { ClassificationBadge, ReadinessBadge } from "@/components/app/badges";
import { Empty, More, Section } from "./section";

export function OverviewTab({ a, diff, onTab }: { a: Assessment; diff: RunDiff | null; onTab: (tab: string) => void }) {
  const cov = a.coverage;
  const ready = a.readiness;
  const run = a.run;
  const openQ = a.vendor_questions.filter((q) => q.status === "open").length;

  return (
    <div className="space-y-4">
      {diff && <DiffCard diff={diff} />}

      <Section
        title="Summary"
        description={
          a.summary_generated_by === "llm" ? (
            <span className="inline-flex items-center gap-1">
              <Sparkles className="size-3" /> Written by {run.provider}:{run.model} from checked findings
            </span>
          ) : (
            "Written from a template (no AI model)"
          )
        }
      >
        <p className="text-sm leading-6">{a.executive_summary}</p>
        {ready && ready.reasons.length > 0 && (
          <div className="mt-3">
            <div className="mb-1 text-xs font-medium text-muted-foreground">What&apos;s holding it back</div>
            <ul className="space-y-1 text-sm">
              {ready.reasons.map((r) => (
                <li key={r} className="flex gap-2">
                  <TriangleAlert className="mt-0.5 size-3.5 shrink-0 text-amber-600" />
                  {r}
                </li>
              ))}
            </ul>
          </div>
        )}
        {a.recommended_approach && (
          <div className="mt-3 rounded-lg border border-indigo-100 bg-indigo-50/50 p-3 text-sm">
            <div className="mb-1 text-xs font-medium text-indigo-700">Recommended approach</div>
            {a.recommended_approach}
          </div>
        )}
      </Section>

      <Section title="Next steps">
        <ul className="space-y-1.5 text-sm">
          {a.next_actions.map((n) => (
            <li key={n} className="flex gap-2">
              <ArrowRight className="mt-1 size-3 shrink-0 text-primary" /> {n}
            </li>
          ))}
        </ul>
        <div className="mt-3 flex flex-wrap gap-2">
          {openQ > 0 && (
            <Button size="sm" variant="outline" onClick={() => onTab("risks")}>
              See {openQ} vendor question{openQ === 1 ? "" : "s"}
            </Button>
          )}
          <Button size="sm" variant="outline" onClick={() => onTab("capabilities")}>
            Check requirements
          </Button>
          <Button size="sm" variant="outline" onClick={() => onTab("deliverables")}>
            Export documents
          </Button>
        </div>
      </Section>

      <More title="How the score was worked out">
        {cov ? (
          <div>
            <div className="text-sm font-medium">
              Coverage {Math.round(cov.score * 100)}% <span className="font-normal text-muted-foreground">({cov.numerator} of {cov.denominator} weighted points)</span>
            </div>
            <table className="mt-2 w-full text-xs">
              <thead className="text-muted-foreground">
                <tr className="text-left">
                  <th className="py-1 font-normal">Req</th>
                  <th className="font-normal">Weight</th>
                  <th className="font-normal">Vendor support</th>
                  <th className="text-right font-normal">Score</th>
                </tr>
              </thead>
              <tbody>
                {cov.rows.map((r) => (
                  <tr key={r.requirement_id} className="border-t">
                    <td className="py-1">{r.requirement_id}</td>
                    <td>
                      {r.weight} ({r.priority})
                    </td>
                    <td>
                      <ClassificationBadge value={r.classification} />
                    </td>
                    <td className="text-right tabular-nums">
                      {r.weight} × {r.value} = {r.contribution}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-[11px] text-muted-foreground">{cov.formula}</p>
          </div>
        ) : (
          <Empty>Coverage was not computed.</Empty>
        )}
        {ready && (
          <div>
            <div className="flex items-center gap-2 text-sm font-medium">
              Readiness <ReadinessBadge value={ready.state} />
            </div>
            <p className="text-xs text-muted-foreground">Decided by fixed rules. It means ready for engineering review, not for production.</p>
            <ul className="mt-1 space-y-0.5 text-xs">
              {ready.rules_evaluated.map((r) => (
                <li key={r.rule} className={r.triggered ? "font-medium" : "text-muted-foreground"}>
                  {r.triggered ? "●" : "○"} {r.rule.replace(/_/g, " ")} → {r.outcome}
                </li>
              ))}
            </ul>
          </div>
        )}
        <div>
          <div className="text-sm font-medium">Run details</div>
          <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
            <dt className="text-muted-foreground">Mode</dt>
            <dd>{run.analysis_mode === "ai" ? `AI mode (${run.provider}: ${run.model})` : "Rules only (no AI model)"}</dd>
            <dt className="text-muted-foreground">Search</dt>
            <dd>
              {run.retrieval_mode}
              {run.retrieval_fallback_reason && <span className="text-amber-700"> (fallback: {run.retrieval_fallback_reason})</span>}
            </dd>
            <dt className="text-muted-foreground">Skills</dt>
            <dd>{run.selected_skills.join(", ")}</dd>
            <dt className="text-muted-foreground">Tool calls</dt>
            <dd>
              {run.tool_calls} of {run.budget.max_tool_calls} · {run.iterations} of {run.budget.max_iterations} rounds
            </dd>
            <dt className="text-muted-foreground">Time</dt>
            <dd>{run.duration_ms != null ? `${(run.duration_ms / 1000).toFixed(1)} s` : "—"}</dd>
            {Object.keys(run.token_usage).length > 0 && (
              <>
                <dt className="text-muted-foreground">AI tokens</dt>
                <dd>
                  {run.token_usage.input_tokens} in / {run.token_usage.output_tokens} out · {run.token_usage.llm_calls} calls
                </dd>
              </>
            )}
          </dl>
          {run.unresolved_items.length > 0 && (
            <ul className="mt-2 list-disc pl-4 text-xs text-amber-800">
              {run.unresolved_items.map((u) => (
                <li key={u}>{u}</li>
              ))}
            </ul>
          )}
        </div>
      </More>
    </div>
  );
}

function DiffCard({ diff }: { diff: RunDiff }) {
  const pct = (v: number | null) => (v == null ? "—" : `${Math.round(v * 100)}%`);
  const nothing =
    !diff.classification_changes.length && !diff.gaps_resolved.length && !diff.gaps_new.length && !diff.component_changes.length && diff.coverage.before === diff.coverage.after;
  return (
    <Section title="What changed since the previous run" className="border-indigo-200 bg-indigo-50/30">
      {nothing ? (
        <Empty>No changes in classifications, gaps or components.</Empty>
      ) : (
        <div className="space-y-3 text-sm">
          <div className="flex flex-wrap gap-6">
            <div>
              <div className="text-xs text-muted-foreground">Coverage</div>
              <div className="font-medium tabular-nums">
                {pct(diff.coverage.before)} → {pct(diff.coverage.after)}
              </div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Readiness</div>
              <div className="flex items-center gap-1">
                <ReadinessBadge value={diff.readiness.before} /> → <ReadinessBadge value={diff.readiness.after} />
              </div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">New evidence</div>
              <div className="font-medium">{diff.evidence_added} sources</div>
            </div>
          </div>
          {diff.classification_changes.length > 0 && (
            <ul className="space-y-1">
              {diff.classification_changes.map((c) => (
                <li key={c.requirement_id + c.change} className="flex flex-wrap items-center gap-1.5 text-xs">
                  <span className="font-mono">{c.requirement_id}</span> {c.requirement}:
                  {c.before ? <ClassificationBadge value={c.before as Classification} /> : <span className="text-muted-foreground">new</span>}→
                  {c.after ? <ClassificationBadge value={c.after as Classification} /> : <span className="text-muted-foreground">removed</span>}
                </li>
              ))}
            </ul>
          )}
          {diff.gaps_resolved.length > 0 && <p className="text-xs">Gaps closed: {diff.gaps_resolved.length}</p>}
          {diff.gaps_new.length > 0 && <p className="text-xs">New gaps: {diff.gaps_new.map((g) => g.title).join("; ")}</p>}
        </div>
      )}
    </Section>
  );
}
