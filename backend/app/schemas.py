from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=200)
    company: str = Field(default="", max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str


class ResetIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class MessageOut(BaseModel):
    message: str


class UsageOut(BaseModel):
    jobs_this_month: int
    jobs_limit: int
    resumes_this_month: int
    resumes_limit: int


class MeOut(BaseModel):
    id: UUID
    email: str
    full_name: str
    email_verified: bool
    workspace_id: UUID
    workspace_name: str
    plan: str
    role: str
    usage: UsageOut


class JobProfile(BaseModel):
    title: str = ""
    must_have_skills: list[str] = []
    nice_to_have_skills: list[str] = []
    min_years_experience: float = 0
    education_level: Literal["none", "diploma", "bachelor", "master", "phd"] = "none"
    location: str = ""
    work_mode: Literal["onsite", "hybrid", "remote", "unspecified"] = "unspecified"
    responsibilities: list[str] = []
    summary: str = ""


class Weights(BaseModel):
    must_have: float = Field(40, ge=0, le=100)
    experience: float = Field(20, ge=0, le=100)
    nice_to_have: float = Field(15, ge=0, le=100)
    fit: float = Field(15, ge=0, le=100)
    education: float = Field(10, ge=0, le=100)


class JobCounts(BaseModel):
    total: int = 0
    processing: int = 0
    scored: int = 0
    failed: int = 0
    shortlisted: int = 0


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    status: str
    error: str | None
    jd_text: str
    profile: dict
    weights: dict
    created_at: datetime
    updated_at: datetime
    counts: JobCounts = JobCounts()


class JobPatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    profile: JobProfile | None = None
    weights: Weights | None = None


class CandidateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    job_id: UUID
    file_name: str
    status: str
    error: str | None
    name: str
    email: str
    phone: str
    score: float | None
    final_score: float | None
    override_score: float | None
    override_reason: str
    must_haves_met: bool
    decision: str
    notes: str
    duplicate_of: UUID | None
    created_at: datetime


class CandidateDetailOut(CandidateOut):
    profile: dict
    score_breakdown: dict
    explanation: dict


class CandidatePatch(BaseModel):
    decision: Literal["none", "shortlisted", "rejected"] | None = None
    notes: str | None = Field(default=None, max_length=5000)
    override_score: float | None = Field(default=None, ge=0, le=100)
    clear_override: bool = False
    override_reason: str | None = Field(default=None, max_length=1000)


class UploadResult(BaseModel):
    created: list[CandidateOut]
    skipped: list[dict]
