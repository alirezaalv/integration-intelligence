"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, RefreshCw, Search } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

const CATEGORIES = ["", "architecture", "decisions", "standards", "authentication", "previous-integrations", "incident-reports"];

export function KnowledgeBase() {
  const qc = useQueryClient();
  const status = useQuery({ queryKey: ["kb-status"], queryFn: api.kbStatus });
  const docs = useQuery({ queryKey: ["kb-docs"], queryFn: api.kbDocuments });
  const [query, setQuery] = useState("idempotency key retention for transfer requests");
  const [category, setCategory] = useState("");
  const [mode, setMode] = useState<"hybrid" | "lexical">("hybrid");
  const search = useMutation({ mutationFn: () => api.kbSearch({ query, category: category || undefined, top_k: 8, mode }), onError: (e: Error) => toast.error(e.message) });
  const reindex = useMutation({
    mutationFn: () => api.kbReindex(false),
    onSuccess: (r) => {
      toast.success(`Re-indexed ${r.indexed ?? 0} changed file(s); ${r.unchanged ?? 0} unchanged${r.deleted ? `, ${r.deleted} removed` : ""}.`);
      qc.invalidateQueries({ queryKey: ["kb-status"] });
      qc.invalidateQueries({ queryKey: ["kb-docs"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const idx = status.data?.index ?? {};
  const emb = status.data?.embeddings;
  const res = search.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className={cn("text-sm", emb && !emb.available ? "text-amber-700" : "text-muted-foreground")}>
          {idx.documents ?? "—"} documents, all made up for the demo · search:{" "}
          {emb ? (emb.available ? "keyword + meaning" : `keyword only (meaning search unavailable: ${emb.reason})`) : "checking…"}
        </p>
        <Button variant="outline" onClick={() => reindex.mutate()} disabled={reindex.isPending}>
          {reindex.isPending ? <Loader2 className="animate-spin" /> : <RefreshCw />} Re-index changed files
        </Button>
      </div>

      <div className="rounded-xl border bg-card">
        <div className="border-b px-4 py-2.5">
          <h2 className="text-sm font-semibold">Try a search</h2>
          <p className="text-xs text-muted-foreground">Runs the same search the agent uses, and shows how each result ranked by keyword and by meaning.</p>
        </div>
        <form
          className="flex flex-wrap gap-2 p-4"
          onSubmit={(e) => {
            e.preventDefault();
            search.mutate();
          }}
        >
          <Input value={query} onChange={(e) => setQuery(e.target.value)} className="min-w-60 flex-1" aria-label="Search query" />
          <select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)} className="h-8 rounded-lg border bg-background px-2 text-sm">
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c || "All categories"}
              </option>
            ))}
          </select>
          <select aria-label="Mode" value={mode} onChange={(e) => setMode(e.target.value as "hybrid" | "lexical")} className="h-8 rounded-lg border bg-background px-2 text-sm">
            <option value="hybrid">Hybrid</option>
            <option value="lexical">Keyword only</option>
          </select>
          <Button type="submit" disabled={search.isPending || query.trim().length < 2}>
            {search.isPending ? <Loader2 className="animate-spin" /> : <Search />} Search
          </Button>
        </form>
        {res && (
          <div className="space-y-2 px-4 pb-4">
            <p className="text-xs text-muted-foreground">
              Search used: <b>{res.retrieval_mode === "hybrid" ? "hybrid" : "keyword only"}</b>
              {res.fallback_reason && <span className="text-amber-700"> ({res.fallback_reason})</span>} · {res.lexical_candidates} keyword and {res.vector_candidates} meaning
              matches
            </p>
            {res.results.map((r) => (
              <div key={r.evidence_id} className={cn("rounded-lg border p-3 text-sm", r.deprecated && "border-orange-300 bg-orange-50/40")}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs text-muted-foreground">#{r.rank}</span>
                  <span className="font-medium">{r.title}</span>
                  <span className="text-xs text-muted-foreground">{sectionOnly(r.section, r.title)}</span>
                  <span className="ml-auto font-mono text-[11px] text-muted-foreground">
                    {r.scores.lexical_rank ? `keyword #${r.scores.lexical_rank}` : "no keyword match"}
                    {r.scores.vector_rank ? ` · meaning #${r.scores.vector_rank}` : ""}
                  </span>
                </div>
                <div className="mt-0.5 text-[11px] text-muted-foreground" title={r.source_path}>
                  {r.document_id} · {r.category} · {r.status} · lines {r.line_start}–{r.line_end}
                </div>
                <p className="mt-1.5 line-clamp-4 whitespace-pre-wrap text-xs">{r.excerpt}</p>
              </div>
            ))}
            {res.superseded_matches?.length > 0 && (
              <div className="rounded-lg border border-dashed border-orange-300 p-3 text-xs">
                <div className="font-medium text-orange-800">Down-ranked deprecated matches</div>
                {res.superseded_matches.map((r) => (
                  <div key={r.evidence_id} className="mt-1">
                    {r.document_id} · {r.title} — superseded by {r.superseded_by}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="rounded-xl border bg-card">
        <div className="border-b px-4 py-2.5 text-sm font-semibold">Documents ({docs.data?.length ?? 0})</div>
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-muted-foreground">
            <tr>
              <th className="px-4 py-2 font-normal">ID</th>
              <th className="font-normal">Title</th>
              <th className="hidden font-normal sm:table-cell">Category</th>
              <th className="hidden font-normal sm:table-cell">Version</th>
              <th className="pr-4 font-normal">Status</th>
            </tr>
          </thead>
          <tbody>
            {(docs.data ?? []).map((d) => (
              <tr key={d.doc_id} className="border-t">
                <td className="whitespace-nowrap px-4 py-1.5 font-mono text-xs">{d.doc_id}</td>
                <td>{d.title}</td>
                <td className="hidden text-xs sm:table-cell">{d.category}</td>
                <td className="hidden text-xs sm:table-cell">{d.version}</td>
                <td className={cn("pr-4 text-xs", d.status === "deprecated" && "font-medium text-orange-700")}>
                  {d.status}
                  {d.superseded_by && ` → ${d.superseded_by}`}
                  {!d.embedded && <span className="text-amber-700"> · keyword only</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {docs.data?.length === 0 && <p className="p-4 text-sm text-muted-foreground">Index is empty. Run make ingest.</p>}
      </div>
    </div>
  );
}

/** "Doc title > Root causes" → "Root causes": the title is already shown next to it. */
function sectionOnly(section?: string, title?: string) {
  if (!section) return "";
  return title && section.startsWith(title) ? section.slice(title.length).replace(/^\s*>\s*/, "") : section;
}
