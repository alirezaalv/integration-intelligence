"use client";

import type { ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, Pencil, RotateCcw, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { ReviewRecord } from "@/lib/types";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

export function useAddReview(projectId: string, runId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { finding_key: string; finding_type: string; action: string; value?: Record<string, unknown>; comment?: string }) =>
      api.addReview(projectId, { ...body, run_id: runId }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["reviews", projectId] });
      toast.success("Saved. Reanalyze to apply it.");
    },
    onError: (e: Error) => toast.error(e.message),
  });
}

export function ReviewMenu({
  projectId,
  runId,
  findingKey,
  findingType,
  overrideOptions,
  overrideField,
  aiValue,
  extra = [],
}: {
  extra?: { label: string; icon: ReactNode; onClick: () => void }[];
  projectId: string;
  runId?: string;
  findingKey: string;
  findingType: "mapping" | "component";
  overrideOptions: { value: string; label: string }[];
  overrideField: "classification" | "action";
  aiValue: string;
}) {
  const add = useAddReview(projectId, runId);
  const send = (action: string, value?: Record<string, unknown>) => add.mutate({ finding_key: findingKey, finding_type: findingType, action, value });
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label="Review this finding"
        className="inline-flex h-6 items-center gap-1 rounded-md border px-1.5 text-[11px] text-muted-foreground hover:bg-muted hover:text-foreground"
      >
        Review <ChevronDown className="size-3" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        <DropdownMenuItem onClick={() => send("approve", { [overrideField]: aiValue })}>
          <Check /> Agree
        </DropdownMenuItem>
        <DropdownMenuItem onClick={() => send("reject")}>
          <X /> Disagree
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuSub>
          <DropdownMenuSubTrigger>
            <Pencil /> Change to…
          </DropdownMenuSubTrigger>
          <DropdownMenuSubContent className="w-56">
            {overrideOptions
              .filter((o) => o.value !== aiValue)
              .map((o) => (
                <DropdownMenuItem key={o.value} onClick={() => send("override", { [overrideField]: o.value })}>
                  {o.label}
                </DropdownMenuItem>
              ))}
          </DropdownMenuSubContent>
        </DropdownMenuSub>
        {extra.length > 0 && <DropdownMenuSeparator />}
        {extra.map((x) => (
          <DropdownMenuItem key={x.label} onClick={x.onClick}>
            {x.icon} {x.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

const LABEL: Record<string, string> = { approve: "agreed", reject: "disagreed", override: "changed", resolve: "resolved", reopen: "reopened", remove: "removed", edit: "edited", add: "added" };

export function ReviewChip({ review, pending, aiValue }: { review?: ReviewRecord | { action: string; value?: Record<string, unknown> | null; comment?: string }; pending?: boolean; aiValue?: string | null }) {
  if (!review) return null;
  const v = review.value ? Object.values(review.value)[0] : undefined;
  const style =
    review.action === "approve" ? "border-emerald-200 bg-emerald-50 text-emerald-700" : review.action === "reject" ? "border-red-200 bg-red-50 text-red-700" : "border-indigo-200 bg-indigo-50 text-indigo-700";
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[10.5px]", style)} title={pending ? "Recorded after this run — reanalyze to apply" : "Human decision applied in this run"}>
      {review.action === "reopen" ? <RotateCcw className="size-3" /> : null}
      You: {LABEL[review.action] ?? review.action}
      {review.action === "override" && v ? ` → ${String(v).replace(/_/g, " ").toLowerCase()}` : ""}
      {aiValue && review.action === "override" ? ` (was ${aiValue.replace(/_/g, " ").toLowerCase()})` : ""}
      {pending ? " · applies on reanalyze" : ""}
    </span>
  );
}
