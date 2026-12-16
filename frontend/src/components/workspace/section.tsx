import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Section({ title, description, action, children, className }: { title: string; description?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("rounded-xl border bg-card", className)}>
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2 border-b px-4 py-2.5">
        <div>
          <h3 className="text-sm font-semibold">{title}</h3>
          {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
        </div>
        {action}
      </div>
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>;
}

/** Collapsed block for secondary detail; keeps each tab short by default. */
export function More({ title, children, className }: { title: string; children: ReactNode; className?: string }) {
  return (
    <details className={cn("group rounded-xl border bg-card", className)}>
      <summary className="cursor-pointer list-none px-4 py-2.5 text-sm text-muted-foreground hover:text-foreground">
        <span className="mr-1.5 inline-block transition group-open:rotate-90">›</span>
        {title}
      </summary>
      <div className="space-y-4 border-t p-4">{children}</div>
    </details>
  );
}
