"use client";

import { useEffect, useId, useState } from "react";

let initialised = false;

export function MermaidDiagram({ source, className }: { source: string; className?: string }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const [svg, setSvg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const mermaid = (await import("mermaid")).default;
        if (!initialised) {
          // strict: no HTML labels, no click handlers, sanitised output — diagram text originates from untrusted documents.
          mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral", fontFamily: "inherit", flowchart: { htmlLabels: false } });
          initialised = true;
        }
        await mermaid.parse(source);
        const { svg } = await mermaid.render(`m${id}${Math.random().toString(36).slice(2, 7)}`, source);
        if (!cancelled) {
          setSvg(svg);
          setError(null);
        }
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [source, id]);

  if (error)
    return (
      <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-xs">
        <div className="font-medium text-amber-800">Diagram could not be rendered; showing source.</div>
        <div className="mt-1 text-amber-700">{error.slice(0, 200)}</div>
        <pre className="mt-2 overflow-auto whitespace-pre font-mono text-[11px]">{source}</pre>
      </div>
    );
  if (!svg) return <div className="h-48 animate-pulse rounded-md bg-muted" />;
  // The SVG comes from mermaid with securityLevel "strict" (DOMPurify-sanitised).
  return <div className={`mermaid-host overflow-x-auto ${className ?? ""}`} dangerouslySetInnerHTML={{ __html: svg }} />;
}
