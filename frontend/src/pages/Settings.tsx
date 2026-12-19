import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useSession } from "../session";

export default function Settings() {
  const { me, signOut } = useSession();
  const nav = useNavigate();
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  if (!me) return null;
  const u = me.usage;

  async function del() {
    try {
      await api.deleteAccount();
      signOut();
      nav("/", { replace: true });
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="narrow">
      <h1>Account</h1>
      <div className="card">
        <dl className="facts">
          <dt>Name</dt><dd>{me.full_name || "—"}</dd>
          <dt>Email</dt><dd>{me.email} {!me.email_verified && <span className="badge warn">not verified</span>}</dd>
          <dt>Workspace</dt><dd>{me.workspace_name}</dd>
          <dt>Plan</dt><dd className="cap">{me.plan}</dd>
        </dl>
      </div>
      <h2>Usage this month</h2>
      <div className="card">
        <Meter label="Jobs created" used={u.jobs_this_month} limit={u.jobs_limit} />
        <Meter label="Resumes scored" used={u.resumes_this_month} limit={u.resumes_limit} />
        <p className="muted small">Limits reset on the 1st of each month.</p>
      </div>
      <h2>Delete account</h2>
      <div className="card danger-zone stack">
        <p>This permanently deletes your account, every job, every resume file and every score. It cannot be undone.</p>
        <label>Type DELETE to confirm<input value={confirm} onChange={(e) => setConfirm(e.target.value)} /></label>
        {error && <div className="error">{error}</div>}
        <button className="danger" disabled={confirm !== "DELETE"} onClick={del}>Delete my account and data</button>
      </div>
    </div>
  );
}

function Meter({ label, used, limit }: { label: string; used: number; limit: number }) {
  const pct = Math.min(100, Math.round((used / Math.max(1, limit)) * 100));
  return (
    <div className="meter">
      <div className="row between"><span>{label}</span><span className="muted">{used} / {limit}</span></div>
      <div className="bar"><div style={{ width: `${pct}%` }} className={pct >= 90 ? "full" : ""} /></div>
    </div>
  );
}
