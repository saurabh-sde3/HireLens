from app.services import heuristics, scoring
from app.services.ai import clean_jd_profile, clean_resume_profile
from app.services.skills import normalize_skill, text_mentions_skill
from tests.conftest import sample


def _jd():
    text = sample("jd_backend.txt").decode()
    return text, clean_jd_profile(heuristics.parse_jd(text))


def test_skill_normalisation():
    assert normalize_skill("postgres") == "PostgreSQL"
    assert normalize_skill("K8s") == "Kubernetes"
    assert normalize_skill("Some Niche Tool") == "Some Niche Tool"
    assert text_mentions_skill("We use Golang daily", "Go")
    assert not text_mentions_skill("Let's go to the market", "Go")


def test_jd_extraction():
    _, p = _jd()
    assert p["title"] == "Senior Backend Engineer (Python)"
    for s in ["Python", "Django / FastAPI", "PostgreSQL", "Redis", "AWS", "Docker"]:
        assert s in p["must_have_skills"], s
    for s in ["Kubernetes", "Kafka", "Terraform"]:
        assert s in p["nice_to_have_skills"], s
    assert p["min_years_experience"] == 5
    assert p["education_level"] == "bachelor"
    assert p["work_mode"] == "hybrid"
    assert p["location"].startswith("Bengaluru")


def test_resume_extraction():
    p = clean_resume_profile(heuristics.parse_resume(sample("resume_strong.txt").decode()))
    assert p["name"] == "Priya Sharma"
    assert p["email"] == "priya.sharma@example.com"
    assert p["total_years_experience"] >= 7
    assert p["highest_education_level"] == "bachelor"
    assert {"Python", "FastAPI", "PostgreSQL", "AWS"} <= set(p["skills"])


def test_ranking_and_explanations():
    jd_text, job = _jd()
    results = {}
    for f in ["resume_strong.txt", "resume_partial.txt", "resume_unrelated.txt"]:
        text = sample(f).decode()
        prof = clean_resume_profile(heuristics.parse_resume(text))
        results[f] = scoring.score_candidate(job, None, prof, text, job_text=jd_text)
    strong, partial, unrelated = (results[k]["score"] for k in ["resume_strong.txt", "resume_partial.txt", "resume_unrelated.txt"])
    assert strong > partial > unrelated
    assert strong >= 80
    assert unrelated <= 25
    assert results["resume_unrelated.txt"]["explanation"]["strengths"] == []
    s = results["resume_strong.txt"]
    assert s["must_haves_met"]
    assert s["breakdown"]["must_have"]["missing"] == []
    p = results["resume_partial.txt"]
    assert not p["must_haves_met"]
    assert "AWS" in p["explanation"]["missing_skills"]
    assert any("years" in g for g in p["explanation"]["gaps"])
    # points add up to the score
    assert abs(sum(c["points"] for c in s["breakdown"].values()) - s["score"]) < 0.5


def test_weights_change_score():
    jd_text, job = _jd()
    text = sample("resume_partial.txt").decode()
    prof = clean_resume_profile(heuristics.parse_resume(text))
    base = scoring.score_candidate(job, None, prof, text, job_text=jd_text)["score"]
    exp_heavy = scoring.score_candidate(job, {"must_have": 0, "experience": 100, "nice_to_have": 0, "fit": 0, "education": 0},
                                        prof, text, job_text=jd_text)["score"]
    assert exp_heavy != base


def test_contact_details_do_not_change_score():
    jd_text, job = _jd()
    text = sample("resume_strong.txt").decode()
    prof = clean_resume_profile(heuristics.parse_resume(text))
    a = scoring.score_candidate(job, None, prof, text, job_text=jd_text)["score"]
    text2 = text.replace("Priya Sharma", "John Smith").replace("priya.sharma@example.com", "john@example.org")
    prof2 = {**prof, "name": "John Smith", "email": "john@example.org"}
    b = scoring.score_candidate(job, None, prof2, text2, job_text=jd_text)["score"]
    assert a == b


def test_date_ranges_merge_overlaps():
    from datetime import date

    years, _ = heuristics.experience_years_from_dates(
        "Company A  Jan 2018 - Dec 2019\nCompany B  Jun 2019 - Dec 2020", today=date(2026, 1, 1))
    assert years == 3.0
