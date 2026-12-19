"""Rule-based extraction used in development, in tests, and as a fallback when
the AI service is unavailable. It needs no network access."""
import re
from datetime import date

from app.services.skills import find_skills_in_text, normalize_skills

EDU_LEVELS = {"none": 0, "diploma": 0.5, "bachelor": 1, "master": 2, "phd": 3}

_EDU_PATTERNS = [
    ("phd", r"\b(ph\.?\s?d|doctorate|doctoral)\b"),
    ("master", r"\b(master'?s?|m\.?\s?tech|m\.?\s?sc|m\.?\s?s\.?|mba|m\.?\s?e\.?|mca|post\s?graduate)\b"),
    ("bachelor", r"\b(bachelor'?s?|b\.?\s?tech|b\.?\s?sc|b\.?\s?e\.?|b\.?\s?s\.?|bca|undergraduate degree|graduate degree|degree in)\b"),
    ("diploma", r"\bdiploma\b"),
]

_NICE_HINT = re.compile(r"\b(nice[\s-]to[\s-]have|good[\s-]to[\s-]have|preferred|a plus|is a plus|bonus|desirable|optional)\b", re.I)
_MUST_HEAD = re.compile(r"\b(requirements?|required|must[\s-]have|qualifications?|what you('ll)? need|who you are|skills|mandatory|minimum)\b", re.I)
_NICE_HEAD = re.compile(r"\b(nice[\s-]to[\s-]have|good[\s-]to[\s-]have|preferred|bonus|desirable|plus)\b", re.I)
_OTHER_HEAD = re.compile(r"\b(about (us|the company)|benefits|perks|what we offer|why join|responsibilities|what you('ll)? do|role overview|about the role)\b", re.I)

_YEARS = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*(\d{1,2})\s*)?\+?\s*(?:years?|yrs?)", re.I)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?)?\d{3,5}[\s.-]?\d{3,5}")

_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_DATE = r"(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*,?\s*|(\d{1,2})\s*/\s*)?((?:19|20)\d{2})"
_RANGE = re.compile(_DATE + r"\s*(?:-|–|—|to|till|until)\s*(?:(present|current|now|today|date)|" + _DATE + r")", re.I)

_HEADING_LIKE = re.compile(r"^[A-Za-z][A-Za-z /&'()-]{1,60}:?$")


def _is_heading(line: str) -> bool:
    s = line.strip()
    return bool(_HEADING_LIKE.match(s)) and len(s.split()) <= 7


def education_level(text: str) -> str:
    """Lowest education level mentioned (for a JD this is the requirement)."""
    found = [lvl for lvl, pat in _EDU_PATTERNS if re.search(pat, text, re.I)]
    if not found:
        return "none"
    return min(found, key=lambda lvl: EDU_LEVELS[lvl])


def highest_education_level(text: str) -> str:
    found = [lvl for lvl, pat in _EDU_PATTERNS if re.search(pat, text, re.I)]
    if not found:
        return "none"
    return max(found, key=lambda lvl: EDU_LEVELS[lvl])


_SLASH_TERMS = re.compile(r"ci\s*/\s*cd|pl\s*/\s*sql|tcp\s*/\s*ip|a\s*/\s*b testing|i\s*/\s*o", re.I)


def _group_alternatives(line: str, skills: list[str]) -> list[str]:
    """'Django or FastAPI' -> one requirement 'Django / FastAPI' (either is enough).

    The line is split into clauses on 'and', ';' and '&'. Inside a clause that
    says 'or' (or uses '/'), the skills are alternatives.
    """
    if len(skills) < 2 or not re.search(r"\bor\b|/", _SLASH_TERMS.sub(" ", line), re.I):
        return skills
    out: list[str] = []
    placed: set[str] = set()
    for clause in re.split(r"\band\b|;|&", line, flags=re.I):
        in_clause = [sk for sk in skills if sk not in placed and find_skills_in_text(clause) and sk in find_skills_in_text(clause)]
        if not in_clause:
            continue
        placed.update(in_clause)
        if len(in_clause) > 1 and re.search(r"\bor\b|/", _SLASH_TERMS.sub(" ", clause), re.I):
            out.append(" / ".join(in_clause))
        else:
            out.extend(in_clause)
    out.extend(sk for sk in skills if sk not in placed)
    return out


def _dedupe(items: list[str]) -> list[str]:
    seen, out = set(), []
    for it in items:
        if it.lower() not in seen:
            seen.add(it.lower())
            out.append(it)
    return out


def parse_jd(text: str, title_hint: str = "") -> dict:
    lines = [ln.strip(" \t•*-–·") for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]

    title = title_hint.strip()
    if not title:
        for ln in lines[:6]:
            m = re.match(r"^(job\s*title|title|position|role)\s*[:\-]\s*(.+)$", ln, re.I)
            if m:
                title = m.group(2).strip()
                break
        if not title and lines:
            title = lines[0][:120]

    must: list[str] = []
    nice: list[str] = []
    neutral: list[str] = []
    mode = "neutral"
    for ln in lines:
        skills = find_skills_in_text(ln)
        if _is_heading(ln) and not skills:
            if _NICE_HEAD.search(ln):
                mode = "nice"
            elif _MUST_HEAD.search(ln):
                mode = "must"
            elif _OTHER_HEAD.search(ln):
                mode = "neutral"
            continue
        if not skills:
            continue
        skills = _group_alternatives(ln, skills)
        if _NICE_HINT.search(ln) or mode == "nice":
            nice.extend(skills)
        elif mode == "must":
            must.extend(skills)
        else:
            neutral.extend(skills)
    if not must:
        must, neutral = neutral, []
    must = _dedupe(must)
    taken = {p.lower() for m in must for p in m.split(" / ")}
    nice = [s for s in _dedupe(nice + neutral) if not any(p.lower() in taken for p in s.split(" / "))]

    min_years = 0.0
    for ln in lines:
        if re.search(r"experience|exp\b", ln, re.I):
            m = _YEARS.search(ln)
            if m:
                min_years = float(m.group(1))
                break

    location = ""
    m = re.search(r"^\s*location\s*[:\-]\s*(.+)$", text, re.I | re.M)
    if m:
        location = m.group(1).strip()[:120]

    lowered = text.lower()
    if "hybrid" in lowered:
        work_mode = "hybrid"
    elif re.search(r"\bremote\b", lowered):
        work_mode = "remote"
    elif re.search(r"\bon[\s-]?site\b|\bin[\s-]office\b", lowered):
        work_mode = "onsite"
    else:
        work_mode = "unspecified"

    responsibilities = [ln for ln in lines if re.match(r"^(design|build|develop|lead|own|write|work|collaborate|maintain|implement|drive|mentor|manage)\b", ln, re.I)][:10]

    return {
        "title": title,
        "must_have_skills": must,
        "nice_to_have_skills": nice,
        "min_years_experience": min_years,
        "education_level": education_level(text),
        "location": location,
        "work_mode": work_mode,
        "responsibilities": responsibilities,
        "summary": "",
        "source": "heuristic",
    }


def _month_index(mon: str | None, num: str | None, year: str) -> int:
    m = 1
    if mon:
        m = _MONTHS.get(mon[:3].lower(), 1)
    elif num:
        m = max(1, min(12, int(num)))
    return int(year) * 12 + (m - 1)


def experience_years_from_dates(text: str, today: date | None = None) -> tuple[float, list[dict]]:
    today = today or date.today()
    now_idx = today.year * 12 + today.month - 1
    intervals = []
    roles = []
    for line in text.splitlines():
        for m in _RANGE.finditer(line):
            start = _month_index(m.group(1), m.group(2), m.group(3))
            if m.group(4):
                end = now_idx
            else:
                end = _month_index(m.group(5), m.group(6), m.group(7))
            if end < start or start > now_idx or (end - start) > 50 * 12:
                continue
            intervals.append((start, min(end, now_idx)))
            label = _RANGE.sub("", line).strip(" |,-–—()")
            roles.append({"title": label[:120], "period": m.group(0).strip(),
                          "years": round((min(end, now_idx) - start + 1) / 12, 1)})
    if not intervals:
        return 0.0, []
    intervals.sort()
    merged = [list(intervals[0])]
    for s, e in intervals[1:]:
        if s <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    months = sum(e - s + 1 for s, e in merged)
    return round(months / 12, 1), roles


def parse_resume(text: str) -> dict:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    email_m = _EMAIL.search(text)
    email = email_m.group(0) if email_m else ""
    phone = ""
    for m in _PHONE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 10 <= len(digits) <= 13:
            phone = m.group(0).strip()
            break

    name = ""
    for ln in lines[:8]:
        if _EMAIL.search(ln) or re.search(r"resume|curriculum|vitae|profile|summary", ln, re.I):
            continue
        words = ln.split()
        if 2 <= len(words) <= 4 and all(re.match(r"^[A-Za-z][A-Za-z.'-]*$", w) for w in words):
            name = ln
            break

    explicit = 0.0
    for m in re.finditer(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:professional\s+|industry\s+|work\s+|total\s+)?experience", text, re.I):
        explicit = max(explicit, float(m.group(1)))
    dated, roles = experience_years_from_dates(text)
    years = dated if dated > 0 else explicit

    certs = [ln[:150] for ln in lines if re.search(r"\bcertifi(ed|cation)\b", ln, re.I)][:10]

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "location": "",
        "headline": "",
        "skills": find_skills_in_text(text),
        "total_years_experience": years,
        "roles": roles[:15],
        "highest_education_level": highest_education_level(text),
        "certifications": certs,
        "summary": "",
        "source": "heuristic",
    }
