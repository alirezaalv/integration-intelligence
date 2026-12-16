import type { ReviewRecord } from "./types";

// Must match backend/app/analysis/builder.py::requirement_key
export const requirementKey = (text: string) =>
  "req:" +
  text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80);

export function latestReviews(reviews: ReviewRecord[] | undefined): Record<string, ReviewRecord> {
  const out: Record<string, ReviewRecord> = {};
  for (const r of [...(reviews ?? [])].sort((a, b) => a.created_at.localeCompare(b.created_at))) out[r.finding_key] = r;
  return out;
}

/** Reviews recorded after the run started have not been applied to its assessment yet. */
export const isPending = (r: ReviewRecord | undefined, runStartedAt: string | undefined) => !!r && !!runStartedAt && r.created_at > runStartedAt;
