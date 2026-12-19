import io

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app import worker
from tests.conftest import sample


def _docx_bytes(text: str) -> bytes:
    d = Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _pdf_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in text.splitlines():
        c.drawString(40, y, line)
        y -= 14
    c.save()
    return buf.getvalue()


def _create_job(client, auth, **extra):
    r = client.post("/api/jobs", headers=auth, data={"title": "Senior Backend Engineer", "jd_text": sample("jd_backend.txt").decode(), **extra})
    assert r.status_code == 201, r.text
    return r.json()


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_auth_flow(client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.routers.auth.send_email", lambda to, subj, body: sent.append((to, subj, body)))
    r = client.post("/api/auth/signup", json={"email": "A@Example.com", "password": "secret123", "full_name": "A"})
    assert r.status_code == 201
    assert sent and "verify-email?token=" in sent[0][2]
    assert client.post("/api/auth/signup", json={"email": "a@example.com", "password": "secret123"}).status_code == 409
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-pass"}).status_code == 401
    tok = client.post("/api/auth/login", json={"email": "a@example.com", "password": "secret123"}).json()["access_token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {tok}"}).json()
    assert me["email"] == "a@example.com" and me["email_verified"] is False and me["role"] == "admin"

    token = sent[0][2].split("token=")[1].split()[0]
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    me = client.get("/api/me", headers={"Authorization": f"Bearer {tok}"}).json()
    assert me["email_verified"] is True

    # password reset, and the link works only once
    sent.clear()
    client.post("/api/auth/forgot-password", json={"email": "a@example.com"})
    reset = sent[0][2].split("token=")[1].split()[0]
    assert client.post("/api/auth/reset-password", json={"token": reset, "new_password": "newsecret1"}).status_code == 200
    assert client.post("/api/auth/reset-password", json={"token": reset, "new_password": "another12"}).status_code == 400
    assert client.post("/api/auth/login", json={"email": "a@example.com", "password": "newsecret1"}).status_code == 200


def test_requires_login(client):
    assert client.get("/api/jobs").status_code == 401
    assert client.get("/api/jobs", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_end_to_end_scoring(client, auth):
    job = _create_job(client, auth)
    assert job["status"] == "parsing"
    worker.drain()
    job = client.get(f"/api/jobs/{job['id']}", headers=auth).json()
    assert job["status"] == "ready"
    assert "Python" in job["profile"]["must_have_skills"]

    files = [
        ("files", ("priya.pdf", _pdf_bytes(sample("resume_strong.txt").decode()), "application/pdf")),
        ("files", ("rahul.docx", _docx_bytes(sample("resume_partial.txt").decode()), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
        ("files", ("anita.txt", sample("resume_unrelated.txt"), "text/plain")),
        ("files", ("anita-copy.txt", sample("resume_unrelated.txt"), "text/plain")),
        ("files", ("photo.png", b"\x89PNG....", "image/png")),
    ]
    r = client.post(f"/api/jobs/{job['id']}/resumes", headers=auth, files=files)
    assert r.status_code == 201, r.text
    body = r.json()
    assert len(body["created"]) == 3
    reasons = {s["file_name"]: s["reason"] for s in body["skipped"]}
    assert "Already uploaded" in reasons["anita-copy.txt"]
    assert "Unsupported" in reasons["photo.png"]

    worker.drain()
    cands = client.get(f"/api/jobs/{job['id']}/candidates", headers=auth).json()
    assert [c["name"] for c in cands] == ["Priya Sharma", "Rahul Verma", "Anita Desai"]
    assert all(c["status"] == "scored" for c in cands)
    top = client.get(f"/api/candidates/{cands[0]['id']}", headers=auth).json()
    assert top["score"] >= 80 and top["must_haves_met"]
    assert top["score_breakdown"]["must_have"]["missing"] == []
    assert top["explanation"]["strengths"]

    # filters
    assert len(client.get(f"/api/jobs/{job['id']}/candidates?min_score=50", headers=auth).json()) == 1
    assert len(client.get(f"/api/jobs/{job['id']}/candidates?must_haves_met=false", headers=auth).json()) == 2

    # editing requirements re-scores everyone straight away
    prof = job["profile"]
    prof["must_have_skills"] = ["Java", "Spring Boot", "MySQL"]
    r = client.patch(f"/api/jobs/{job['id']}", headers=auth, json={"profile": prof})
    assert r.status_code == 200
    cands = client.get(f"/api/jobs/{job['id']}/candidates", headers=auth).json()
    assert cands[0]["name"] == "Rahul Verma"

    # weights
    r = client.patch(f"/api/jobs/{job['id']}", headers=auth, json={"weights": {"must_have": 100, "experience": 0, "nice_to_have": 0, "fit": 0, "education": 0}})
    assert r.json()["weights"]["must_have"] == 100

    # shortlist, notes, override with reason
    cid = cands[1]["id"]
    assert client.patch(f"/api/candidates/{cid}", headers=auth, json={"override_score": 90}).status_code == 400
    r = client.patch(f"/api/candidates/{cid}", headers=auth,
                     json={"decision": "shortlisted", "notes": "Call Monday", "override_score": 90, "override_reason": "Strong referral"})
    assert r.status_code == 200
    assert r.json()["final_score"] == 90
    ranked = client.get(f"/api/jobs/{job['id']}/candidates", headers=auth).json()
    finals = [c["final_score"] for c in ranked]
    assert finals == sorted(finals, reverse=True) and 90 in finals

    # CSV export
    r = client.get(f"/api/jobs/{job['id']}/export.csv?decision=shortlisted", headers=auth)
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    lines = r.text.strip().splitlines()
    assert len(lines) == 2 and "Strong referral" in lines[1]

    # original file can be viewed
    r = client.get(f"/api/candidates/{cid}/file", headers=auth)
    assert r.status_code == 200 and len(r.content) > 100

    jobs = client.get("/api/jobs", headers=auth).json()
    assert jobs[0]["counts"] == {"total": 3, "processing": 0, "scored": 3, "failed": 0, "shortlisted": 1}


def test_resumes_uploaded_before_jd_is_ready_get_scored(client, auth):
    job = _create_job(client, auth)
    client.post(f"/api/jobs/{job['id']}/resumes", headers=auth,
                files=[("files", ("p.txt", sample("resume_strong.txt"), "text/plain"))])
    worker.drain()
    cands = client.get(f"/api/jobs/{job['id']}/candidates", headers=auth).json()
    assert cands[0]["status"] == "scored" and cands[0]["score"] is not None


def test_unreadable_file_fails_cleanly_and_can_retry(client, auth):
    job = _create_job(client, auth)
    client.post(f"/api/jobs/{job['id']}/resumes", headers=auth,
                files=[("files", ("broken.pdf", b"%PDF-1.4 not really a pdf", "application/pdf"))])
    worker.drain()
    c = client.get(f"/api/jobs/{job['id']}/candidates", headers=auth).json()[0]
    assert c["status"] == "failed" and c["error"]
    r = client.post(f"/api/candidates/{c['id']}/retry", headers=auth)
    assert r.json()["status"] == "queued"


def test_workspaces_are_isolated(client, auth):
    job = _create_job(client, auth)
    other = client.post("/api/auth/signup", json={"email": "other@example.com", "password": "secret123"}).json()
    h2 = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get(f"/api/jobs/{job['id']}", headers=h2).status_code == 404
    assert client.get("/api/jobs", headers=h2).json() == []
    assert client.delete(f"/api/jobs/{job['id']}", headers=h2).status_code == 404


def test_free_plan_limits(client, auth, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "free_jobs_per_month", 1)
    monkeypatch.setattr(get_settings(), "free_resumes_per_month", 2)
    job = _create_job(client, auth)
    r = client.post("/api/jobs", headers=auth, data={"jd_text": sample("jd_backend.txt").decode()})
    assert r.status_code == 402
    files = [("files", (f"r{i}.txt", sample("resume_strong.txt") + bytes(str(i), "ascii"), "text/plain")) for i in range(3)]
    body = client.post(f"/api/jobs/{job['id']}/resumes", headers=auth, files=files).json()
    assert len(body["created"]) == 2 and "limit" in body["skipped"][0]["reason"]


def test_jd_upload_as_file(client, auth):
    r = client.post("/api/jobs", headers=auth, files={"jd_file": ("jd.docx", _docx_bytes(sample("jd_backend.txt").decode()),
                                                             "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert r.status_code == 201, r.text
    worker.drain()
    job = client.get(f"/api/jobs/{r.json()['id']}", headers=auth).json()
    assert job["title"] == "Senior Backend Engineer (Python)"
    assert client.post("/api/jobs", headers=auth, data={"jd_text": "too short"}).status_code == 400


def test_delete_job_and_account(client, auth):
    job = _create_job(client, auth)
    client.post(f"/api/jobs/{job['id']}/resumes", headers=auth,
                files=[("files", ("p.txt", sample("resume_strong.txt"), "text/plain"))])
    worker.drain()
    assert client.delete(f"/api/jobs/{job['id']}", headers=auth).status_code == 200
    assert client.get(f"/api/jobs/{job['id']}", headers=auth).status_code == 404
    assert client.delete("/api/me", headers=auth).status_code == 200
    assert client.post("/api/auth/login", json={"email": "rec@example.com", "password": "secret123"}).status_code == 401


def test_csv_export_neutralises_formulas(client, auth):
    job = _create_job(client, auth)
    client.post(f"/api/jobs/{job['id']}/resumes", headers=auth,
                files=[("files", ("=HYPERLINK.txt", sample("resume_strong.txt"), "text/plain"))])
    worker.drain()
    text = client.get(f"/api/jobs/{job['id']}/export.csv", headers=auth).text
    assert "'=HYPERLINK.txt" in text
