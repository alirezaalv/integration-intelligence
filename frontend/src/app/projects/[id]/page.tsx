import { Suspense } from "react";
import { Workspace } from "@/components/workspace/workspace";

export default function ProjectPage({ params }: PageProps<"/projects/[id]">) {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted-foreground">Loading…</div>}>
      {params.then(({ id }) => (
        <Workspace projectId={id} />
      ))}
    </Suspense>
  );
}
