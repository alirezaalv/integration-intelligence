"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CreditCard, FileUp, Loader2, Paperclip, Trash2, Users, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ReadinessBadge } from "./badges";
import { cn } from "@/lib/utils";

const ACCEPT = ".yaml,.yml,.json,.md,.markdown,.txt,.pdf";
const MAX_BYTES = 5 * 1024 * 1024;

const schema = z
  .object({ prompt: z.string().max(8000, "Keep the description under 8000 characters"), files: z.array(z.instanceof(File)) })
  .refine((v) => v.prompt.trim().length >= 10 || v.files.length > 0, { message: "Describe the integration in a sentence or attach documents", path: ["prompt"] })
  .refine((v) => v.files.every((f) => f.size <= MAX_BYTES), { message: "Each file must be 5 MB or smaller", path: ["files"] });
type FormValues = z.infer<typeof schema>;

const SCENARIO_ICON: Record<string, typeof CreditCard> = { payments: CreditCard, crm: Users };

export function NewAnalysis() {
  const router = useRouter();
  const qc = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const form = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { prompt: "", files: [] } });
  const files = useWatch({ control: form.control, name: "files" });

  const scenarios = useQuery({ queryKey: ["scenarios"], queryFn: api.scenarios });
  const projects = useQuery({ queryKey: ["projects"], queryFn: api.projects });

  const create = useMutation({
    mutationFn: async (v: FormValues) => {
      const fd = new FormData();
      fd.append("prompt", v.prompt);
      v.files.forEach((f) => fd.append("files", f));
      return api.createProject(fd);
    },
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      router.push(`/projects/${res.project.id}`);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const demo = useMutation({
    mutationFn: api.startDemo,
    onSuccess: (res) => router.push(`/projects/${res.project.id}`),
    onError: (e: Error) => toast.error(e.message),
  });

  const remove = useMutation({
    mutationFn: api.deleteProject,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });

  const addFiles = (list: FileList | null) => {
    if (!list) return;
    form.setValue("files", [...files, ...Array.from(list)], { shouldValidate: true });
  };

  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-10">
      <div className="mb-8 text-center">
        <h1 className="text-3xl font-semibold tracking-tight">What would you like to integrate?</h1>
        <p className="mx-auto mt-2 max-w-2xl text-muted-foreground">
          Describe what you need and attach the vendor&apos;s API docs. The agent checks them against your platform and gives you a report
          where every finding links to its source.
        </p>
      </div>

      <form onSubmit={form.handleSubmit((v) => create.mutate(v))}>
        <Card
          className={cn("transition-colors", dragging && "ring-2 ring-primary")}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            addFiles(e.dataTransfer.files);
          }}
        >
          <CardContent className="space-y-3">
            <Textarea
              {...form.register("prompt")}
              aria-label="Integration description"
              placeholder="e.g. We want to integrate a new payment provider. Customers should be able to initiate transfers, track their status and cancel pending transfers…"
              className="min-h-32 resize-y border-0 px-1 text-base shadow-none focus-visible:ring-0"
              onKeyDown={(e) => {
                // Cmd/Ctrl + Enter starts the analysis.
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
            />
            {files.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {files.map((f, i) => (
                  <span key={`${f.name}-${i}`} className="flex items-center gap-1.5 rounded-md border bg-muted/50 px-2 py-1 text-xs">
                    <Paperclip className="size-3" />
                    {f.name}
                    <span className="text-muted-foreground">{Math.ceil(f.size / 1024)} KB</span>
                    <button
                      type="button"
                      aria-label={`Remove ${f.name}`}
                      onClick={() => form.setValue("files", files.filter((_, j) => j !== i), { shouldValidate: true })}
                      className="text-muted-foreground hover:text-foreground"
                    >
                      <X className="size-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}
            {(form.formState.errors.prompt || form.formState.errors.files) && (
              <p className="text-sm text-destructive">{form.formState.errors.prompt?.message ?? form.formState.errors.files?.message}</p>
            )}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
              <div className="flex min-w-0 items-center gap-2">
                <input ref={fileInput} type="file" multiple accept={ACCEPT} className="hidden" data-testid="file-input" onChange={(e) => addFiles(e.target.files)} />
                <Button type="button" variant="outline" size="sm" onClick={() => fileInput.current?.click()}>
                  <FileUp /> Attach documents
                </Button>
                <span className="hidden text-xs text-muted-foreground sm:inline">OpenAPI (YAML/JSON), Markdown, text or PDF · max 5 MB each · drop files here</span>
              </div>
              <Button type="submit" disabled={create.isPending}>
                {create.isPending ? <Loader2 className="animate-spin" /> : <ArrowRight />} Analyze
              </Button>
            </div>
          </CardContent>
        </Card>
      </form>

      <div className="mt-10">
        <h2 className="mb-3 text-sm font-medium text-muted-foreground">Or try a demo (all data is made up)</h2>
        <div className="grid gap-3 md:grid-cols-2">
          {(scenarios.data ?? []).map((s) => {
            const Icon = SCENARIO_ICON[s.key] ?? CreditCard;
            return (
              <button
                key={s.key}
                type="button"
                disabled={demo.isPending}
                onClick={() => demo.mutate(s.key)}
                className="group rounded-xl border bg-card p-4 text-left transition hover:border-primary/50 hover:shadow-sm disabled:opacity-60"
              >
                <div className="flex items-center gap-2 font-medium">
                  <Icon className="size-4 text-primary" /> {s.name}
                  {demo.isPending && demo.variables === s.key && <Loader2 className="size-4 animate-spin" />}
                  <ArrowRight className="ml-auto size-4 opacity-0 transition group-hover:opacity-100" />
                </div>
                <p className="mt-1.5 line-clamp-3 text-sm text-muted-foreground">{s.prompt}</p>
              </button>
            );
          })}
          {scenarios.isError && <p className="text-sm text-destructive">{(scenarios.error as Error).message}</p>}
        </div>
      </div>

      {(projects.data?.length ?? 0) > 0 && (
        <Card className="mt-10">
          <CardHeader>
            <CardTitle>Recent analyses</CardTitle>
            <CardDescription>Saved on this machine.</CardDescription>
          </CardHeader>
          <CardContent className="divide-y p-0">
            {projects.data!.map((p) => (
              <div key={p.id} className="flex items-center gap-3 px-4 py-2.5 text-sm hover:bg-muted/40">
                <Link href={`/projects/${p.id}`} className="min-w-0 flex-1">
                  <div className="truncate font-medium">{p.name}</div>
                  <div className="text-xs text-muted-foreground">
                    {p.last_run && p.last_run.status !== "completed" && `${p.last_run.status} · `}
                    {p.last_run?.coverage != null && `${Math.round(p.last_run.coverage * 100)}% coverage · `}
                    {new Date(p.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
                  </div>
                </Link>
                {p.last_run && <ReadinessBadge value={p.last_run.readiness} />}
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Delete ${p.name}`}
                  onClick={() => {
                    if (confirm(`Delete "${p.name}" and its runs, uploads and reviews? This cannot be undone.`)) remove.mutate(p.id);
                  }}
                >
                  <Trash2 />
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
