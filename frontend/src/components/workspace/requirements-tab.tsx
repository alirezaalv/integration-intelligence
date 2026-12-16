"use client";

import { useState, type ReactNode } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import type { Assessment, CapabilityMapping, Classification, ReviewRecord } from "@/lib/types";
import { isPending, requirementKey } from "@/lib/review";
import { Button } from "@/components/ui/button";
import { CLASSIFICATION_LABEL, ClassificationBadge, PriorityBadge, SourceCheck } from "@/components/app/badges";
import { EvidenceButton } from "@/components/app/evidence";
import { RequirementDialog } from "./dialogs";
import { ReviewChip, ReviewMenu, useAddReview } from "./review-menu";
import { Section } from "./section";

const CLASS_OPTIONS = (Object.keys(CLASSIFICATION_LABEL) as Classification[]).map((c) => ({ value: c, label: CLASSIFICATION_LABEL[c] }));

type Editing = { key: string; text: string; priority: "must" | "should" | "could" } | null | undefined;

/** One row per requirement: what we need, whether the vendor documents it, and the sources. */
export function RequirementsTab({ a, projectId, runId, runStartedAt, reviews }: { a: Assessment; projectId: string; runId: string; runStartedAt: string; reviews: Record<string, ReviewRecord> }) {
  const [editing, setEditing] = useState<Editing>(undefined);
  const addReview = useAddReview(projectId, runId);
  const pendingReqEdits = Object.values(reviews).filter((r) => r.finding_type === "requirement" && isPending(r, runStartedAt));

  return (
    <div className="space-y-4">
      <Section
        title="Requirements"
        description="Does the vendor document each one? Missing documentation never counts as unsupported."
        action={
          <Button size="xs" variant="outline" onClick={() => setEditing(null)}>
            <Plus /> Add requirement
          </Button>
        }
      >
        <ul className="divide-y">
          {a.capability_mapping.map((m) => {
            const key = requirementKey(m.requirement);
            const req = a.requirements.find((r) => r.id === m.requirement_id);
            return (
              <Row
                key={m.requirement_id}
                m={m}
                review={isPending(reviews[key], runStartedAt) ? reviews[key] : undefined}
                menu={
                  <ReviewMenu
                    projectId={projectId}
                    runId={runId}
                    findingKey={key}
                    findingType="mapping"
                    overrideField="classification"
                    overrideOptions={CLASS_OPTIONS}
                    aiValue={m.classification}
                    extra={[
                      { label: "Edit requirement", icon: <Pencil />, onClick: () => setEditing({ key, text: m.requirement, priority: req?.priority ?? m.priority }) },
                      { label: "Remove requirement", icon: <Trash2 />, onClick: () => addReview.mutate({ finding_key: key, finding_type: "requirement", action: "remove" }) },
                    ]}
                  />
                }
              />
            );
          })}
        </ul>
        {pendingReqEdits.length > 0 && (
          <div className="mt-2 space-y-1 border-t pt-2">
            {pendingReqEdits.map((r) => (
              <div key={r.id} className="text-xs">
                <ReviewChip review={r} pending /> <span className="text-muted-foreground">{String((r.value as { text?: string } | null)?.text ?? r.finding_key)}</span>
              </div>
            ))}
          </div>
        )}
        {a.constraints.length > 0 && (
          <div className="mt-3 border-t pt-3 text-sm">
            <span className="text-xs font-medium text-muted-foreground">Constraints: </span>
            {a.constraints.map((c) => c.text).join(" · ")}
          </div>
        )}
      </Section>

      {editing !== undefined && <RequirementDialog projectId={projectId} runId={runId} open onOpenChange={(o) => !o && setEditing(undefined)} initial={editing} />}
    </div>
  );
}

function Row({ m, review, menu }: { m: CapabilityMapping; review?: ReviewRecord; menu: ReactNode }) {
  // Skip "missing" notes that only repeat the vendor text.
  const missing = m.missing_information.filter((x) => !m.vendor_capability.includes(x));
  return (
    <li className="py-3" data-testid={`mapping-${m.requirement_id}`}>
      <div className="flex flex-wrap items-start gap-2">
        <PriorityBadge value={m.priority} />
        <span className="min-w-[12rem] flex-1 font-medium">{m.requirement}</span>
        <ClassificationBadge value={m.classification} />
        <EvidenceButton ids={m.evidence_ids} title={`${m.requirement_id}: ${m.requirement}`} />
        {menu}
      </div>
      <p className="mt-1 text-sm text-muted-foreground">{m.vendor_capability}</p>
      {missing.length > 0 && <p className="mt-0.5 text-sm text-amber-800">Missing: {missing.join("; ")}</p>}
      {(m.review || review) && (
        <div className="mt-1 flex flex-wrap gap-1">
          {m.review && <ReviewChip review={m.review} aiValue={m.ai_classification} />}
          {review && <ReviewChip review={review} pending />}
        </div>
      )}
      <details className="mt-1 text-xs">
        <summary className="cursor-pointer text-muted-foreground hover:text-foreground">Details</summary>
        <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          <dt className="text-muted-foreground">ID</dt>
          <dd className="font-mono">{m.requirement_id}</dd>
          {m.endpoints.length > 0 && (
            <>
              <dt className="text-muted-foreground">Vendor API</dt>
              <dd className="font-mono">{m.endpoints.join(", ")}</dd>
            </>
          )}
          <dt className="text-muted-foreground">On our platform</dt>
          <dd>{m.existing_capability || "Nothing found"}</dd>
          {m.recommended_action && (
            <>
              <dt className="text-muted-foreground">Suggested action</dt>
              <dd>{m.recommended_action}</dd>
            </>
          )}
          <dt className="text-muted-foreground">Source check</dt>
          <dd>
            <SourceCheck validity={m.verification.reference_validity} support={m.verification.semantic_support} />
          </dd>
        </dl>
      </details>
    </li>
  );
}
