import type {
  Artifact,
  Clarification,
  DocumentInfo,
  EmbeddingProbe,
  EvalReport,
  IndexStats,
  KbDocument,
  KbSearchResponse,
  Project,
  ReviewRecord,
  RunDetail,
  RunEvent,
  RunSummary,
  SettingsResponse,
} from "./types";

// Only the backend URL is exposed to the browser. No credentials or API keys live in the frontend.
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError(0, `Cannot reach the backend at ${API_URL}. Is it running (make dev)?`);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  const type = res.headers.get("content-type") || "";
  return (type.includes("application/json") ? res.json() : res.text()) as Promise<T>;
}

const json = (body: unknown): RequestInit => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  settings: () => request<SettingsResponse>("/api/settings"),
  scenarios: () => request<{ key: string; name: string; prompt: string }[]>("/api/demo/scenarios"),
  startDemo: (scenario: string) => request<{ project: Project; run: RunSummary }>(`/api/demo/${scenario}`, { method: "POST" }),
  projects: () => request<Project[]>("/api/projects"),
  project: (id: string) => request<Project>(`/api/projects/${id}`),
  deleteProject: (id: string) => request<{ deleted: string }>(`/api/projects/${id}`, { method: "DELETE" }),
  createProject: (form: FormData) =>
    request<{ project: Project; run: RunSummary | null; errors: { filename: string; error: string }[] }>("/api/projects", { method: "POST", body: form }),
  uploadDocument: (projectId: string, file: File, replaces?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (replaces) form.append("replaces", replaces);
    return request<DocumentInfo>(`/api/projects/${projectId}/documents`, { method: "POST", body: form });
  },
  removeDocument: (projectId: string, docId: string) => request(`/api/projects/${projectId}/documents/${docId}`, { method: "DELETE" }),
  documentContent: (projectId: string, docId: string) => request<string>(`/api/projects/${projectId}/documents/${docId}/content`),
  updatePrompt: (projectId: string, prompt: string) =>
    request<Project>(`/api/projects/${projectId}/prompt`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt }) }),
  startRun: (projectId: string, body: { prompt?: string; force?: boolean } = {}) =>
    request<{ run: RunSummary; created: boolean }>(`/api/projects/${projectId}/runs`, json(body)),
  run: (runId: string) => request<RunDetail>(`/api/runs/${runId}`),
  runEvents: (runId: string) => request<RunEvent[]>(`/api/runs/${runId}/events/list`),
  reviews: (projectId: string) => request<ReviewRecord[]>(`/api/projects/${projectId}/reviews`),
  addReview: (projectId: string, body: { finding_key: string; finding_type: string; action: string; value?: Record<string, unknown>; comment?: string; run_id?: string }) =>
    request<ReviewRecord>(`/api/projects/${projectId}/reviews`, json(body)),
  addClarification: (projectId: string, body: { text: string; source: string; provenance: string; related_finding?: string }) =>
    request<Clarification>(`/api/projects/${projectId}/clarifications`, json(body)),
  reviewClarification: (projectId: string, id: string, approve: boolean) =>
    request<Clarification>(`/api/projects/${projectId}/clarifications/${id}/review`, json({ approve })),
  sampleClarification: (projectId: string) =>
    request<{ text: string; source: string; provenance: string }>(`/api/projects/${projectId}/clarifications/sample`),
  artifactKinds: () => request<{ kind: string; title: string }[]>("/api/artifacts/kinds"),
  artifacts: (runId: string) => request<Artifact[]>(`/api/runs/${runId}/artifacts`),
  generateArtifact: (runId: string, kind: string) => request<Artifact>(`/api/runs/${runId}/artifacts/${kind}`, { method: "POST" }),
  saveArtifact: (id: string, content_md: string) =>
    request<Artifact>(`/api/artifacts/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content_md }) }),
  kbStatus: () => request<{ index: IndexStats; embeddings: EmbeddingProbe; requested_mode: string }>("/api/kb/status"),
  kbDocuments: () => request<KbDocument[]>("/api/kb/documents"),
  kbSearch: (body: { query: string; category?: string; top_k?: number; mode?: string }) => request<KbSearchResponse>("/api/kb/search", json(body)),
  kbReindex: (force = false) => request<{ indexed: number; unchanged: number; deleted: number }>(`/api/kb/reindex?force=${force}`, { method: "POST" }),
  evals: () => request<{ id: string; mode: string; created_at: string; summary: Record<string, unknown>; report: string }[]>("/api/evals"),
  evalReport: (name: string) => request<EvalReport>(`/api/evals/${encodeURIComponent(name)}`),
};

export const exportUrl = {
  assessment: (runId: string, format: "json" | "md") => `${API_URL}/api/runs/${runId}/export?format=${format}`,
  artifact: (id: string, format: "md" | "json" | "csv") => `${API_URL}/api/artifacts/${id}/export?format=${format}`,
  events: (runId: string) => `${API_URL}/api/runs/${runId}/events`,
};
