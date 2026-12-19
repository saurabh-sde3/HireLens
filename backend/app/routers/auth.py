import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import Ctx, current_ctx
from app.ratelimit import limit
from app.models import AuditLog, Candidate, Job, Membership, User, Workspace
from app.schemas import EmailIn, LoginIn, MeOut, MessageOut, ResetIn, SignupIn, TokenIn, TokenOut, UsageOut
from app.security import access_token, hash_password, make_token, read_token, reset_token_valid, verify_password
from app.services.audit import audit
from app.services.email import send_email
from app.services.storage import get_storage

router = APIRouter(prefix="/api/auth", tags=["auth"])
me_router = APIRouter(prefix="/api/me", tags=["account"])


def _send_verification(user: User) -> None:
    s = get_settings()
    token = make_token(str(user.id), "verify", 60 * 48)
    link = f"{s.public_app_url}/verify-email?token={token}"
    send_email(user.email, "Verify your HireLens email",
               f"Hi {user.full_name or 'there'},\n\nConfirm your email to start using HireLens:\n{link}\n\n"
               "This link expires in 48 hours. If you did not sign up, ignore this email.")


@router.post("/signup", response_model=TokenOut | MessageOut, status_code=201)
def signup(body: SignupIn, request: Request, db: Session = Depends(get_db)):
    limit(request, "signup", 10, 3600)
    email = body.email.lower()
    if db.execute(select(User.id).where(User.email == email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(email=email, password_hash=hash_password(body.password), full_name=body.full_name.strip())
    ws = Workspace(name=body.company.strip() or (f"{body.full_name.strip()}'s workspace" if body.full_name.strip() else "My workspace"))
    db.add_all([user, ws])
    db.flush()
    db.add(Membership(user_id=user.id, workspace_id=ws.id, role="admin"))
    audit(db, "user.signup", workspace_id=ws.id, user_id=user.id)
    db.commit()
    _send_verification(user)
    if get_settings().require_email_verification:
        return MessageOut(message="Check your email for a link to verify your account.")
    return TokenOut(access_token=access_token(str(user.id)))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    limit(request, "login", 20, 300)
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    if get_settings().require_email_verification and not user.email_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Please verify your email first. We can send a new link.")
    return TokenOut(access_token=access_token(str(user.id)))


@router.post("/verify-email", response_model=TokenOut)
def verify_email(body: TokenIn, db: Session = Depends(get_db)):
    data = read_token(body.token, "verify")
    user = db.get(User, uuid.UUID(data["sub"])) if data else None
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link is invalid or has expired")
    user.email_verified = True
    db.commit()
    return TokenOut(access_token=access_token(str(user.id)))


@router.post("/resend-verification", response_model=MessageOut)
def resend_verification(body: EmailIn, request: Request, db: Session = Depends(get_db)):
    limit(request, "email", 5, 3600)
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if user and not user.email_verified:
        _send_verification(user)
    return MessageOut(message="If that account exists and is not verified, we sent a new link.")


@router.post("/forgot-password", response_model=MessageOut)
def forgot_password(body: EmailIn, request: Request, db: Session = Depends(get_db)):
    limit(request, "email", 5, 3600)
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if user:
        token = make_token(str(user.id), "reset", 60, user.password_hash)
        link = f"{get_settings().public_app_url}/reset-password?token={token}"
        send_email(user.email, "Reset your HireLens password",
                   f"Use this link to choose a new password:\n{link}\n\nIt expires in 1 hour. "
                   "If you did not ask for this, ignore this email.")
    return MessageOut(message="If an account exists for that email, we sent a reset link.")


@router.post("/reset-password", response_model=TokenOut)
def reset_password(body: ResetIn, db: Session = Depends(get_db)):
    data = read_token(body.token, "reset")
    user = db.get(User, uuid.UUID(data["sub"])) if data else None
    if user is None or not reset_token_valid(data, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link is invalid or has expired")
    user.password_hash = hash_password(body.new_password)
    user.email_verified = True  # they proved they own the inbox
    audit(db, "user.password_reset", user_id=user.id)
    db.commit()
    return TokenOut(access_token=access_token(str(user.id)))


def month_start() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def usage_for(db: Session, workspace_id) -> UsageOut:
    s = get_settings()
    start = month_start()
    jobs = db.execute(select(func.count(Job.id)).where(Job.workspace_id == workspace_id, Job.created_at >= start)).scalar_one()
    resumes = db.execute(select(func.count(Candidate.id)).where(Candidate.workspace_id == workspace_id,
                                                               Candidate.created_at >= start)).scalar_one()
    return UsageOut(jobs_this_month=jobs, jobs_limit=s.free_jobs_per_month,
                    resumes_this_month=resumes, resumes_limit=s.free_resumes_per_month)


@me_router.get("", response_model=MeOut)
def me(ctx: Ctx = Depends(current_ctx)):
    u, w = ctx.user, ctx.workspace
    return MeOut(id=u.id, email=u.email, full_name=u.full_name, email_verified=u.email_verified,
                 workspace_id=w.id, workspace_name=w.name, plan=w.plan, role=ctx.role,
                 usage=usage_for(ctx.db, w.id))


@me_router.delete("", response_model=MessageOut)
def delete_account(ctx: Ctx = Depends(current_ctx)):
    """Delete the user, their workspace (if they are its only member) and every file in it."""
    db = ctx.db
    ws = ctx.workspace
    members = db.execute(select(func.count(Membership.id)).where(Membership.workspace_id == ws.id)).scalar_one()
    if members <= 1:
        storage = get_storage()
        keys = db.execute(select(Candidate.file_key).where(Candidate.workspace_id == ws.id)).scalars().all()
        keys += [k for k in db.execute(select(Job.jd_file_key).where(Job.workspace_id == ws.id)).scalars().all() if k]
        for k in keys:
            storage.delete(k)
        db.execute(delete(AuditLog).where(AuditLog.workspace_id == ws.id))
        db.delete(ws)
    db.delete(ctx.user)
    db.commit()
    return MessageOut(message="Your account and data have been deleted.")
