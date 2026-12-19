"""Skill vocabulary and normalisation.

Skills are compared by canonical name, so "JS", "Javascript" and "JavaScript"
all match. The vocabulary covers common technical-hiring skills; skills the AI
extracts that are not in it are kept as-is (lower-cased).
"""
import re

# canonical name -> aliases (all lower case; the canonical name is always an alias of itself)
SKILL_ALIASES: dict[str, list[str]] = {
    # Languages
    "Python": ["python", "python3"],
    "Java": ["java", "core java", "java 8", "java 11", "java 17"],
    "JavaScript": ["javascript", "js", "ecmascript", "es6"],
    "TypeScript": ["typescript", "ts"],
    "Go": ["golang", "go lang"],
    "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp", "c sharp"],
    "C": ["c programming", "ansi c"],
    "Ruby": ["ruby"],
    "PHP": ["php"],
    "Kotlin": ["kotlin"],
    "Swift": ["swift"],
    "Scala": ["scala"],
    "Rust": ["rust", "rustlang"],
    "R": ["r programming", "r language"],
    "SQL": ["sql", "t-sql", "pl/sql", "plsql"],
    "Bash": ["bash", "shell scripting", "shell script", "unix shell"],
    # Backend frameworks
    "Django": ["django"],
    "Flask": ["flask"],
    "FastAPI": ["fastapi", "fast api"],
    "Spring Boot": ["spring boot", "springboot", "spring"],
    "Node.js": ["node.js", "nodejs", "node"],
    "Express": ["express", "express.js", "expressjs"],
    "NestJS": ["nestjs", "nest.js"],
    ".NET": [".net", "dotnet", "asp.net", ".net core"],
    "Ruby on Rails": ["rails", "ruby on rails", "ror"],
    "GraphQL": ["graphql"],
    "REST APIs": ["rest", "rest api", "rest apis", "restful", "restful apis", "restful services"],
    "gRPC": ["grpc"],
    "Microservices": ["microservices", "micro services", "microservice architecture"],
    # Frontend
    "React": ["react", "react.js", "reactjs"],
    "Next.js": ["next.js", "nextjs"],
    "Angular": ["angular", "angularjs"],
    "Vue.js": ["vue", "vue.js", "vuejs"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3", "sass", "scss"],
    "Redux": ["redux"],
    "Tailwind CSS": ["tailwind", "tailwindcss", "tailwind css"],
    # Mobile
    "Android": ["android"],
    "iOS": ["ios"],
    "React Native": ["react native"],
    "Flutter": ["flutter"],
    # Data stores
    "PostgreSQL": ["postgresql", "postgres", "psql"],
    "MySQL": ["mysql"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Elasticsearch": ["elasticsearch", "elastic search", "opensearch"],
    "DynamoDB": ["dynamodb"],
    "Cassandra": ["cassandra"],
    "Oracle Database": ["oracle", "oracle db", "oracle database"],
    "SQL Server": ["sql server", "mssql", "ms sql"],
    "Snowflake": ["snowflake"],
    # Cloud and DevOps
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure", "microsoft azure"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Docker": ["docker", "containers", "containerization"],
    "Kubernetes": ["kubernetes", "k8s", "eks", "aks", "gke"],
    "Terraform": ["terraform"],
    "Ansible": ["ansible"],
    "Jenkins": ["jenkins"],
    "CI/CD": ["ci/cd", "cicd", "ci cd", "continuous integration", "continuous delivery", "continuous deployment"],
    "GitHub Actions": ["github actions"],
    "Git": ["git", "github", "gitlab", "bitbucket"],
    "Linux": ["linux", "unix"],
    "AWS Lambda": ["lambda", "aws lambda", "serverless"],
    "Kafka": ["kafka", "apache kafka"],
    "RabbitMQ": ["rabbitmq"],
    "Prometheus": ["prometheus"],
    "Grafana": ["grafana"],
    # Data and ML
    "Machine Learning": ["machine learning", "ml"],
    "Deep Learning": ["deep learning"],
    "NLP": ["nlp", "natural language processing"],
    "LLMs": ["llm", "llms", "large language models", "generative ai", "genai"],
    "TensorFlow": ["tensorflow"],
    "PyTorch": ["pytorch"],
    "scikit-learn": ["scikit-learn", "sklearn"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "Spark": ["spark", "apache spark", "pyspark"],
    "Airflow": ["airflow", "apache airflow"],
    "Data Engineering": ["data engineering", "etl", "data pipelines"],
    "Power BI": ["power bi", "powerbi"],
    "Tableau": ["tableau"],
    # Practices
    "System Design": ["system design", "distributed systems", "scalable systems"],
    "Data Structures and Algorithms": ["data structures", "algorithms", "dsa"],
    "Unit Testing": ["unit testing", "pytest", "junit", "jest", "tdd", "test driven development"],
    "Agile": ["agile", "scrum", "kanban"],
    "Security": ["application security", "owasp", "security"],
    "Leadership": ["team lead", "leadership", "mentoring", "people management"],
    "Communication": ["communication", "stakeholder management"],
    # Recruiting / HR (for non-engineering roles too)
    "Technical Recruiting": ["technical recruiting", "tech recruiting", "it recruitment"],
    "Sourcing": ["sourcing", "talent sourcing", "boolean search"],
    "ATS": ["ats", "applicant tracking system"],
}

_ALIAS_TO_CANON: dict[str, str] = {}
for canon, aliases in SKILL_ALIASES.items():
    _ALIAS_TO_CANON[canon.lower()] = canon
    for a in aliases:
        _ALIAS_TO_CANON[a] = canon

# Aliases that are ordinary English words or too short to trust in free text.
# They still normalise when the AI lists them explicitly as skills.
_AMBIGUOUS_IN_TEXT = {"go", "c", "r", "ts", "js", "ml", "rest", "node", "spring", "express", "swift",
                      "rust", "ios", "lambda", "security", "communication", "leadership", "containers",
                      "agile", "kanban", "ats", "sourcing", "oracle", "unix", "git"}
# A few of those are safe when they appear with clear context, e.g. "Go (Golang)" is handled by "golang".
_SAFE_SHORT = {"js", "ts", "ml", "git", "ios", "unix", "agile", "scrum", "rest"}


def normalize_skill(name: str) -> str:
    key = re.sub(r"\s+", " ", name.strip().lower())
    key = key.strip(" .,;:-")
    if not key:
        return ""
    if key in _ALIAS_TO_CANON:
        return _ALIAS_TO_CANON[key]
    return name.strip()


def normalize_skills(names: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for n in names:
        c = normalize_skill(n)
        if c and c.lower() not in seen:
            seen[c.lower()] = c
    return list(seen.values())


def _alias_pattern(alias: str) -> re.Pattern:
    # word-ish boundaries that also work for c++, c#, .net, node.js
    return re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9+#])", re.IGNORECASE)


_PATTERNS: list[tuple[str, str, re.Pattern]] = [
    (alias, canon, _alias_pattern(alias)) for alias, canon in _ALIAS_TO_CANON.items()
]


def find_skills_in_text(text: str, include_ambiguous: bool = False) -> list[str]:
    """Return canonical skills mentioned in free text."""
    found: dict[str, str] = {}
    for alias, canon, pat in _PATTERNS:
        if alias in _AMBIGUOUS_IN_TEXT and alias not in _SAFE_SHORT and not include_ambiguous:
            continue
        if pat.search(text):
            found[canon.lower()] = canon
    return list(found.values())


def text_mentions_skill(text: str, skill: str) -> bool:
    """True if the text mentions the skill under any of its aliases."""
    canon = normalize_skill(skill)
    aliases = SKILL_ALIASES.get(canon)
    candidates = [canon.lower()] + (aliases or [])
    for a in candidates:
        if a in _AMBIGUOUS_IN_TEXT and a not in _SAFE_SHORT and len(candidates) > 1:
            continue
        if _alias_pattern(a).search(text):
            return True
    return False


def normalize_requirement(req: str) -> str:
    """A requirement can list alternatives: 'django / fastapi' -> 'Django / FastAPI'."""
    parts = [normalize_skill(p) for p in re.split(r"\s+/\s+|\s+or\s+", req.strip()) if p.strip()]
    return " / ".join(normalize_skills(parts))


def normalize_requirements(reqs: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for r in reqs:
        n = normalize_requirement(r)
        if n and n.lower() not in seen:
            seen[n.lower()] = n
    return list(seen.values())
