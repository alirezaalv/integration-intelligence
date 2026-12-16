"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileText, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const clarSchema = z.object({
  text: z.string().trim().min(20, "Paste the vendor's answer (at least a sentence)").max(50000),
  source: z.string().trim().min(2, "Who provided this answer?").max(120),
  provenance: z.string().trim().min(3, "Where did it come from (email, call notes, portal)?").max(500),
});
type ClarValues = z.infer<typeof clarSchema>;

export function ClarificationDialog({ projectId, open, onOpenChange, hasSample }: { projectId: string; open: boolean; onOpenChange: (o: boolean) => void; hasSample: boolean }) {
  const qc = useQueryClient();
  const form = useForm<ClarValues>({ resolver: zodResolver(clarSchema), defaultValues: { text: "", source: "", provenance: "" } });
  const [loadingSample, setLoadingSample] = useState(false);
  const submit = useMutation({
    mutationFn: (v: ClarValues) => api.addClarification(projectId, v),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["project", projectId] });
      toast.success("Clarification submitted for review. Approve it before it is used as evidence.");
      form.reset();
      onOpenChange(false);
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const loadSample = async () => {
    setLoadingSample(true);
    try {
      const s = await api.sampleClarification(projectId);
      form.setValue("text", s.text, { shouldValidate: true });
      form.setValue("source", s.source, { shouldValidate: true });
      form.setValue("provenance", s.provenance, { shouldValidate: true });
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setLoadingSample(false);
    }
  };
  const errors = form.formState.errors;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Add vendor clarification</DialogTitle>
          <DialogDescription>
            Record answers the vendor gave outside its published documentation. Clarifications are evidence only after you approve them, and are labelled as clarifications in
            every finding that uses them.
          </DialogDescription>
        </DialogHeader>
        <form id="clar-form" onSubmit={form.handleSubmit((v) => submit.mutate(v))} className="space-y-3">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <Label htmlFor="clar-text">Vendor answer</Label>
              {hasSample && (
                <Button type="button" variant="ghost" size="xs" onClick={loadSample} disabled={loadingSample}>
                  {loadingSample ? <Loader2 className="animate-spin" /> : <FileText />} Load the demo vendor&apos;s sample response
                </Button>
              )}
            </div>
            <Textarea id="clar-text" {...form.register("text")} className="min-h-48 font-mono text-xs" placeholder="Paste the vendor's written answer…" />
            {errors.text && <p className="text-xs text-destructive">{errors.text.message}</p>}
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="clar-source">Provided by</Label>
              <Input id="clar-source" {...form.register("source")} placeholder="e.g. Vendor partner engineering" />
              {errors.source && <p className="text-xs text-destructive">{errors.source.message}</p>}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="clar-prov">Provenance</Label>
              <Input id="clar-prov" {...form.register("provenance")} placeholder="e.g. Email thread, 14 Dec" />
              {errors.provenance && <p className="text-xs text-destructive">{errors.provenance.message}</p>}
            </div>
          </div>
        </form>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" form="clar-form" disabled={submit.isPending}>
            {submit.isPending && <Loader2 className="animate-spin" />} Submit for review
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const reqSchema = z.object({ text: z.string().trim().min(5, "Describe the requirement").max(300), priority: z.enum(["must", "should", "could"]) });
type ReqValues = z.infer<typeof reqSchema>;

export function RequirementDialog({
  projectId,
  runId,
  open,
  onOpenChange,
  initial,
}: {
  projectId: string;
  runId?: string;
  open: boolean;
  onOpenChange: (o: boolean) => void;
  initial?: { key: string; text: string; priority: "must" | "should" | "could" } | null;
}) {
  const qc = useQueryClient();
  const form = useForm<ReqValues>({ resolver: zodResolver(reqSchema), values: { text: initial?.text ?? "", priority: initial?.priority ?? "must" } });
  const save = useMutation({
    mutationFn: (v: ReqValues) =>
      api.addReview(projectId, {
        finding_key: initial?.key ?? `req:user-${Date.now()}`,
        finding_type: "requirement",
        action: initial ? "edit" : "add",
        value: v,
        run_id: runId,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["reviews", projectId] });
      toast.success("Requirement saved. Reanalyze to re-run the investigation with it.");
      onOpenChange(false);
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{initial ? "Edit requirement" : "Add requirement"}</DialogTitle>
          <DialogDescription>Requirement changes are applied on the next analysis run.</DialogDescription>
        </DialogHeader>
        <form id="req-form" onSubmit={form.handleSubmit((v) => save.mutate(v))} className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="req-text">Requirement</Label>
            <Textarea id="req-text" {...form.register("text")} />
            {form.formState.errors.text && <p className="text-xs text-destructive">{form.formState.errors.text.message}</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="req-priority">Priority</Label>
            <select id="req-priority" {...form.register("priority")} className="h-8 w-full rounded-lg border bg-background px-2 text-sm">
              <option value="must">Must</option>
              <option value="should">Should</option>
              <option value="could">Could</option>
            </select>
          </div>
        </form>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" form="req-form" disabled={save.isPending}>
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function PromptDialog({ projectId, prompt, open, onOpenChange, onSaved }: { projectId: string; prompt: string; open: boolean; onOpenChange: (o: boolean) => void; onSaved: () => void }) {
  const form = useForm<{ prompt: string }>({
    resolver: zodResolver(z.object({ prompt: z.string().trim().min(10, "At least one sentence").max(8000) })),
    values: { prompt },
  });
  const save = useMutation({
    mutationFn: (v: { prompt: string }) => api.updatePrompt(projectId, v.prompt),
    onSuccess: () => {
      onOpenChange(false);
      onSaved();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Edit request and reanalyze</DialogTitle>
          <DialogDescription>The agent re-extracts requirements from the new description. Reviewed decisions are preserved.</DialogDescription>
        </DialogHeader>
        <form id="prompt-form" onSubmit={form.handleSubmit((v) => save.mutate(v))}>
          <Textarea {...form.register("prompt")} className="min-h-40" aria-label="Integration request" />
          {form.formState.errors.prompt && <p className="mt-1 text-xs text-destructive">{form.formState.errors.prompt.message}</p>}
        </form>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" form="prompt-form" disabled={save.isPending}>
            Save and reanalyze
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
