const LABELS: Record<string, [string, string]> = {
  parsing: ["Reading…", "info"],
  queued: ["Queued", "info"],
  parsed: ["Scoring…", "info"],
  scored: ["Scored", "ok"],
  ready: ["Ready", "ok"],
  failed: ["Failed", "bad"],
};

export function StatusBadge({ status }: { status: string }) {
  const [label, kind] = LABELS[status] || [status, ""];
  return <span className={`badge ${kind}`}>{label}</span>;
}

export function ScorePill({ score, overridden }: { score: number | null; overridden?: boolean }) {
  if (score === null || score === undefined) return <span className="score-pill none">—</span>;
  const s = Math.round(score);
  const kind = s >= 75 ? "high" : s >= 50 ? "mid" : "low";
  return <span className={`score-pill ${kind}`} title={overridden ? "Score changed by a recruiter" : undefined}>{s}{overridden ? "*" : ""}</span>;
}
