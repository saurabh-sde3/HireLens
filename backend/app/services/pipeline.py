"""Background processing: parse JDs, parse resumes, score candidates."""
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Candidate, Job
from app.services import ai, scoring
from app.services.storage import get_storage
from app.services.text_extract import UnsupportedFile, extract_text

log = logging.getLogger("hirelens.pipeline")


class PermanentError(Exception):
    """An error retrying will not fix (bad file, no text)."""


def _with_fallback(fn_ai, fn_fallback, final_attempt: bool):
    try:
        return fn_ai()
    except ai.AIError as e:
        if not final_attempt:
            raise
        log.warning("AI failed on the final attempt, using rule-based extraction: %s", e)
        return fn_fallback()


def parse_job(db: Session, job_id: str, final_attempt: bool = True) -> None:
    job = db.get(Job, uuid.UUID(job_id))
    if job is None:
        return
    provider = ai.get_provider()
    fallback = ai.HeuristicProvider()
    raw = _with_fallback(lambda: provider.extract_jd(job.jd_text, job.title),
                         lambda: fallback.extract_jd(job.jd_text, job.title), final_attempt)
    profile = ai.clean_jd_profile(raw)
    job.profile = profile
    if not job.title:
        job.title = profile["title"] or "Untitled job"
    job.embedding = provider.embed(job.jd_text)
    job.status = "ready"
    job.error = None
    db.commit()
    rescore_job(db, job)


def fail_job(db: Session, job_id: str, error: str) -> None:
    job = db.get(Job, uuid.UUID(job_id))
    if job:
        job.status = "failed"
        job.error = error[:1000]
        db.commit()


def parse_candidate(db: Session, candidate_id: str, final_attempt: bool = True) -> None:
    cand = db.get(Candidate, uuid.UUID(candidate_id))
    if cand is None:
        return
    cand.status = "parsing"
    db.commit()

    if not cand.raw_text:
        try:
            data = get_storage().get(cand.file_key)
            text = extract_text(cand.file_name, data)
        except UnsupportedFile as e:
            raise PermanentError(str(e)) from e
        except Exception as e:  # corrupt PDFs etc.
            raise PermanentError(f"Could not read this file: {e}") from e
        if len(text) < 40:
            raise PermanentError("No readable text found. Scanned image PDFs are not supported yet.")
        cand.raw_text = text
        db.commit()

    provider = ai.get_provider()
    fallback = ai.HeuristicProvider()
    raw = _with_fallback(lambda: provider.extract_resume(cand.raw_text),
                         lambda: fallback.extract_resume(cand.raw_text), final_attempt)
    profile = ai.clean_resume_profile(raw)
    cand.profile = profile
    cand.name = profile["name"] or cand.file_name.rsplit(".", 1)[0]
    cand.email = profile["email"]
    cand.phone = profile["phone"]
    cand.embedding = provider.embed(ai.redact_pii(cand.raw_text))

    if cand.email:
        dup = db.execute(
            select(Candidate.id).where(Candidate.job_id == cand.job_id, Candidate.id != cand.id,
                                       Candidate.email == cand.email, Candidate.duplicate_of.is_(None))
            .order_by(Candidate.created_at).limit(1)
        ).scalar_one_or_none()
        cand.duplicate_of = dup

    cand.status = "parsed"
    cand.error = None
    db.commit()

    job = db.get(Job, cand.job_id)
    if job and job.status == "ready":
        score_one(job, cand)
        db.commit()


def fail_candidate(db: Session, candidate_id: str, error: str) -> None:
    cand = db.get(Candidate, uuid.UUID(candidate_id))
    if cand:
        cand.status = "failed"
        cand.error = error[:1000]
        db.commit()


def score_one(job: Job, cand: Candidate) -> None:
    result = scoring.score_candidate(job.profile or {}, job.weights, cand.profile or {}, cand.raw_text,
                                     job_text=job.jd_text, job_embedding=job.embedding,
                                     cand_embedding=cand.embedding)
    cand.score = result["score"]
    cand.score_breakdown = result["breakdown"]
    cand.explanation = result["explanation"]
    cand.must_haves_met = result["must_haves_met"]
    cand.status = "scored"


def rescore_job(db: Session, job: Job) -> int:
    """Re-score every parsed candidate of a job (fast: no AI calls)."""
    cands = db.execute(
        select(Candidate).where(Candidate.job_id == job.id, Candidate.status.in_(["parsed", "scored"]))
    ).scalars().all()
    for c in cands:
        score_one(job, c)
    db.commit()
    return len(cands)


HANDLERS = {
    "parse_job": (lambda db, p, final: parse_job(db, p["job_id"], final),
                  lambda db, p, err: fail_job(db, p["job_id"], err)),
    "parse_candidate": (lambda db, p, final: parse_candidate(db, p["candidate_id"], final),
                        lambda db, p, err: fail_candidate(db, p["candidate_id"], err)),
}
