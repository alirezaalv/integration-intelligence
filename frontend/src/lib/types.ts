// Mirrors backend/app/schemas.py and the API serialisers in backend/app/api.py.

export type Classification =
  | "SUPPORTED"
  | "PARTIALLY_SUPPORTED"
  | "NOT_DOCUMENTED"
  | "EXPLICITLY_UNSUPPORTED"
  | "UNKNOWN"
  | "CONFLICTING_EVIDENCE";
export type ComponentAction = "REUSE" | "EXTEND" | "BUILD" | "REPLACE" | "INVESTIGATE";
export type Priority = "must" | "should" | "could";
export type Severity = "high" | "medium" | "low";

export interface Evidence {
  evidence_id: string;
  source_type: "vendor_openapi" | "vendor_doc" | "vendor_clarification" | "code" | "knowledge" | "catalog" | "requirement";
  title: string;
  source_path?: string | null;
  location?: string | null;
  excerpt: string;
  version?: string | null;
  status?: string | null;
  tool?: string | null;
  call_id?: string | null;
  reference_valid?: boolean | null;
}

export interface Verification {
  reference_validity: string;
  semantic_support: string;
  support_score?: number | null;
  issues: string[];
}

export interface HumanReview {
  action: string;
  comment: string;
  value?: Record<string, unknown> | null;
  reviewed_at?: string | null;
  superseded_ai_value?: unknown;
}

export interface Requirement {
  id: string;
  text: string;
  priority: Priority;
  concepts: string[];
  objects: string[];
  source: string;
  evidence_ids: string[];
  edited: boolean;
  extracted_by: "rules" | "llm" | "user";
}

export interface CapabilityMapping {
  requirement_id: string;
  requirement: string;
  priority: Priority;
  classification: Classification;
  existing_capability: string;
  vendor_capability: string;
  endpoints: string[];
  code_refs: string[];
  knowledge_refs: string[];
  evidence_ids: string[];
  missing_information: string[];
  recommended_action: string;
  rationale: string;
  concept_results: Record<string, string>;
  verification: Verification;
  review?: HumanReview | null;
  ai_classification?: Classification | null;
}

export interface ComponentDecision {
  key: string;
  name: string;
  existing: boolean;
  current_responsibility: string;
  action: ComponentAction;
  required_changes: string[];
  dependencies: string[];
  evidence_ids: string[];
  open_questions: string[];
  rationale: string;
  proposal: boolean;
  verification: Verification;
  review?: HumanReview | null;
  ai_action?: ComponentAction | null;
}

export interface Gap {
  id: string;
  topic: string;
  title: string;
  detail: string;
  severity: Severity;
  related_requirements: string[];
  evidence_ids: string[];
  knowledge_refs: string[];
  resolved: boolean;
  resolved_by: string[];
}

export interface Risk {
  id: string;
  title: string;
  description: string;
  severity: Severity;
  category: string;
  mitigation: string;
  related_requirements: string[];
  evidence_ids: string[];
  status: "open" | "resolved";
  source: string;
  review?: HumanReview | null;
}

export interface VendorQuestion {
  id: string;
  topic: string;
  question: string;
  priority: "P1" | "P2" | "P3";
  rationale: string;
  related_requirements: string[];
  evidence_ids: string[];
  status: "open" | "answered";
}

export interface Conflict {
  id: string;
  topic: string;
  description: string;
  sources: { evidence_id: string; document_id: string; title?: string; status?: string; version?: string; statement?: string }[];
  resolution: string;
  needs_human_confirmation: boolean;
}

export interface Option {
  key: string;
  title: string;
  description: string;
  scope: string[];
  deferred: string[];
  tradeoffs: Record<string, string>;
  recommended: boolean;
}

export interface PlanPhase {
  phase: string;
  goal: string;
  items: string[];
  exit_criteria: string[];
  evidence_ids: string[];
}

export interface Coverage {
  score: number;
  numerator: number;
  denominator: number;
  formula: string;
  rows: { requirement_id: string; priority: Priority; weight: number; classification: Classification; value: number; contribution: number }[];
}

export interface Readiness {
  state: "Blocked" | "Needs clarification" | "Ready for engineering review";
  reasons: string[];
  rules_evaluated: { rule: string; triggered: boolean; outcome: string; detail: string }[];
  note: string;
}

export interface RunInfo {
  analysis_mode: "deterministic" | "ai";
  provider?: string | null;
  model?: string | null;
  retrieval_mode: string;
  retrieval_fallback_reason?: string | null;
  status: "complete" | "partial" | "clarification_needed";
  iterations: number;
  tool_calls: number;
  budget: Record<string, number>;
  unresolved_items: string[];
  token_usage: Record<string, number>;
  duration_ms?: number | null;
  selected_skills: string[];
}

export interface Assessment {
  schema_version: string;
  run: RunInfo;
  intent: string;
  intent_explanation: string;
  domain?: string | null;
  vendor_name?: string | null;
  executive_summary: string;
  summary_generated_by: "template" | "llm";
  recommended_approach: string;
  business_objectives: string[];
  requirements: Requirement[];
  constraints: { kind: string; text: string; value?: string | null; source: string }[];
  assumptions: string[];
  success_criteria: string[];
  vendor_capabilities: { key: string; kind: string; name: string; method?: string; path?: string; summary: string; source: string; evidence_ids: string[] }[];
  api_metadata: Record<string, unknown>;
  platform_capabilities: { service: string; domain?: string; description: string; capabilities: string[]; interfaces: string[]; lifecycle?: string | null; evidence_ids: string[] }[];
  capability_mapping: CapabilityMapping[];
  component_decisions: ComponentDecision[];
  architecture: { nodes: unknown[]; edges: unknown[]; assumptions: string[]; diagrams: Record<string, string> };
  dependencies: { component: string; depends_on: string[]; action: string }[];
  authentication: {
    methods: { name?: string; type?: string; flows?: string[] }[];
    scopes: string[];
    token_lifecycle: string;
    tenant_isolation: string;
    internal_support: string;
    gaps: string[];
    security_review_required: boolean;
    security_review_reasons: string[];
    evidence_ids: string[];
  };
  risks: Risk[];
  missing_information: Gap[];
  vendor_questions: VendorQuestion[];
  conflicts: Conflict[];
  implementation_options: Option[];
  tradeoff_dimensions: string[];
  implementation_plan: PlanPhase[];
  testing_strategy: { area: string; cases: string[] }[];
  rollout_strategy: string[];
  success_metrics: string[];
  coverage?: Coverage | null;
  readiness?: Readiness | null;
  next_actions: string[];
  clarification_questions: string[];
  evidence: Record<string, Evidence>;
  validation: Record<string, unknown> & {
    summary?: Record<string, number>;
    output_checks?: { ok: boolean; problems: string[]; unverified_findings: string[]; weakly_supported_findings: string[] };
    status_mapping?: { vendor_statuses: string[]; internal_statuses: string[]; direct_matches: Record<string, string>; needs_mapping: string[]; internal_type?: string } | null;
  };
}

export interface RunSummary {
  id: string;
  project_id: string;
  parent_run_id?: string | null;
  status: "queued" | "running" | "completed" | "partial" | "failed";
  analysis_mode: string;
  provider?: string | null;
  retrieval_mode?: string | null;
  started_at: string;
  finished_at?: string | null;
  error?: string | null;
  metrics?: Record<string, unknown> | null;
  coverage?: number | null;
  readiness?: string | null;
}

export interface PlannedCall {
  call_id: string;
  tool: string;
  args: Record<string, unknown>;
  phase: string;
  skill: string;
  reason: string;
  status: string;
  result_summary?: Record<string, unknown>;
  duration_ms?: number;
  error?: string | null;
  iteration?: number;
}

export interface RunDiff {
  coverage: { before: number | null; after: number | null };
  readiness: { before: string | null; after: string | null };
  classification_changes: { requirement_id: string; requirement: string; before: string | null; after: string | null; change: string; new_evidence?: string[] }[];
  gaps_resolved: { topic: string; title: string }[];
  gaps_new: { topic: string; title: string }[];
  questions_answered: { topic: string; question: string }[];
  questions_new: { topic: string; question: string }[];
  component_changes: { component: string; before: string | null; after: string | null }[];
  risks_resolved: string[];
  risks_new: string[];
  evidence_added: number;
}

export interface RunDetail extends RunSummary {
  assessment: Assessment | null;
  diff: RunDiff | null;
  trace: {
    intent_info?: { intent: string; supported: boolean; explanation: string } | null;
    selected_skills?: { name: string; reason: string; allowed_tools: string[] }[] | null;
    investigation_plan?: PlannedCall[] | null;
    tool_calls?: PlannedCall[] | null;
    available_tools?: { name: string; description: string; read_only: boolean }[] | null;
    context_stats?: Record<string, unknown> | null;
    retrieved_documents?: { evidence_id: string; document_id: string; title?: string; status?: string; deprecated?: boolean }[] | null;
    unresolved_items?: string[] | null;
    iteration_count?: number | null;
    tool_call_count?: number | null;
    validation?: Record<string, unknown> | null;
    business_requirements?: Requirement[] | null;
  };
}

export interface RunEvent {
  id: number;
  ts: string;
  node: string;
  tool?: string | null;
  call_id?: string | null;
  status: "started" | "completed" | "failed" | "skipped" | "info";
  label: string;
  duration_ms?: number | null;
  input_summary?: Record<string, unknown> | null;
  result_summary?: Record<string, unknown> | null;
  evidence_count: number;
  error?: string | null;
}

export interface DocumentInfo {
  id: string;
  filename: string;
  kind: "openapi" | "vendor_doc" | "requirements" | "vendor_clarification";
  size: number;
  status: "active" | "replaced" | "removed";
  source: string;
  version: number;
  sha256: string;
  created_at: string;
}

export interface Clarification {
  id: string;
  text: string;
  source: string;
  provenance: string;
  status: "pending" | "approved" | "rejected";
  document_id?: string | null;
  related_finding?: string | null;
  created_at: string;
  reviewed_at?: string | null;
}

export interface Project {
  id: string;
  name: string;
  prompt: string;
  scenario?: string | null;
  created_at: string;
  documents?: DocumentInfo[];
  runs?: RunSummary[];
  clarifications?: Clarification[];
  last_run?: RunSummary | null;
}

export interface Artifact {
  id: string;
  run_id: string;
  kind: string;
  title: string;
  content_md: string;
  generated_by: string;
  edited: boolean;
  has_rows: boolean;
  created_at: string;
  updated_at?: string | null;
}

export interface ReviewRecord {
  id: string;
  finding_key: string;
  finding_type: string;
  action: string;
  value?: Record<string, unknown> | null;
  comment: string;
  run_id?: string | null;
  created_at: string;
}

export interface KbResult {
  evidence_id: string;
  document_id: string;
  title?: string;
  section?: string;
  source_path?: string;
  category?: string;
  version?: string;
  status?: string;
  deprecated?: boolean;
  superseded_by?: string | null;
  line_start?: number | null;
  line_end?: number | null;
  excerpt: string;
  rank: number;
  scores: { rrf: number; final: number; lexical_rank?: number; vector_rank?: number };
}

export interface KbSearchResponse {
  query: string;
  retrieval_mode: string;
  requested_mode?: string;
  fallback_reason?: string | null;
  lexical_candidates: number;
  vector_candidates: number;
  context_tokens: number;
  results: KbResult[];
  superseded_matches: KbResult[];
}

export interface IndexStats {
  documents?: number;
  embedded_documents?: number;
  chunks?: number;
  categories?: Record<string, number>;
  error?: string;
}

export interface EmbeddingProbe {
  available: boolean;
  reason: string;
  models: string[];
}

export interface KbDocument {
  doc_id: string;
  title: string;
  category: string;
  status: string;
  version: string;
  source_path: string;
  superseded_by?: string | null;
  embedded: number;
  chunks: number;
  updated_at: string;
}

export interface SkillInfo {
  name: string;
  description: string;
  allowed_tools: string[];
}

export interface SettingsResponse {
  analysis_mode: "deterministic" | "ai";
  ai_enabled: boolean;
  llm_provider?: string | null;
  llm_model?: string | null;
  anthropic_key_configured: boolean;
  allow_remote_llm: boolean;
  ollama_base_url: string;
  embedding_model: string;
  embeddings_available: boolean;
  embedding_detail: string;
  retrieval_mode_requested: string;
  index: IndexStats;
  budgets: Record<string, number>;
  skills: SkillInfo[];
  data_handling: string;
}

export interface EvalCase {
  id: string;
  category: string;
  description: string;
  passed: boolean;
  metrics: Record<string, number | string | null>;
  failures: string[];
}

export interface EvalReport {
  mode: string;
  created_at: string;
  notes?: string;
  environment?: { retrieval_mode?: string; model?: string | null; [k: string]: unknown };
  summary: Record<string, number | null> & { cases: number; passed: number };
  cases: EvalCase[];
}
