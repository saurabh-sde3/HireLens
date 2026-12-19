import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, downloadBlob, type Candidate, type CandidateFilters, type Job } from "../api";
import { usePolling } from "../components/usePolling";
import { ScorePill, StatusBadge } from "../components/StatusBadge";
import UploadZone from "../components/UploadZone";
import CandidatePanel from "../components/CandidatePanel";
import RequirementsEditor from "../components/RequirementsEditor";

export default function JobDetail() {
  const { jobId = "" } = useParams();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "requirements" ? "requirements" : "candidates";
  const openId = params.get("c");

  const [job, setJob] = useState<Job | null>(null);
  const [cands, setCands] = useState<Candidate[]>([]);
  const [filters, setFilters] = useState<CandidateFilters>({ sort: "score" });
  const [error, setError] = useState("");

  const loadJob = useCallback(() => api.job(jobId).then(setJob).catch((e) => setError(e.message)), [jobId]);
  const loadCands = useCallback(() => api.candidates(jobId, filters).then(setCands).catch((e) => setError(e.message)), [jobId, filters]);

  useEffect(() => { loadJob(); }, [loadJob]);
  useEffect(() => { loadCands(); }, [loadCands]);

  const processing = job?.status === "parsing" || cands.some((c) => ["queued", "parsing", "parsed"].includes(c.status));
  usePolling(() => { loadJob(); loadCands(); }, processing, 2000);

  const setTab = (t: string) => setParams((p) => { p.set("tab", t); p.delete("c"); return p; });
  const openCand = (id: string | null) => setParams((p) => { if (id) p.set("c", id); else p.delete("c"); return p; });

  if (error && !job) return <div className="error">{error}</div>;
  if (!job) return <p className="muted">Loading…</p>;

  async function exportCsv(decision?: "shortlisted") {
    const blob = await api.exportCsv(jobId, decision);
    downloadBlob(blob, `${(job!.title || "job").replace(/[^a-z0-9]+/gi, "-")}-${decision || "all"}.csv`);
  }

  async function deleteJob() {
    if (!window.confirm("Delete this job and all its resumes and scores? This cannot be undone.")) return;
    await api.deleteJob(jobId);
    nav("/app");
  }

  return (
    <div>
      <div className="crumbs"><Link to="/app">Jobs</Link> /</div>
      <div className="page-head">
        <div>
          <h1>{job.title || "Untitled job"}</h1>
          <div className="muted small">
            {[job.profile.location, job.profile.work_mode !== "unspecified" && !job.profile.location.toLowerCase().includes(job.profile.work_mode) ? job.profile.work_mode : "",
              job.profile.min_years_experience ? `${job.profile.min_years_experience}+ years` : ""].filter(Boolean).join(" · ")}
          </div>
        </div>
        <div className="row">
          <button onClick={() => exportCsv()} disabled={!cands.length}>Export CSV</button>
          <button onClick={() => exportCsv("shortlisted")} disabled={!job.counts.shortlisted}>Export shortlist</button>
          <button className="ghost danger-text" onClick={deleteJob}>Delete</button>
        </div>
      </div>

      {job.status === "parsing" && <div className="notice">Reading the job description… this usually takes a few seconds. You can upload resumes now.</div>}
      {job.status === "failed" && (
        <div className="error">We could not read this job description: {job.error}{" "}
          <button className="link" onClick={() => api.retryJob(jobId).then(setJob)}>Try again</button></div>
      )}

      <div className="tabs">
        <button className={tab === "candidates" ? "active" : ""} onClick={() => setTab("candidates")}>
          Candidates <span className="count">{job.counts.total}</span></button>
        <button className={tab === "requirements" ? "active" : ""} onClick={() => setTab("requirements")}>
          Requirements and scoring</button>
      </div>

      {tab === "requirements" ? (
        <RequirementsEditor job={job} onSaved={(j) => { setJob(j); loadCands(); }} />
      ) : (
        <>
          {job.status === "ready" && <RequirementSummary job={job} onEdit={() => setTab("requirements")} />}
          <UploadZone jobId={jobId} onUploaded={() => { loadCands(); loadJob(); }} />
          <Filters filters={filters} setFilters={setFilters} />
          <CandidateTable cands={cands} onOpen={openCand} />
        </>
      )}

      {openId && (
        <CandidatePanel id={openId} onClose={() => openCand(null)}
          onChanged={() => { loadCands(); loadJob(); }} />
      )}
    </div>
  );
}

function RequirementSummary({ job, onEdit }: { job: Job; onEdit: () => void }) {
  const p = job.profile;
  return (
    <div className="card req-summary">
      <div>
        <span className="muted small">Must-have</span>
        <div className="chips">{p.must_have_skills.length ? p.must_have_skills.map((s) => <span key={s} className="chip must">{s}</span>) : <span className="muted small">None found. Add some so scores are meaningful.</span>}</div>
      </div>
      {p.nice_to_have_skills.length > 0 && (
        <div><span className="muted small">Nice to have</span>
          <div className="chips">{p.nice_to_have_skills.map((s) => <span key={s} className="chip">{s}</span>)}</div></div>
      )}
      <button className="link" onClick={onEdit}>Edit requirements</button>
    </div>
  );
}

function Filters({ filters, setFilters }: { filters: CandidateFilters; setFilters: (f: CandidateFilters) => void }) {
  return (
    <div className="filters">
      <input type="search" placeholder="Search name or file" value={filters.q || ""}
        onChange={(e) => setFilters({ ...filters, q: e.target.value || undefined })} />
      <select value={filters.min_score || ""} onChange={(e) => setFilters({ ...filters, min_score: Number(e.target.value) || undefined })}>
        <option value="">Any score</option>
        <option value="50">50 and above</option>
        <option value="70">70 and above</option>
        <option value="85">85 and above</option>
      </select>
      <select value={filters.must_haves_met === undefined ? "" : String(filters.must_haves_met)}
        onChange={(e) => setFilters({ ...filters, must_haves_met: e.target.value === "" ? undefined : e.target.value === "true" })}>
        <option value="">All candidates</option>
        <option value="true">Has all must-haves</option>
        <option value="false">Missing some must-haves</option>
      </select>
      <select value={filters.decision || ""} onChange={(e) => setFilters({ ...filters, decision: (e.target.value || undefined) as CandidateFilters["decision"] })}>
        <option value="">Any decision</option>
        <option value="shortlisted">Shortlisted</option>
        <option value="none">Not reviewed</option>
        <option value="rejected">Rejected</option>
      </select>
      <select value={filters.sort} onChange={(e) => setFilters({ ...filters, sort: e.target.value as CandidateFilters["sort"] })}>
        <option value="score">Sort by score</option>
        <option value="newest">Newest first</option>
        <option value="name">Name</option>
      </select>
    </div>
  );
}

function CandidateTable({ cands, onOpen }: { cands: Candidate[]; onOpen: (id: string) => void }) {
  if (!cands.length) return <p className="muted center-text">No candidates match. Upload resumes above to get started.</p>;
  return (
    <table className="cand-table">
      <thead>
        <tr><th>#</th><th>Score</th><th>Candidate</th><th>Must-haves</th><th>Status</th><th>Decision</th></tr>
      </thead>
      <tbody>
        {cands.map((c, i) => (
          <tr key={c.id} onClick={() => onOpen(c.id)} className={c.decision === "rejected" ? "dim" : ""}>
            <td className="muted">{c.final_score !== null ? i + 1 : ""}</td>
            <td><ScorePill score={c.final_score} overridden={c.override_score !== null} /></td>
            <td>
              <div className="cand-name">{c.name || c.file_name}</div>
              <div className="muted small">{c.email || c.file_name}{c.duplicate_of && <span className="badge warn">possible duplicate</span>}</div>
            </td>
            <td>{c.status === "scored" ? (c.must_haves_met ? <span className="badge ok">All met</span> : <span className="badge warn">Some missing</span>) : ""}</td>
            <td>{c.status === "scored" ? "" : <StatusBadge status={c.status} />}{c.status === "failed" && <div className="small error-text">{c.error}</div>}</td>
            <td>{c.decision === "shortlisted" ? <span className="badge ok">Shortlisted</span> : c.decision === "rejected" ? <span className="badge bad">Rejected</span> : ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
