import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Job } from "../api";
import { usePolling } from "../components/usePolling";
import { StatusBadge } from "../components/StatusBadge";

export default function Jobs() {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [error, setError] = useState("");

  const load = () => api.jobs().then(setJobs).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);
  const busy = !!jobs?.some((j) => j.status === "parsing" || j.counts.processing > 0);
  usePolling(load, busy, 2500);

  return (
    <div>
      <div className="page-head">
        <h1>Jobs</h1>
        <Link to="/app/jobs/new" className="button primary">+ New job</Link>
      </div>
      {error && <div className="error">{error}</div>}
      {jobs === null ? <p className="muted">Loading…</p> : jobs.length === 0 ? (
        <div className="card empty">
          <h2>Create your first job</h2>
          <p className="muted">Paste or upload a job description. HireLens will pull out the requirements, then you can upload resumes to score.</p>
          <Link to="/app/jobs/new" className="button primary">+ New job</Link>
        </div>
      ) : (
        <div className="job-list">
          {jobs.map((j) => (
            <Link key={j.id} to={`/app/jobs/${j.id}`} className="card job-row">
              <div>
                <div className="job-title">{j.title || "Untitled job"}</div>
                <div className="muted small">
                  {(j.profile.must_have_skills || []).slice(0, 6).join(" · ") || (j.status === "parsing" ? "Reading the job description…" : "")}
                </div>
              </div>
              <div className="job-stats">
                {j.status !== "ready" ? <StatusBadge status={j.status} /> : <>
                  <Stat n={j.counts.total} label="resumes" />
                  <Stat n={j.counts.shortlisted} label="shortlisted" />
                  {j.counts.processing > 0 && <span className="badge info">{j.counts.processing} processing</span>}
                </>}
                <span className="muted small">{new Date(j.created_at).toLocaleDateString()}</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function Stat({ n, label }: { n: number; label: string }) {
  return <div className="stat"><strong>{n}</strong><span className="muted small">{label}</span></div>;
}
