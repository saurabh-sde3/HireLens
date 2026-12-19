// Thin client for the HireLens API. The web app and API share one origin
// (/api is proxied by Vite in development and by CloudFront in production).

const TOKEN_KEY = "hirelens_token";

export const auth = {
  get token() {
    return localStorage.getItem(TOKEN_KEY);
  },
  set(token: string) {
    localStorage.setItem(TOKEN_KEY, token);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
  },
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (auth.token) headers.set("Authorization", `Bearer ${auth.token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`/api${path}`, { ...init, headers });
  if (res.status === 401 && auth.token) {
    auth.clear();
    window.dispatchEvent(new Event("hirelens:signed-out"));
  }
  if (!res.ok) {
    let msg = `Something went wrong (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") msg = data.detail;
      else if (Array.isArray(data.detail) && data.detail[0]?.msg) msg = data.detail.map((d: { msg: string }) => d.msg).join(". ");
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg);
  }
  const type = res.headers.get("content-type") || "";
  if (type.includes("application/json")) return (await res.json()) as T;
  return (await res.blob()) as unknown as T;
}

const json = (body: unknown) => JSON.stringify(body);

// ---------- types ----------

export type Usage = { jobs_this_month: number; jobs_limit: number; resumes_this_month: number; resumes_limit: number };
export type Me = {
  id: string; email: string; full_name: string; email_verified: boolean;
  workspace_id: string; workspace_name: string; plan: string; role: string; usage: Usage;
};
export type EducationLevel = "none" | "diploma" | "bachelor" | "master" | "phd";
export type WorkMode = "onsite" | "hybrid" | "remote" | "unspecified";
export type JobProfile = {
  title: string; must_have_skills: string[]; nice_to_have_skills: string[]; min_years_experience: number;
  education_level: EducationLevel; location: string; work_mode: WorkMode; responsibilities: string[];
  summary: string; source?: string;
};
export type Weights = { must_have: number; experience: number; nice_to_have: number; fit: number; education: number };
export type JobCounts = { total: number; processing: number; scored: number; failed: number; shortlisted: number };
export type Job = {
  id: string; title: string; status: "parsing" | "ready" | "failed"; error: string | null; jd_text: string;
  profile: JobProfile; weights: Weights; created_at: string; updated_at: string; counts: JobCounts;
};
export type Decision = "none" | "shortlisted" | "rejected";
export type Candidate = {
  id: string; job_id: string; file_name: string; status: "queued" | "parsing" | "parsed" | "scored" | "failed";
  error: string | null; name: string; email: string; phone: string; score: number | null; final_score: number | null;
  override_score: number | null; override_reason: string; must_haves_met: boolean; decision: Decision; notes: string;
  duplicate_of: string | null; created_at: string;
};
export type Component = {
  label: string; score: number; weight: number; points: number; detail: string;
  matched?: string[]; missing?: string[];
};
export type CandidateDetail = Candidate & {
  profile: {
    skills?: string[]; total_years_experience?: number; highest_education_level?: string; headline?: string;
    summary?: string; certifications?: string[]; roles?: { title: string; company?: string; period?: string; years?: number }[];
    location?: string;
  };
  score_breakdown: Record<string, Component>;
  explanation: { strengths: string[]; gaps: string[]; summary: string; matched_skills: string[]; missing_skills: string[] };
};
export type CandidateFilters = {
  min_score?: number; must_haves_met?: boolean; decision?: Decision; q?: string; sort?: "score" | "newest" | "name";
};

// ---------- calls ----------

export const api = {
  signup: (b: { email: string; password: string; full_name: string; company: string }) =>
    request<{ access_token?: string; message?: string }>("/auth/signup", { method: "POST", body: json(b) }),
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/auth/login", { method: "POST", body: json({ email, password }) }),
  verifyEmail: (token: string) => request<{ access_token: string }>("/auth/verify-email", { method: "POST", body: json({ token }) }),
  resendVerification: (email: string) => request<{ message: string }>("/auth/resend-verification", { method: "POST", body: json({ email }) }),
  forgotPassword: (email: string) => request<{ message: string }>("/auth/forgot-password", { method: "POST", body: json({ email }) }),
  resetPassword: (token: string, new_password: string) =>
    request<{ access_token: string }>("/auth/reset-password", { method: "POST", body: json({ token, new_password }) }),

  me: () => request<Me>("/me"),
  deleteAccount: () => request<{ message: string }>("/me", { method: "DELETE" }),

  jobs: () => request<Job[]>("/jobs"),
  job: (id: string) => request<Job>(`/jobs/${id}`),
  createJob: (form: FormData) => request<Job>("/jobs", { method: "POST", body: form }),
  updateJob: (id: string, b: { title?: string; profile?: JobProfile; weights?: Weights }) =>
    request<Job>(`/jobs/${id}`, { method: "PATCH", body: json(b) }),
  retryJob: (id: string) => request<Job>(`/jobs/${id}/retry`, { method: "POST" }),
  deleteJob: (id: string) => request<{ message: string }>(`/jobs/${id}`, { method: "DELETE" }),

  uploadResumes: (jobId: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<{ created: Candidate[]; skipped: { file_name: string; reason: string }[] }>(
      `/jobs/${jobId}/resumes`, { method: "POST", body: form });
  },
  candidates: (jobId: string, f: CandidateFilters = {}) => {
    const p = new URLSearchParams();
    if (f.min_score) p.set("min_score", String(f.min_score));
    if (f.must_haves_met !== undefined) p.set("must_haves_met", String(f.must_haves_met));
    if (f.decision) p.set("decision", f.decision);
    if (f.q) p.set("q", f.q);
    if (f.sort) p.set("sort", f.sort);
    return request<Candidate[]>(`/jobs/${jobId}/candidates?${p}`);
  },
  candidate: (id: string) => request<CandidateDetail>(`/candidates/${id}`),
  updateCandidate: (id: string, b: { decision?: Decision; notes?: string; override_score?: number; override_reason?: string; clear_override?: boolean }) =>
    request<CandidateDetail>(`/candidates/${id}`, { method: "PATCH", body: json(b) }),
  retryCandidate: (id: string) => request<Candidate>(`/candidates/${id}/retry`, { method: "POST" }),
  deleteCandidate: (id: string) => request<{ message: string }>(`/candidates/${id}`, { method: "DELETE" }),
  candidateFile: (id: string) => request<Blob>(`/candidates/${id}/file`),
  exportCsv: (jobId: string, decision?: Decision) =>
    request<Blob>(`/jobs/${jobId}/export.csv${decision ? `?decision=${decision}` : ""}`),
};

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
