import { useEffect, useState, type KeyboardEvent } from "react";
import { api, type Job, type JobProfile, type Weights } from "../api";

const WEIGHT_LABELS: [keyof Weights, string, string][] = [
  ["must_have", "Must-have skills", "Share of must-have skills the candidate has"],
  ["experience", "Experience", "Years of experience against the minimum"],
  ["nice_to_have", "Nice-to-have skills", "Share of bonus skills"],
  ["fit", "Overall fit", "How closely the whole resume matches the JD"],
  ["education", "Education", "Meets the minimum degree"],
];

export default function RequirementsEditor({ job, onSaved }: { job: Job; onSaved: (j: Job) => void }) {
  const [p, setP] = useState<JobProfile>(job.profile);
  const [w, setW] = useState<Weights>(job.weights);
  const [title, setTitle] = useState(job.title);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  useEffect(() => { setP(job.profile); setW(job.weights); setTitle(job.title); }, [job.id, job.status]); // eslint-disable-line react-hooks/exhaustive-deps

  if (job.status === "parsing") return <p className="muted">Reading the job description…</p>;

  async function save() {
    setSaving(true); setError(""); setMsg("");
    try {
      const j = await api.updateJob(job.id, { title, profile: p, weights: w });
      onSaved(j);
      setMsg("Saved. All candidates were re-scored.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  const totalW = Object.values(w).reduce((a, b) => a + b, 0) || 1;

  return (
    <div className="req-editor">
      <div className="card stack">
        <h3>Requirements</h3>
        <p className="muted small">Extracted from the job description{p.source === "ai" ? " by AI" : ""}. Edit anything, then save to re-score everyone.
          Use "A / B" when either skill is fine.</p>
        <label>Job title<input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
        <SkillList label="Must-have skills" items={p.must_have_skills} onChange={(v) => setP({ ...p, must_have_skills: v })} kind="must" />
        <SkillList label="Nice-to-have skills" items={p.nice_to_have_skills} onChange={(v) => setP({ ...p, nice_to_have_skills: v })} />
        <div className="grid3">
          <label>Minimum years of experience
            <input type="number" min={0} max={40} step={0.5} value={p.min_years_experience}
              onChange={(e) => setP({ ...p, min_years_experience: Number(e.target.value) })} /></label>
          <label>Minimum education
            <select value={p.education_level} onChange={(e) => setP({ ...p, education_level: e.target.value as JobProfile["education_level"] })}>
              <option value="none">Not required</option><option value="diploma">Diploma</option>
              <option value="bachelor">Bachelor's</option><option value="master">Master's</option><option value="phd">PhD</option>
            </select></label>
          <label>Work mode
            <select value={p.work_mode} onChange={(e) => setP({ ...p, work_mode: e.target.value as JobProfile["work_mode"] })}>
              <option value="unspecified">Not stated</option><option value="onsite">On-site</option>
              <option value="hybrid">Hybrid</option><option value="remote">Remote</option>
            </select></label>
        </div>
        <label>Location<input value={p.location} onChange={(e) => setP({ ...p, location: e.target.value })} /></label>
      </div>

      <div className="card stack">
        <h3>How much each factor counts</h3>
        <p className="muted small">Factors with no requirement (for example no nice-to-haves) are left out automatically.</p>
        {WEIGHT_LABELS.map(([k, label, help]) => (
          <div key={k} className="weight-row">
            <div><div>{label}</div><div className="muted small">{help}</div></div>
            <input type="range" min={0} max={100} step={5} value={w[k]} onChange={(e) => setW({ ...w, [k]: Number(e.target.value) })} />
            <span className="weight-pct">{Math.round((w[k] / totalW) * 100)}%</span>
          </div>
        ))}
        <button className="link" onClick={() => setW({ must_have: 40, experience: 20, nice_to_have: 15, fit: 15, education: 10 })}>Reset to defaults</button>
      </div>

      <div className="save-bar">
        {error && <span className="error-text">{error}</span>}
        {msg && <span className="ok-text">{msg}</span>}
        <button className="primary" onClick={save} disabled={saving}>{saving ? "Saving…" : "Save and re-score"}</button>
      </div>

      <details className="card">
        <summary>Original job description</summary>
        <pre className="jd-text">{job.jd_text}</pre>
      </details>
    </div>
  );
}

function SkillList({ label, items, onChange, kind }: { label: string; items: string[]; onChange: (v: string[]) => void; kind?: string }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const v = draft.trim();
    if (v && !items.some((i) => i.toLowerCase() === v.toLowerCase())) onChange([...items, v]);
    setDraft("");
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); }
    if (e.key === "Backspace" && !draft && items.length) onChange(items.slice(0, -1));
  };
  return (
    <div>
      <div className="label">{label}</div>
      <div className="chip-input">
        {items.map((s) => (
          <span key={s} className={`chip ${kind || ""}`}>{s}<button type="button" aria-label={`Remove ${s}`} onClick={() => onChange(items.filter((i) => i !== s))}>×</button></span>
        ))}
        <input value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={onKey} onBlur={add} placeholder="Add a skill and press Enter" />
      </div>
    </div>
  );
}
