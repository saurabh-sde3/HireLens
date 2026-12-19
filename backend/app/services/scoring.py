"""Transparent, rule-based scoring of a candidate profile against a job profile.

score = 100 * sum(weight_i * component_i) / sum(weight_i), over the components
that apply to the job (a job with no nice-to-have skills does not use that
component). Every component is between 0 and 1 and comes with the facts that
produced it, so the recruiter can see exactly why a candidate scored what they did.

Only skills, experience, education and the resume text (with contact details
removed) are used. Name, email, phone, photo, age and gender never reach this code.
"""
from app.services import ai
from app.services.heuristics import EDU_LEVELS
from app.services.skills import normalize_skill, text_mentions_skill

DEFAULT_WEIGHTS = {
    "must_have": 40,
    "experience": 20,
    "nice_to_have": 15,
    "fit": 15,
    "education": 10,
}

COMPONENT_LABELS = {
    "must_have": "Must-have skills",
    "experience": "Experience",
    "nice_to_have": "Nice-to-have skills",
    "fit": "Overall fit",
    "education": "Education",
}

# Raw similarity is rescaled so a typical good match lands near 1.0.
KEYWORD_SIM_RANGE = (0.05, 0.40)
EMBED_SIM_RANGE = (0.20, 0.70)


def clean_weights(weights: dict | None) -> dict:
    out = dict(DEFAULT_WEIGHTS)
    for k, v in (weights or {}).items():
        if k in out:
            try:
                out[k] = max(0.0, min(100.0, float(v)))
            except (TypeError, ValueError):
                pass
    return out


def _rescale(x: float, lo: float, hi: float) -> float:
    return max(0.0, min(1.0, (x - lo) / (hi - lo)))


def _has(skill: str, have: set[str], resume_text: str) -> bool:
    return normalize_skill(skill).lower() in have or bool(resume_text and text_mentions_skill(resume_text, skill))


def _match_skills(required: list[str], cand_skills: list[str], resume_text: str) -> tuple[list[str], list[str]]:
    """A requirement written 'A / B' is met by either A or B."""
    have = {normalize_skill(s).lower() for s in cand_skills}
    matched, missing = [], []
    for req in required:
        options = [o for o in req.split(" / ") if o.strip()] or [req]
        hit = next((o for o in options if _has(o, have, resume_text)), None)
        if hit:
            matched.append(hit if len(options) > 1 else req)
        else:
            missing.append(req)
    return matched, missing


def score_candidate(job_profile: dict, weights: dict | None, cand_profile: dict, resume_text: str,
                    job_text: str = "", job_embedding: list[float] | None = None,
                    cand_embedding: list[float] | None = None) -> dict:
    w = clean_weights(weights)
    text = ai.redact_pii(resume_text or "")
    components: dict[str, dict] = {}

    must = job_profile.get("must_have_skills") or []
    if must:
        matched, missing = _match_skills(must, cand_profile.get("skills") or [], text)
        components["must_have"] = {
            "score": len(matched) / len(must),
            "detail": f"{len(matched)} of {len(must)} must-have skills",
            "matched": matched, "missing": missing,
        }

    nice = job_profile.get("nice_to_have_skills") or []
    if nice:
        matched, missing = _match_skills(nice, cand_profile.get("skills") or [], text)
        components["nice_to_have"] = {
            "score": len(matched) / len(nice),
            "detail": f"{len(matched)} of {len(nice)} nice-to-have skills",
            "matched": matched, "missing": missing,
        }

    req_years = float(job_profile.get("min_years_experience") or 0)
    cand_years = float(cand_profile.get("total_years_experience") or 0)
    if req_years > 0:
        s = 1.0 if cand_years >= req_years else (cand_years / req_years) ** 1.5
        detail = f"{cand_years:g} years (needs {req_years:g}+)"
        # Years in an unrelated field should not carry a candidate: experience
        # counts in proportion to how many must-have skills they have.
        relevance = components["must_have"]["score"] if "must_have" in components else 1.0
        factor = 0.5 + 0.5 * relevance
        if factor < 0.999:
            s *= factor
            detail += f", counted at {round(factor * 100)}% because only {round(relevance * 100)}% of must-have skills match"
        components["experience"] = {
            "score": s,
            "detail": detail,
            "candidate_years": cand_years, "required_years": req_years,
        }

    req_edu = job_profile.get("education_level") or "none"
    if req_edu != "none" and EDU_LEVELS.get(req_edu, 0) > 0:
        have = EDU_LEVELS.get(cand_profile.get("highest_education_level") or "none", 0)
        need = EDU_LEVELS[req_edu]
        s = 1.0 if have >= need else (0.5 if have >= need - 1 and have > 0 else 0.0)
        components["education"] = {
            "score": s,
            "detail": f"{cand_profile.get('highest_education_level') or 'not stated'} (needs {req_edu})",
        }

    if job_embedding and cand_embedding:
        sim = ai.cosine(job_embedding, cand_embedding)
        fit = _rescale(sim, *EMBED_SIM_RANGE)
        method = "semantic"
    else:
        sim = ai.keyword_similarity(job_text or " ".join(must + nice), text)
        fit = _rescale(sim, *KEYWORD_SIM_RANGE)
        method = "keyword"
    if job_text or job_embedding:
        components["fit"] = {"score": fit, "detail": f"{round(fit * 100)}% overall match to the JD ({method})",
                             "similarity": round(sim, 4), "method": method}

    total_w = sum(w[k] for k in components)
    total = 100 * sum(w[k] * c["score"] for k, c in components.items()) / total_w if total_w else 0.0

    for k, c in components.items():
        c["label"] = COMPONENT_LABELS[k]
        c["weight"] = w[k]
        c["score"] = round(c["score"], 4)
        c["points"] = round(100 * w[k] * c["score"] / total_w, 1) if total_w else 0.0

    must_ok = not components.get("must_have") or not components["must_have"]["missing"]
    return {
        "score": round(total, 1),
        "breakdown": components,
        "must_haves_met": must_ok,
        "explanation": explain(components, cand_profile),
    }


def explain(components: dict, cand_profile: dict) -> dict:
    strengths, gaps = [], []
    mh = components.get("must_have")
    if mh:
        if mh["matched"]:
            strengths.append("Has " + ", ".join(mh["matched"][:8]))
        if mh["missing"]:
            gaps.append("Missing must-haves: " + ", ".join(mh["missing"][:8]))
    ex = components.get("experience")
    if ex:
        if ex["candidate_years"] >= ex["required_years"]:
            if ex["score"] >= 0.75:
                strengths.append(f"{ex['candidate_years']:g} years of experience (needs {ex['required_years']:g}+)")
        else:
            gaps.append(f"Only {ex['candidate_years']:g} years of experience (needs {ex['required_years']:g}+)")
    nh = components.get("nice_to_have")
    if nh and nh["matched"]:
        strengths.append("Bonus skills: " + ", ".join(nh["matched"][:6]))
    ed = components.get("education")
    if ed and ed["score"] < 1:
        gaps.append("Education: " + ed["detail"])
    fit = components.get("fit")
    if fit and fit["score"] < 0.35:
        gaps.append("Resume content is not closely related to the JD")

    return {
        "strengths": strengths,
        "gaps": gaps,
        "summary": (cand_profile.get("summary") or "").strip(),
        "matched_skills": (mh or {}).get("matched", []) + (nh or {}).get("matched", []),
        "missing_skills": (mh or {}).get("missing", []),
    }
