"use client";

import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { BookOpen, Code2, FileText, Layers, MessageSquareQuote, ServerCog, ShieldCheck, ShieldAlert } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";
import type { Assessment, Evidence } from "@/lib/types";

const SOURCE_META: Record<Evidence["source_type"], { label: string; icon: typeof FileText }> = {
  vendor_openapi: { label: "Vendor API contract", icon: Layers },
  vendor_doc: { label: "Vendor documentation", icon: FileText },
  vendor_clarification: { label: "Vendor clarification (human-approved)", icon: MessageSquareQuote },
  code: { label: "Internal code", icon: Code2 },
  knowledge: { label: "Knowledge base", icon: BookOpen },
  catalog: { label: "Service catalog", icon: ServerCog },
  requirement: { label: "Business requirement", icon: FileText },
};

type Ctx = { open: (ids: string[], title?: string) => void; evidence: Record<string, Evidence> };
const EvidenceContext = createContext<Ctx>({ open: () => {}, evidence: {} });

export function EvidenceProvider({ assessment, children }: { assessment: Assessment | null; children: ReactNode }) {
  const [state, setState] = useState<{ ids: string[]; title?: string } | null>(null);
  const evidence = useMemo(() => assessment?.evidence ?? {}, [assessment]);
  const value = useMemo(() => ({ open: (ids: string[], title?: string) => setState({ ids, title }), evidence }), [evidence]);
  const items = (state?.ids ?? []).map((id) => evidence[id] ?? ({ evidence_id: id, source_type: "knowledge", title: id, excerpt: "", reference_valid: null } as Evidence));
  return (
    <EvidenceContext.Provider value={value}>
      {children}
      <Sheet open={!!state} onOpenChange={(o) => !o && setState(null)}>
        <SheetContent side="right" className="w-full sm:max-w-xl">
          <SheetHeader>
            <SheetTitle>Evidence</SheetTitle>
            <SheetDescription>{state?.title ?? "Sources behind this finding"} · {items.length} source(s)</SheetDescription>
          </SheetHeader>
          <ScrollArea className="h-[calc(100vh-7rem)] px-4 pb-6">
            <div className="space-y-3">
              {items.map((e) => (
                <EvidenceCard key={e.evidence_id} e={e} />
              ))}
            </div>
          </ScrollArea>
        </SheetContent>
      </Sheet>
    </EvidenceContext.Provider>
  );
}

export const useEvidence = () => useContext(EvidenceContext);

function EvidenceCard({ e }: { e: Evidence }) {
  const meta = SOURCE_META[e.source_type] ?? SOURCE_META.knowledge;
  const Icon = meta.icon;
  const deprecated = (e.status ?? "").toLowerCase() === "deprecated";
  return (
    <div className={cn("rounded-lg border bg-card p-3 text-sm", deprecated && "border-orange-300 bg-orange-50/40")}>
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 font-medium">
          <Icon className="size-4 text-muted-foreground" />
          <span>{e.title || meta.label}</span>
        </div>
        {e.reference_valid === true && (
          <span className="flex items-center gap-1 text-[11px] text-emerald-700">
            <ShieldCheck className="size-3.5" /> reference valid
          </span>
        )}
        {e.reference_valid === false && (
          <span className="flex items-center gap-1 text-[11px] text-red-700">
            <ShieldAlert className="size-3.5" /> reference invalid
          </span>
        )}
      </div>
      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-muted-foreground">
        <span>{meta.label}</span>
        {e.source_path && <span className="font-mono">{e.source_path}</span>}
        {e.location && <span className="font-mono">{e.location}</span>}
        {e.version && <span>v{e.version}</span>}
        {e.status && <span className={cn(deprecated && "font-medium text-orange-700")}>{e.status}</span>}
        {e.tool && <span>via {e.tool}</span>}
      </div>
      {e.excerpt && <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-muted/70 p-2 font-mono text-[11.5px] leading-5">{e.excerpt}</pre>}
      <div className="mt-1.5 font-mono text-[10.5px] text-muted-foreground break-all">{e.evidence_id}</div>
    </div>
  );
}

export function EvidenceButton({ ids, title, className }: { ids: string[]; title?: string; className?: string }) {
  const { open } = useEvidence();
  if (!ids?.length) return <span className="text-[11px] text-muted-foreground">no evidence</span>;
  return (
    <button
      type="button"
      onClick={() => open(ids, title)}
      className={cn("inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[11px] text-muted-foreground hover:bg-muted hover:text-foreground", className)}
    >
      <BookOpen className="size-3" />
      {ids.length} source{ids.length === 1 ? "" : "s"}
    </button>
  );
}
