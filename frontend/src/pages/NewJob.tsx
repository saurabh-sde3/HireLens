import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useSession } from "../session";

export default function NewJob() {
  const nav = useNavigate();
  const { me, refresh } = useSession();
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [mode, setMode] = useState<"paste" | "upload">("paste");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData();
    form.set("title", title);
    if (mode === "paste") form.set("jd_text", text);
    else if (file) form.set("jd_file", file);
    try {
      const job = await api.createJob(form);
      refresh();
      nav(`/app/jobs/${job.id}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const u = me?.usage;
  return (
    <div className="narrow">
      <h1>New job</h1>
      <p className="muted">HireLens reads the job description and lists the requirements it will score against. You can edit them next.</p>
      <form className="card stack" onSubmit={submit}>
        <label>Job title <span className="muted">(optional, we will read it from the JD)</span>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Senior Backend Engineer" maxLength={300} /></label>
        <div className="tabs small-tabs">
          <button type="button" className={mode === "paste" ? "active" : ""} onClick={() => setMode("paste")}>Paste text</button>
          <button type="button" className={mode === "upload" ? "active" : ""} onClick={() => setMode("upload")}>Upload file</button>
        </div>
        {mode === "paste" ? (
          <label>Job description
            <textarea required minLength={50} rows={16} value={text} onChange={(e) => setText(e.target.value)}
              placeholder="Paste the full job description here, including requirements and nice-to-haves." /></label>
        ) : (
          <label>Job description file (PDF, DOCX or TXT)
            <input type="file" required accept=".pdf,.docx,.txt" onChange={(e) => setFile(e.target.files?.[0] || null)} /></label>
        )}
        {error && <div className="error">{error}</div>}
        <div className="row between">
          {u && <span className="muted small">{u.jobs_this_month} of {u.jobs_limit} free jobs used this month</span>}
          <button className="primary" disabled={busy}>{busy ? "Scanning…" : "Scan job description"}</button>
        </div>
      </form>
    </div>
  );
}
