# HireLens

AI hiring intelligence for technical recruiters and HR teams. Paste a job description, upload resumes,
and get a ranked shortlist where every score is explained: which must-have skills a candidate has,
what is missing, and how their experience compares.

This is **Phase 1 (Match)** of the plan: accounts, JD scanning, resume parsing, explainable scoring,
shortlisting and export. Later phases add a hiring pipeline, interviews, and analytics.

## What Phase 1 does

- **Accounts:** sign up, sign in, email verification, password reset, delete account and all data.
  Every user gets a workspace (ready for teammates in Phase 2).
- **JD scanning:** paste a JD or upload PDF/DOCX/TXT. AI extracts must-have skills, nice-to-haves,
  minimum years, education, location and work mode. The recruiter can edit all of it.
- **Resume parsing:** bulk upload (PDF, DOCX, TXT; up to 50 files per batch, 5 MB each). Resumes are
  read in the background; duplicates are skipped (same file) or flagged (same email).
- **Scoring:** 0 to 100, a weighted mix of must-have skills, experience, nice-to-haves, overall fit and
  education. Each part shows its points, matched and missing skills. Weights are adjustable per job and
  changes re-score everyone instantly. A requirement written `Django / FastAPI` is met by either.
- **Review:** filter and sort, shortlist or reject, private notes, override a score (a reason is required),
  view the original resume, export all or shortlisted candidates to CSV.
- **Guard rails:** the AI only *extracts* facts; the score is computed by our own code, so it is
  consistent and cannot be talked up by text hidden in a resume. Names, contact details and photos are
  never used in scoring. Free-plan monthly limits, an audit log, and rate limits on sign-in endpoints.

## How it is built

```
Browser ──► CloudFront ──/*──────► S3 (React web app)
                      └─/api/*──► Load balancer ──► API (FastAPI, ECS Fargate)
API + worker (ECS Fargate) ──► RDS PostgreSQL · S3 (resumes, encrypted) · Bedrock (Claude, Titan embeddings) · SES
```

| Part | Tech | Folder |
|---|---|---|
| API | Python 3.13, FastAPI, SQLAlchemy 2, Alembic | `backend/app` |
| Background worker | Same code, `python -m app.worker`; a PostgreSQL queue (`FOR UPDATE SKIP LOCKED`) with retries | `backend/app/worker.py` |
| AI extraction | Claude on Amazon Bedrock with structured JSON output; rule-based extractor for dev, tests and fallback | `backend/app/services/ai.py`, `heuristics.py` |
| Scoring | Transparent weighted formula | `backend/app/services/scoring.py` |
| Web app | React 19, TypeScript, Vite | `frontend/` |
| Infrastructure | AWS CDK (Python) | `infra/` |

## Run it locally

You need Python 3.12+, Node 22 and PostgreSQL 16 (or Docker).

```bash
# 1. Database + API (the worker runs inside the API process in dev)
docker compose up --build            # API on http://localhost:8000

# or without Docker, with a local PostgreSQL:
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                 # edit the database URL if needed
alembic upgrade head
uvicorn app.main:app --reload

# 2. Web app (proxies /api to localhost:8000)
cd frontend
npm install
npm run dev                          # open http://localhost:5173
```

In development, emails (verification, password reset) are printed in the API log, and the rule-based
extractor is used so no AWS account is needed. To try Claude locally, set `HIRELENS_AI_PROVIDER=bedrock`
and have AWS credentials with Bedrock access.

API docs (dev only): http://localhost:8000/api/docs

## Tests

```bash
cd backend
createdb hirelens_test               # once
python -m pytest -q                  # 21 tests: scoring, extraction, API end to end, isolation, limits
```

CI (`.github/workflows/ci.yml`) runs the backend tests, builds the web app and synthesizes the AWS stack.

## Deploy to AWS

Prerequisites: an AWS account, AWS CLI signed in, Docker running, Node 22 (for the CDK CLI), and in the
Bedrock console **model access enabled** for the Claude model and `amazon.titan-embed-text-v2:0` in your region.

```bash
# Build the web app first; the stack uploads frontend/dist
cd frontend && npm ci && npm run build && cd ..

cd infra
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
npx aws-cdk bootstrap                # once per account/region
npx aws-cdk deploy                   # prints AppUrl, e.g. https://dxxxx.cloudfront.net

# Deploy once more with the real URL so email links point to it:
npx aws-cdk deploy -c appUrl=https://dxxxx.cloudfront.net
```

Settings are in `infra/cdk.json` (or pass `-c key=value`):

| Setting | Default | Meaning |
|---|---|---|
| `region` | `ap-south-1` (Mumbai) | Where everything runs |
| `appUrl` | empty | Public URL used in emails (CloudFront URL or your domain) |
| `bedrockModelId` | `anthropic.claude-opus-5-5` | Claude model for extraction |
| `bedrockRegion` | same as `region` | Use if the model is not offered in your region |
| `emailFrom` | empty (emails go to logs) | A verified SES sender, e.g. `HireLens <no-reply@yourdomain.com>` |
| `requireEmailVerification` | `false` | Turn on once SES is out of sandbox |
| `envName` | `prod` | `prod` keeps the database and resume bucket on stack deletion |

Rough monthly cost at launch (one API task, one worker, db.t4g.micro, light traffic): about USD 60 to 90
plus Bedrock usage. There is no NAT gateway; tasks run in public subnets behind security groups.

## Before going public (checklist)

- [ ] Custom domain with an ACM certificate on CloudFront; set `appUrl` to it.
- [ ] SES: verify the domain, request production access, set `emailFrom`, turn on `requireEmailVerification`.
- [ ] Have a lawyer review `frontend/src/pages/Legal.tsx` (privacy policy and terms are starter drafts).
- [ ] Lock the load balancer to CloudFront only (CloudFront prefix list on its security group, or a secret origin header).
- [ ] Add AWS WAF rate rules on CloudFront for sign-up and sign-in.
- [ ] Set a monthly AWS budget alarm, and watch Bedrock spend per resume.

## Known limits of Phase 1

- Scanned (image-only) PDFs are not read yet (no OCR).
- Google sign-in is not in yet; email and password only.
- One user per workspace in the UI (the data model supports teams for Phase 2).
- The in-memory rate limiter is per container; use WAF as traffic grows.

## Configuration reference (API and worker)

All settings are environment variables prefixed `HIRELENS_`; see `backend/app/config.py`.
