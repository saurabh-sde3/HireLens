import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Membership, User, Workspace
from app.security import read_token

bearer = HTTPBearer(auto_error=False)


@dataclass
class Ctx:
    user: User
    workspace: Workspace
    role: str
    db: Session


def current_ctx(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> Ctx:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    data = read_token(creds.credentials, "access")
    if not data:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    user = db.get(User, uuid.UUID(data["sub"]))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found")
    if get_settings().require_email_verification and not user.email_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Please verify your email first")
    m = db.execute(select(Membership).where(Membership.user_id == user.id).limit(1)).scalar_one_or_none()
    if m is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No workspace")
    return Ctx(user=user, workspace=m.workspace, role=m.role, db=db)
