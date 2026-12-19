import { useRef, useState } from "react";
import { api } from "../api";
import { useSession } from "../session";

const ACCEPT = [".pdf", ".docx", ".txt"];
const BATCH = 50;

export default function UploadZone({ jobId, onUploaded }: { jobId: string; onUploaded: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const { me, refresh } = useSession();
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ created: number; skipped: { file_name: string; reason: string }[] } | null>(null);
  const [error, setError] = useState("");

  async function upload(list: FileList | File[]) {
    const files = Array.from(list).filter((f) => ACCEPT.some((ext) => f.name.toLowerCase().endsWith(ext)));
    const rejected = Array.from(list).filter((f) => !files.includes(f)).map((f) => ({ file_name: f.name, reason: "Unsupported file type. Use PDF, DOCX or TXT." }));
    if (!files.length) { setResult({ created: 0, skipped: rejected }); return; }
    setBusy(true);
    setError("");
    let created = 0;
    const skipped = [...rejected];
    try {
      for (let i = 0; i < files.length; i += BATCH) {
        const r = await api.uploadResumes(jobId, files.slice(i, i + BATCH));
        created += r.created.length;
        skipped.push(...r.skipped);
        onUploaded();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setResult({ created, skipped });
      setBusy(false);
      refresh();
    }
  }

  const u = me?.usage;
  return (
    <div className="upload-wrap">
      <div className={`dropzone ${over ? "over" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}
        onClick={() => input.current?.click()}
        role="button" tabIndex={0}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") input.current?.click(); }}>
        <input ref={input} type="file" multiple accept={ACCEPT.join(",")} hidden
          onChange={(e) => { if (e.target.files) upload(e.target.files); e.target.value = ""; }} />
        <strong>{busy ? "Uploading…" : "Drop resumes here, or click to choose files"}</strong>
        <span className="muted small">PDF, DOCX or TXT, up to 5 MB each. {u && `${u.resumes_this_month} of ${u.resumes_limit} free resumes used this month.`}</span>
      </div>
      {error && <div className="error">{error}</div>}
      {result && (result.created > 0 || result.skipped.length > 0) && (
        <div className="notice">
          {result.created > 0 && <div>{result.created} resume{result.created === 1 ? "" : "s"} added. Scores appear as each one is read.</div>}
          {result.skipped.length > 0 && (
            <details><summary>{result.skipped.length} skipped</summary>
              <ul>{result.skipped.map((s, i) => <li key={i}><strong>{s.file_name}</strong>: {s.reason}</li>)}</ul>
            </details>
          )}
        </div>
      )}
    </div>
  );
}
