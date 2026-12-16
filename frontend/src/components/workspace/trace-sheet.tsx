"use client";

import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { ScrollArea } from "@/components/ui/scroll-area";
import type { RunDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

export function TraceSheet({ run, open, onOpenChange }: { run: RunDetail; open: boolean; onOpenChange: (o: boolean) => void }) {
  const t = run.trace;
  const calls = t.tool_calls ?? [];
  const ctx = (t.context_stats ?? {}) as { categories?: Record<string, { items: number; kept: number; tokens: number }>; total_tokens?: number; budget_tokens?: number };
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="w-full sm:max-w-3xl">
        <SheetHeader>
          <SheetTitle>Execution trace</SheetTitle>
          <SheetDescription>
            Observable decisions and tool calls for run {run.id}. Internal reasoning is not recorded; each step shows its inputs and outputs.
          </SheetDescription>
        </SheetHeader>
        <ScrollArea className="h-[calc(100vh-7rem)] px-4 pb-8">
          <div className="space-y-5 text-sm">
            <section>
              <h4 className="mb-1 font-semibold">Intent</h4>
              <p className="text-xs">
                {t.intent_info?.intent} — {t.intent_info?.explanation}
              </p>
            </section>
            <section>
              <h4 className="mb-1 font-semibold">Skills selected</h4>
              <ul className="space-y-1 text-xs">
                {(t.selected_skills ?? []).map((s) => (
                  <li key={s.name}>
                    <span className="font-mono font-medium">{s.name}</span> — {s.reason}
                    <div className="text-muted-foreground">allowed tools: {s.allowed_tools.join(", ")}</div>
                  </li>
                ))}
              </ul>
            </section>
            <section>
              <h4 className="mb-1 font-semibold">MCP tools discovered</h4>
              <ul className="grid gap-1 text-xs sm:grid-cols-2">
                {(t.available_tools ?? []).map((x) => (
                  <li key={x.name} className="rounded border p-1.5">
                    <span className="font-mono font-medium">{x.name}</span> {x.read_only && <span className="text-[10px] text-emerald-700">read-only</span>}
                    <div className="line-clamp-2 text-muted-foreground">{x.description}</div>
                  </li>
                ))}
              </ul>
            </section>
            <section>
              <h4 className="mb-1 font-semibold">
                Tool calls ({t.tool_call_count ?? calls.length}) · iterations {t.iteration_count}
              </h4>
              <table className="w-full text-xs">
                <thead className="text-left text-muted-foreground">
                  <tr>
                    <th className="py-1 font-normal">#</th>
                    <th className="font-normal">Tool</th>
                    <th className="font-normal">Phase / skill</th>
                    <th className="font-normal">Status</th>
                    <th className="text-right font-normal">ms</th>
                  </tr>
                </thead>
                <tbody>
                  {calls.map((c, i) => (
                    <tr key={c.call_id + i} className="border-t align-top">
                      <td className="py-1 pr-1 text-muted-foreground">{c.iteration ?? ""}</td>
                      <td className="pr-2">
                        <div className="font-mono font-medium">{c.tool}</div>
                        <div className="text-muted-foreground">{c.reason}</div>
                        <details>
                          <summary className="cursor-pointer text-[11px] text-primary">arguments & result</summary>
                          <pre className="mt-1 max-h-48 overflow-auto rounded bg-muted p-1.5 font-mono text-[10.5px]">{JSON.stringify(c.args, null, 1)}</pre>
                          {c.result_summary && <pre className="mt-1 max-h-48 overflow-auto rounded bg-muted p-1.5 font-mono text-[10.5px]">{JSON.stringify(c.result_summary, null, 1)}</pre>}
                        </details>
                      </td>
                      <td className="pr-2">
                        {c.phase}
                        <div className="text-muted-foreground">{c.skill}</div>
                      </td>
                      <td className={cn(c.status === "failed" && "text-red-700", c.status === "skipped" && "text-muted-foreground")}>
                        {c.status}
                        {c.error && <div className="text-[10.5px]">{c.error}</div>}
                      </td>
                      <td className="text-right tabular-nums">{c.duration_ms ?? ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
            <section>
              <h4 className="mb-1 font-semibold">Context assembly</h4>
              <p className="text-xs text-muted-foreground">
                {ctx.total_tokens} of {ctx.budget_tokens} estimated tokens used across categories.
              </p>
              <table className="mt-1 w-full text-xs">
                <tbody>
                  {Object.entries(ctx.categories ?? {}).map(([k, v]) => (
                    <tr key={k} className="border-t">
                      <td className="py-0.5">{k.replace(/_/g, " ")}</td>
                      <td className="text-right tabular-nums">
                        {v.kept}/{v.items} items · {v.tokens} tokens
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
            <section>
              <h4 className="mb-1 font-semibold">Retrieved knowledge</h4>
              <ul className="space-y-0.5 text-xs">
                {(t.retrieved_documents ?? []).map((d) => (
                  <li key={d.evidence_id} className={d.deprecated ? "text-orange-700" : ""}>
                    <span className="font-mono">{d.evidence_id}</span> {d.title} {d.deprecated && "(deprecated — superseded)"}
                  </li>
                ))}
              </ul>
            </section>
            {(t.unresolved_items?.length ?? 0) > 0 && (
              <section>
                <h4 className="mb-1 font-semibold">Unresolved</h4>
                <ul className="list-disc pl-4 text-xs">
                  {t.unresolved_items!.map((u) => (
                    <li key={u}>{u}</li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </ScrollArea>
      </SheetContent>
    </Sheet>
  );
}
