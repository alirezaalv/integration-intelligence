import { cn } from "@/lib/utils";
import type { Classification, ComponentAction, Severity } from "@/lib/types";

const pill = "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap";

export const CLASSIFICATION_LABEL: Record<Classification, string> = {
  SUPPORTED: "Supported",
  PARTIALLY_SUPPORTED: "Partially supported",
  NOT_DOCUMENTED: "Not documented",
  EXPLICITLY_UNSUPPORTED: "Explicitly unsupported",
  UNKNOWN: "Unknown",
  CONFLICTING_EVIDENCE: "Conflicting evidence",
};

const CLASSIFICATION_STYLE: Record<Classification, string> = {
  SUPPORTED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PARTIALLY_SUPPORTED: "bg-amber-50 text-amber-700 border-amber-200",
  NOT_DOCUMENTED: "bg-slate-100 text-slate-700 border-slate-300 border-dashed",
  EXPLICITLY_UNSUPPORTED: "bg-red-50 text-red-700 border-red-200",
  UNKNOWN: "bg-slate-50 text-slate-600 border-slate-200",
  CONFLICTING_EVIDENCE: "bg-orange-50 text-orange-700 border-orange-200",
};

export function ClassificationBadge({ value, className }: { value: Classification; className?: string }) {
  return <span className={cn(pill, CLASSIFICATION_STYLE[value], className)}>{CLASSIFICATION_LABEL[value]}</span>;
}

const ACTION_STYLE: Record<ComponentAction, string> = {
  REUSE: "bg-emerald-50 text-emerald-700 border-emerald-200",
  EXTEND: "bg-blue-50 text-blue-700 border-blue-200",
  BUILD: "bg-amber-50 text-amber-800 border-amber-200",
  REPLACE: "bg-purple-50 text-purple-700 border-purple-200",
  INVESTIGATE: "bg-red-50 text-red-700 border-red-200",
};

export function ActionBadge({ value }: { value: ComponentAction }) {
  return <span className={cn(pill, ACTION_STYLE[value])}>{value.charAt(0) + value.slice(1).toLowerCase()}</span>;
}

const SEVERITY_STYLE: Record<Severity, string> = {
  high: "bg-red-50 text-red-700 border-red-200",
  medium: "bg-amber-50 text-amber-700 border-amber-200",
  low: "bg-slate-50 text-slate-600 border-slate-200",
};

export function SeverityBadge({ value }: { value: Severity }) {
  return <span className={cn(pill, SEVERITY_STYLE[value])}>{value}</span>;
}

export function PriorityBadge({ value }: { value: string }) {
  const style = value === "must" ? "bg-indigo-50 text-indigo-700 border-indigo-200" : value === "should" ? "bg-sky-50 text-sky-700 border-sky-200" : "bg-slate-50 text-slate-600 border-slate-200";
  return <span className={cn(pill, "uppercase", style)}>{value}</span>;
}

export function ReadinessBadge({ value, large }: { value?: string | null; large?: boolean }) {
  if (!value) return null;
  const style =
    value === "Blocked" ? "bg-red-50 text-red-700 border-red-200" : value === "Needs clarification" ? "bg-amber-50 text-amber-800 border-amber-200" : "bg-emerald-50 text-emerald-700 border-emerald-200";
  return <span className={cn(pill, style, large && "text-xs px-2.5 py-1")}>{value}</span>;
}


/** One plain verdict for a finding's sources: do they exist, and does their text back the claim? */
export function SourceCheck({ validity, support }: { validity: string; support: string }) {
  const [label, style] =
    validity !== "valid" ? ["Source missing", "text-red-700"]
    : support === "supported" ? ["OK", "text-emerald-700"]
    : support === "weak" ? ["Weak match", "text-amber-700"]
    : support === "not_checked" || support === "unverifiable" ? ["Not checked", "text-slate-500"]
    : ["Not backed by source", "text-red-700"];
  return <span className={cn("text-xs", style)} title={`references: ${validity.replace("_", " ")}; support: ${support.replace("_", " ")}`}>{label}</span>;
}
