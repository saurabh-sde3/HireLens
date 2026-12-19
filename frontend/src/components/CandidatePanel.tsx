import { useEffect, useState } from "react";
import { api, type CandidateDetail, type Decision } from "../api";
import { ScorePill, StatusBadge } from "./StatusBadge";

const ORDER = ["must_have", "experience", "nice_to_have", "fit", "education"];

export default function CandidatePanel({ id, onClose, onChanged }: { id: string; onClose: () => void; onChanged: () => void }) {
  const [c, setC] = useState<CandidateDetail | null>(null);
  const [notes, setNotes] = useState("");
  const [ovScore, setOvScore] = useState("");
  const [ovReason, setOvReason] = useState("");
  const [showOverride, setShowOverride] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setC(null);
    api.candidate(id).then((d) => { setC(d); setNotes(d.notes); }).catch((e) => setError(e.message));
  }, [id]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function save(body: Parameters<typeof api.updateCandidate>[1]) {
    setError("");
    try {
      const d = await api.updateCandidate(id, body);
      setC(d);
      onChanged();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    }
  }

  async function openFile() {
    const blob = await api.candidateFile(id);
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank", "noopener");
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  }

  async function remove() {
    if (!window.confirm("Delete this candidate and their resume file?")) return;
    await api.deleteCandidate(id);
    onChanged();
    onClose();
  }

  return (
    <div className="panel-backdrop" onClick={onClose}>
      <aside className="panel" onClick={(e) => e.stopPropagation()} aria-label="Candidate details">
        <button className="close" onClick={onClose} aria-label="Close">×</button>
        {!c ? <p className="muted">{error || "Loading…"}</p> : (
          <>
            <div className="panel-head">
              <ScorePill score={c.final_score} overridden={c.override_score !== null} />
              <div>
                <h2>{c.name || c.file_name}</h2>
                <div className="muted small">{[c.email, c.phone, c.profile.location].filter(Boolean).join(" · ")}</div>
              </div>
            </div>

            {c.status !== "scored" && <p><StatusBadge status={c.status} /> {c.error}</p>}
            {c.status === "failed" && <button onClick={() => api.retryCandidate(id).then(() => { onChanged(); onClose(); })}>Try again</button>}

            <div className="row decision-row">
              {(["shortlisted", "none", "rejected"] as Decision[]).map((d) => (
                <button key={d} className={c.decision === d ? `active ${d}` : ""} onClick={() => save({ decision: d })}>
                  {d === "shortlisted" ? "Shortlist" : d === "rejected" ? "Reject" : "Undecided"}
                </button>
              ))}
              <button className="ghost" onClick={openFile}>View resume</button>
            </div>

            {c.override_score !== null && (
              <div className="notice small">Score changed from {Math.round(c.score ?? 0)} to {Math.round(c.override_score)}: {c.override_reason}{" "}
                <button className="link" onClick={() => save({ clear_override: true })}>Undo</button></div>
            )}

            {c.status === "scored" && (
              <>
                {c.explanation.summary && <p>{c.explanation.summary}</p>}
                <div className="two-col">
                  <div><h4>Strengths</h4>{c.explanation.strengths.length ? <ul>{c.explanation.strengths.map((s) => <li key={s}>{s}</li>)}</ul> : <p className="muted small">None stood out.</p>}</div>
                  <div><h4>Gaps</h4>{c.explanation.gaps.length ? <ul>{c.explanation.gaps.map((s) => <li key={s}>{s}</li>)}</ul> : <p className="muted small">No gaps found.</p>}</div>
                </div>

                <h4>How the score adds up</h4>
                <div className="breakdown">
                  {ORDER.filter((k) => c.score_breakdown[k]).map((k) => {
                    const b = c.score_breakdown[k];
                    return (
                      <div key={k} className="bd-row">
                        <div className="row between"><span>{b.label}</span><span className="muted small">{b.points} pts · weight {b.weight}</span></div>
                        <div className="bar"><div style={{ width: `${Math.round(b.score * 100)}%` }} /></div>
                        <div className="muted small">{b.detail}</div>
                        {b.matched && b.matched.length > 0 && <div className="chips">{b.matched.map((s) => <span key={s} className="chip ok">✓ {s}</span>)}</div>}
                        {b.missing && b.missing.length > 0 && <div className="chips">{b.missing.map((s) => <span key={s} className="chip bad">✗ {s}</span>)}</div>}
                      </div>
                    );
                  })}
                </div>

                {!showOverride ? <button className="link" onClick={() => { setShowOverride(true); setOvScore(String(Math.round(c.final_score ?? 0))); }}>Change score…</button> : (
                  <div className="card stack override">
                    <label>New score (0 to 100)<input type="number" min={0} max={100} value={ovScore} onChange={(e) => setOvScore(e.target.value)} /></label>
                    <label>Reason (saved with the score)<input value={ovReason} onChange={(e) => setOvReason(e.target.value)} placeholder="e.g. Strong referral, verified skills in call" /></label>
                    <div className="row">
                      <button className="primary" onClick={async () => { if (await save({ override_score: Number(ovScore), override_reason: ovReason })) setShowOverride(false); }}>Save</button>
                      <button className="ghost" onClick={() => setShowOverride(false)}>Cancel</button>
                    </div>
                  </div>
                )}
              </>
            )}

            {c.profile.skills && c.profile.skills.length > 0 && (
              <><h4>All skills found</h4><div className="chips">{c.profile.skills.map((s) => <span key={s} className="chip">{s}</span>)}</div></>
            )}
            {c.profile.roles && c.profile.roles.length > 0 && (
              <><h4>Experience ({c.profile.total_years_experience ?? 0} years)</h4>
                <ul className="roles">{c.profile.roles.map((r, i) => (
                  <li key={i}><strong>{r.title}</strong>{r.company ? `, ${r.company}` : ""} <span className="muted small">{r.period}</span></li>
                ))}</ul></>
            )}

            <h4>Notes</h4>
            <textarea rows={4} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Private notes for your team" />
            <div className="row between">
              <button disabled={notes === c.notes} onClick={() => save({ notes })}>Save notes</button>
              <button className="ghost danger-text" onClick={remove}>Delete candidate</button>
            </div>
            {error && <div className="error">{error}</div>}
            <p className="muted small">Scores are suggestions to support your review. Names, contact details and photos are not used in scoring.</p>
          </>
        )}
      </aside>
    </div>
  );
}
