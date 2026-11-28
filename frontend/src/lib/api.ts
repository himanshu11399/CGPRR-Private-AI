// Typed client for the local FastAPI server (src/cgprr_ai/server.py). Same-origin only.

export type Status = "answered" | "refused" | "clarify" | "blocked";
export type Lang = "en" | "hi" | "bn";

export interface Example { label: string; lang: Lang; question: string }

export interface Health {
  embedder: string; generator: string; documents: number; citable: number;
  resumes: number; jobs: number; network: string;
}

export interface RetrievalHit {
  rank: number; doc_id: string; title: string; doc_type: string; rrf: number;
  bm25_rank: number | null; dense_rank: number; cited: boolean; evidence: boolean;
}

export interface Source {
  doc_id: string; title: string; issuer: string; issued_on: string; session: string | null;
  state: string | null; status: string; text: string; cited: boolean; evidence: boolean;
  highlights: string[];
}

export interface AskResponse {
  question: string; answer: string; status: Status; reason: string; lang: Lang;
  intent: string | null; generator: string; auto_cited: number; blocked_draft: string;
  filters: { session: string | null; session_source: string; states: string[]; colleges: string[] };
  n_candidates: number; retrieval: RetrievalHit[]; sources: Source[];
  guard: null | {
    numbers_checked: number; numbers_supported: number;
    violations: { kind: string; detail: string }[];
  };
}

export interface JobSummary {
  id: string; title: string; employer: string; eligible: number; applicants: number;
  required_skills: string[]; min_relevant_years: number;
}

export interface RankedCandidate {
  rank: number; other_rank: number; id: string; name: string; score: number; eligible: boolean;
  unmet: string[]; explanation: [string, string]; relevant_years: number;
  required_matched: string[]; required_missing: string[]; preferred_matched: string[];
  breakdown: { required_skills: number; preferred_skills: number; experience: number; semantic: number; adjustment: number };
  seen: { degrees: string[]; years_by_setting: Record<string, number>; skills: string[]; publications: number };
  hidden: string[];
}

export interface MatchResponse {
  job: { id: string; title: string; employer: string };
  scorer: "blind" | "baseline"; top_k: number; ranked: RankedCandidate[];
}

export interface AuditRow {
  scorer: string; pool: string; women_share_top10: number; top_college_share_top10: number;
  ratio_women_men: number; ratio_other_top: number; exposure_women_men: number;
}

export interface CounterfactualRow {
  id: string; name: string; job: string; gap: string;
  blind_with_gap: number; blind_gap_closed: number;
  baseline_with_gap: number; baseline_gap_closed: number;
}

export interface AuditResponse {
  threshold: number; top_k: number; pool_women_share: number; pool_top_college_share: number;
  rows: AuditRow[]; counterfactual: CounterfactualRow[];
  incident2: { id: string; job: string; rank_blind: number; rank_baseline: number };
}

export interface GateRow { metric: string; value: number; op: string; threshold: number; pass: boolean }
export interface WrongRow {
  id: string; lang: Lang; category: string; question: string; status: Status; reason: string; answer: string;
}
export interface EvalRun {
  tag: string; label: string; metrics: Record<string, number>; gate: GateRow[];
  wrong: WrongRow[]; n: number; roman: number; unanswerable: number;
}
export interface EvalResponse { runs: EvalRun[]; gate_metrics: string[] }

export interface CorpusDoc {
  doc_id: string; title: string; doc_type: string; status: string; session: string | null;
  state: string | null; text: string;
}

export interface GuardResponse {
  ok: boolean;
  claims: { text: string; citations: string[] }[];
  mentions: { raw: string; key: string; kind: string; supported: boolean; claim: number }[];
  violations: { kind: string; detail: string }[];
  numbers_checked: number; numbers_supported: number;
}

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) { super(message); }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(0, "Can't reach the local server. Is `uv run cgprr-web` running?");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch { /* non-JSON error body */ }
    throw new ApiError(res.status, detail || `Request failed (${res.status})`);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<Health>("/api/health"),
  examples: () => request<Example[]>("/api/examples"),
  ask: (question: string) => request<AskResponse>("/api/ask", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }),
  }),
  jobs: () => request<JobSummary[]>("/api/jobs"),
  match: (jobId: string, scorer: "blind" | "baseline") =>
    request<MatchResponse>(`/api/match/${encodeURIComponent(jobId)}?scorer=${scorer}`),
  audit: () => request<AuditResponse>("/api/audit"),
  evaluation: () => request<EvalResponse>("/api/eval"),
  documents: () => request<CorpusDoc[]>("/api/documents"),
  guard: (answer: string, doc_ids: string[], signal?: AbortSignal) => request<GuardResponse>("/api/guard", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ answer, doc_ids }), signal,
  }),
};

export const LANG_LABEL: Record<Lang, string> = { en: "English", hi: "Hindi (Roman)", bn: "Bengali (Roman)" };

export const REASON_LABEL: Record<string, string> = {
  out_of_scope: "Out of scope: no official documents cover this",
  unknown_session: "No documents for that session year",
  unsupported_quota: "Notices cover management quota only",
  not_in_sources: "No matching official document",
  "missing_entity:college": "Needs a college name",
  "missing_entity:state": "Needs a state or college",
  broker_risk: "Broker-style request: fixed warning",
  numeric_guard: "A figure was not in the cited source",
  missing_figure: "No verified figure in a lookup answer",
  script_mismatch: "Answer not in the question's script",
  generator_declined: "Generator found no answer in the documents",
};
