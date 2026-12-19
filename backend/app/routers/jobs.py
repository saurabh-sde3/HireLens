import csv
import hashlib
import io
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.deps import Ctx, current_ctx
from app.models import Candidate, Job
from app.routers.auth import usage_for
from app.schemas import (
    CandidateDetailOut,
    CandidateOut,
    CandidatePatch,
    JobCounts,
    JobOut,
    JobPatch,
    MessageOut,
    UploadResult,
)
from app.services import pipeline, queue
from app.services.audit import audit
from app.services.scoring import DEFAULT_WEIGHTS
from app.services.storage import get_storage
from app.services.text_extract import SUPPORTED_EXTENSIONS, UnsupportedFile, extension_of, extract_text

router = APIRouter(prefix="/api", tags=["jobs"])

CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}


# ---------- helpers ----------

def _get_job(ctx: Ctx, job_id: uuid.UUID) -> Job:
    job = ctx.db.get(Job, job_id)
    if job is None or job.workspace_id != ctx.workspace.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return job


def _get_candidate(ctx: Ctx, cand_id: uuid.UUID) -> Candidate:
    c = ctx.db.get(Candidate, cand_id)
    if c is None or c.workspace_id != ctx.workspace.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Candidate not found")
    return c


def _counts(db: Session, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, JobCounts]:
    if not job_ids:
        return {}
    rows = db.execute(
        select(
            Candidate.job_id,
            func.count(Candidate.id),
            func.sum(case((Candidate.status.in_(["queued", "parsing", "parsed"]), 1), else_=0)),
            func.sum(case((Candidate.status == "scored", 1), else_=0)),
            func.sum(case((Candidate.status == "failed", 1), else_=0)),
            func.sum(case((Candidate.decision == "shortlisted", 1), else_=0)),
        ).where(Candidate.job_id.in_(job_ids)).group_by(Candidate.job_id)
    ).all()
    out = {jid: JobCounts() for jid in job_ids}
    for jid, total, proc, scored, failed, short in rows:
        out[jid] = JobCounts(total=total, processing=proc or 0, scored=scored or 0, failed=failed or 0,
                             shortlisted=short or 0)
    return out


def _job_out(job: Job, counts: JobCounts | None = None) -> JobOut:
    out = JobOut.model_validate(job)
    out.weights = {**DEFAULT_WEIGHTS, **(job.weights or {})}
    if counts:
        out.counts = counts
    return out


async def _read_limited(f: UploadFile) -> bytes:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await f.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"File is larger than {get_settings().max_upload_mb} MB")
    return data


# ---------- jobs ----------

@router.get("/jobs", response_model=list[JobOut])
def list_jobs(ctx: Ctx = Depends(current_ctx)):
    jobs = ctx.db.execute(select(Job).where(Job.workspace_id == ctx.workspace.id)
                          .order_by(Job.created_at.desc())).scalars().all()
    counts = _counts(ctx.db, [j.id for j in jobs])
    return [_job_out(j, counts.get(j.id)) for j in jobs]


@router.post("/jobs", response_model=JobOut, status_code=201)
async def create_job(
    title: str = Form(""),
    jd_text: str = Form(""),
    jd_file: UploadFile | None = File(None),
    ctx: Ctx = Depends(current_ctx),
):
    usage = usage_for(ctx.db, ctx.workspace.id)
    if ctx.workspace.plan == "free" and usage.jobs_this_month >= usage.jobs_limit:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED,
                            f"The free plan allows {usage.jobs_limit} new jobs per month. You have reached the limit.")
    text = jd_text.strip()
    file_key = None
    if jd_file is not None and jd_file.filename:
        try:
            data = await _read_limited(jd_file)
            text = extract_text(jd_file.filename, data)
        except (UnsupportedFile, ValueError) as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
        except Exception:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Could not read this file")
        file_key = f"{ctx.workspace.id}/jd/{uuid.uuid4()}{extension_of(jd_file.filename)}"
        get_storage().put(file_key, data, CONTENT_TYPES.get(extension_of(jd_file.filename), "application/octet-stream"))
    if len(text) < 50:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Please paste or upload a full job description (at least 50 characters).")

    job = Job(workspace_id=ctx.workspace.id, created_by=ctx.user.id, title=title.strip()[:300],
              jd_text=text, jd_file_key=file_key, status="parsing", weights=dict(DEFAULT_WEIGHTS))
    ctx.db.add(job)
    ctx.db.flush()
    queue.enqueue(ctx.db, "parse_job", {"job_id": str(job.id)})
    audit(ctx.db, "job.create", workspace_id=ctx.workspace.id, user_id=ctx.user.id, entity_type="job", entity_id=job.id)
    ctx.db.commit()
    return _job_out(job, JobCounts())


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, ctx: Ctx = Depends(current_ctx)):
    job = _get_job(ctx, job_id)
    return _job_out(job, _counts(ctx.db, [job.id]).get(job.id))


@router.patch("/jobs/{job_id}", response_model=JobOut)
def update_job(job_id: uuid.UUID, body: JobPatch, ctx: Ctx = Depends(current_ctx)):
    from app.services.ai import clean_jd_profile

    job = _get_job(ctx, job_id)
    rescore = False
    if body.title is not None:
        job.title = body.title.strip() or job.title
    if body.profile is not None:
        p = clean_jd_profile({**body.profile.model_dump(), "source": "edited"})
        job.profile = p
        rescore = True
    if body.weights is not None:
        job.weights = body.weights.model_dump()
        rescore = True
    audit(ctx.db, "job.update", workspace_id=ctx.workspace.id, user_id=ctx.user.id, entity_type="job",
          entity_id=job.id, meta={"profile": body.profile is not None, "weights": body.weights is not None})
    ctx.db.commit()
    if rescore and job.status == "ready":
        pipeline.rescore_job(ctx.db, job)
    return _job_out(job, _counts(ctx.db, [job.id]).get(job.id))


@router.post("/jobs/{job_id}/retry", response_model=JobOut)
def retry_job(job_id: uuid.UUID, ctx: Ctx = Depends(current_ctx)):
    job = _get_job(ctx, job_id)
    if job.status == "failed":
        job.status = "parsing"
        job.error = None
        queue.enqueue(ctx.db, "parse_job", {"job_id": str(job.id)})
        ctx.db.commit()
    return _job_out(job)


@router.delete("/jobs/{job_id}", response_model=MessageOut)
def delete_job(job_id: uuid.UUID, ctx: Ctx = Depends(current_ctx)):
    job = _get_job(ctx, job_id)
    storage = get_storage()
    for key in ctx.db.execute(select(Candidate.file_key).where(Candidate.job_id == job.id)).scalars():
        storage.delete(key)
    if job.jd_file_key:
        storage.delete(job.jd_file_key)
    audit(ctx.db, "job.delete", workspace_id=ctx.workspace.id, user_id=ctx.user.id, entity_type="job", entity_id=job.id)
    ctx.db.delete(job)
    ctx.db.commit()
    return MessageOut(message="Job and all its candidates were deleted.")


# ---------- resumes / candidates ----------

@router.post("/jobs/{job_id}/resumes", response_model=UploadResult, status_code=201)
async def upload_resumes(job_id: uuid.UUID, files: list[UploadFile] = File(...), ctx: Ctx = Depends(current_ctx)):
    s = get_settings()
    job = _get_job(ctx, job_id)
    if len(files) > s.max_files_per_upload:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Upload at most {s.max_files_per_upload} files at a time.")
    usage = usage_for(ctx.db, ctx.workspace.id)
    remaining = usage.resumes_limit - usage.resumes_this_month if ctx.workspace.plan == "free" else 10**9
    if remaining <= 0:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED,
                            f"The free plan allows {usage.resumes_limit} resumes per month. You have reached the limit.")

    existing_hashes = set(ctx.db.execute(select(Candidate.content_hash).where(Candidate.job_id == job.id)).scalars())
    storage = get_storage()
    created: list[Candidate] = []
    skipped: list[dict] = []
    for f in files:
        name = (f.filename or "resume").rsplit("/", 1)[-1][:300]
        ext = extension_of(name)
        if ext not in SUPPORTED_EXTENSIONS:
            skipped.append({"file_name": name, "reason": "Unsupported file type. Use PDF, DOCX or TXT."})
            continue
        if len(created) >= remaining:
            skipped.append({"file_name": name, "reason": "Monthly free plan limit reached."})
            continue
        try:
            data = await _read_limited(f)
        except ValueError as e:
            skipped.append({"file_name": name, "reason": str(e)})
            continue
        if not data:
            skipped.append({"file_name": name, "reason": "Empty file."})
            continue
        digest = hashlib.sha256(data).hexdigest()
        if digest in existing_hashes:
            skipped.append({"file_name": name, "reason": "Already uploaded to this job."})
            continue
        existing_hashes.add(digest)
        cid = uuid.uuid4()
        key = f"{ctx.workspace.id}/resumes/{job.id}/{cid}{ext}"
        storage.put(key, data, CONTENT_TYPES[ext])
        c = Candidate(id=cid, workspace_id=ctx.workspace.id, job_id=job.id, file_key=key, file_name=name,
                      content_type=CONTENT_TYPES[ext], content_hash=digest, status="queued")
        ctx.db.add(c)
        created.append(c)
    ctx.db.flush()
    for c in created:
        queue.enqueue(ctx.db, "parse_candidate", {"candidate_id": str(c.id)})
    if created:
        audit(ctx.db, "resumes.upload", workspace_id=ctx.workspace.id, user_id=ctx.user.id, entity_type="job",
              entity_id=job.id, meta={"count": len(created)})
    ctx.db.commit()
    return UploadResult(created=[CandidateOut.model_validate(c) for c in created], skipped=skipped)


SORTS = {
    "score": lambda: (func.coalesce(Candidate.override_score, Candidate.score).desc().nulls_last(), Candidate.created_at),
    "newest": lambda: (Candidate.created_at.desc(),),
    "name": lambda: (Candidate.name, Candidate.created_at),
}


@router.get("/jobs/{job_id}/candidates", response_model=list[CandidateOut])
def list_candidates(
    job_id: uuid.UUID,
    min_score: float | None = Query(None, ge=0, le=100),
    max_score: float | None = Query(None, ge=0, le=100),
    must_haves_met: bool | None = None,
    decision: str | None = Query(None, pattern="^(none|shortlisted|rejected)$"),
    q: str | None = Query(None, max_length=100),
    sort: str = Query("score", pattern="^(score|newest|name)$"),
    ctx: Ctx = Depends(current_ctx),
):
    job = _get_job(ctx, job_id)
    final = func.coalesce(Candidate.override_score, Candidate.score)
    stmt = select(Candidate).where(Candidate.job_id == job.id)
    if min_score is not None:
        stmt = stmt.where(final >= min_score)
    if max_score is not None:
        stmt = stmt.where(final <= max_score)
    if must_haves_met is not None:
        stmt = stmt.where(Candidate.must_haves_met == must_haves_met)
    if decision:
        stmt = stmt.where(Candidate.decision == decision)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(func.lower(Candidate.name).like(like) | func.lower(Candidate.file_name).like(like))
    stmt = stmt.order_by(*SORTS[sort]())
    return [CandidateOut.model_validate(c) for c in ctx.db.execute(stmt).scalars()]


@router.get("/jobs/{job_id}/export.csv")
def export_csv(job_id: uuid.UUID, decision: str | None = Query(None, pattern="^(none|shortlisted|rejected)$"),
               ctx: Ctx = Depends(current_ctx)):
    job = _get_job(ctx, job_id)
    stmt = select(Candidate).where(Candidate.job_id == job.id)
    if decision:
        stmt = stmt.where(Candidate.decision == decision)
    stmt = stmt.order_by(*SORTS["score"]())
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Rank", "Name", "Email", "Phone", "Score", "AI score", "Override reason", "Must-haves met",
                "Years of experience", "Matched skills", "Missing must-haves", "Strengths", "Gaps", "Decision",
                "Notes", "File"])
    rank = 0
    for c in ctx.db.execute(stmt).scalars():
        rank += 1
        ex = c.explanation or {}
        w.writerow([rank, _safe(c.name), _safe(c.email), _safe(c.phone),
                    "" if c.final_score is None else round(c.final_score, 1),
                    "" if c.score is None else round(c.score, 1), _safe(c.override_reason),
                    "yes" if c.must_haves_met else "no", (c.profile or {}).get("total_years_experience", ""),
                    _safe(", ".join(ex.get("matched_skills", []))), _safe(", ".join(ex.get("missing_skills", []))),
                    _safe("; ".join(ex.get("strengths", []))), _safe("; ".join(ex.get("gaps", []))),
                    c.decision, _safe(c.notes), _safe(c.file_name)])
    audit(ctx.db, "job.export", workspace_id=ctx.workspace.id, user_id=ctx.user.id, entity_type="job", entity_id=job.id)
    ctx.db.commit()
    fname = "".join(ch if ch.isalnum() else "-" for ch in (job.title or "job"))[:60].strip("-") or "job"
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{fname}-candidates.csv"'})


def _safe(value) -> str:
    """Stop spreadsheet formula injection from resume content."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/candidates/{cand_id}", response_model=CandidateDetailOut)
def get_candidate(cand_id: uuid.UUID, ctx: Ctx = Depends(current_ctx)):
    return CandidateDetailOut.model_validate(_get_candidate(ctx, cand_id))


@router.patch("/candidates/{cand_id}", response_model=CandidateDetailOut)
def update_candidate(cand_id: uuid.UUID, body: CandidatePatch, ctx: Ctx = Depends(current_ctx)):
    c = _get_candidate(ctx, cand_id)
    if body.decision is not None:
        c.decision = body.decision
    if body.notes is not None:
        c.notes = body.notes
    if body.clear_override:
        c.override_score = None
        c.override_reason = ""
    elif body.override_score is not None:
        if not (body.override_reason or "").strip():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Please give a reason for changing the score.")
        c.override_score = body.override_score
        c.override_reason = body.override_reason.strip()
    audit(ctx.db, "candidate.update", workspace_id=ctx.workspace.id, user_id=ctx.user.id, entity_type="candidate",
          entity_id=c.id, meta=body.model_dump(exclude={"notes", "override_reason"}, exclude_none=True))
    ctx.db.commit()
    return CandidateDetailOut.model_validate(c)


@router.post("/candidates/{cand_id}/retry", response_model=CandidateOut)
def retry_candidate(cand_id: uuid.UUID, ctx: Ctx = Depends(current_ctx)):
    c = _get_candidate(ctx, cand_id)
    if c.status == "failed":
        c.status = "queued"
        c.error = None
        queue.enqueue(ctx.db, "parse_candidate", {"candidate_id": str(c.id)})
        ctx.db.commit()
    return CandidateOut.model_validate(c)


@router.get("/candidates/{cand_id}/file")
def candidate_file(cand_id: uuid.UUID, ctx: Ctx = Depends(current_ctx)):
    c = _get_candidate(ctx, cand_id)
    data = get_storage().get(c.file_key)
    safe_name = "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in c.file_name)
    return StreamingResponse(io.BytesIO(data), media_type=c.content_type,
                             headers={"Content-Disposition": f'inline; filename="{safe_name}"',
                                      "X-Content-Type-Options": "nosniff"})


@router.delete("/candidates/{cand_id}", response_model=MessageOut)
def delete_candidate(cand_id: uuid.UUID, ctx: Ctx = Depends(current_ctx)):
    c = _get_candidate(ctx, cand_id)
    get_storage().delete(c.file_key)
    audit(ctx.db, "candidate.delete", workspace_id=ctx.workspace.id, user_id=ctx.user.id, entity_type="candidate",
          entity_id=c.id)
    ctx.db.delete(c)
    ctx.db.commit()
    return MessageOut(message="Candidate and resume deleted.")
