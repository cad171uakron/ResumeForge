from __future__ import annotations

import re
from collections.abc import Iterable


# This vocabulary is intentionally transparent and deterministic. It is not an
# assertion that a candidate has a skill; it only helps recognize terms that
# appear in source evidence or a job description.
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "Active Directory": ("active directory", "azure ad", "microsoft entra id"),
    "Agile": ("agile", "scrum", "kanban"),
    "AWS": ("aws", "amazon web services"),
    "Azure": ("azure", "microsoft azure"),
    "C": ("c programming",),
    "C#": ("c#", "c sharp"),
    "C++": ("c++", "cpp"),
    "CI/CD": ("ci/cd", "continuous integration", "continuous delivery"),
    "CSS": ("css", "css3"),
    "DAX": ("dax", "data analysis expressions"),
    "Docker": ("docker", "containerization", "containers"),
    "Django": ("django",),
    "Excel": ("excel", "microsoft excel", "ms excel"),
    "FastAPI": ("fastapi",),
    "Figma": ("figma",),
    "Git": ("git", "github", "gitlab", "bitbucket"),
    "Google Cloud": ("google cloud", "gcp"),
    "HTML": ("html", "html5"),
    "Java": ("java",),
    "JavaScript": ("javascript", "js", "ecmascript"),
    "Jira": ("jira",),
    "Kubernetes": ("kubernetes", "k8s"),
    "Linux": ("linux", "unix"),
    "Looker": ("looker",),
    "Machine Learning": ("machine learning", "ml modeling"),
    "Microsoft 365": ("microsoft 365", "office 365", "m365"),
    "MongoDB": ("mongodb", "mongo"),
    "MySQL": ("mysql",),
    "Node.js": ("node.js", "nodejs"),
    "NumPy": ("numpy",),
    "Pandas": ("pandas",),
    "PostgreSQL": ("postgresql", "postgres"),
    "Power BI": ("power bi", "powerbi"),
    "PowerShell": ("powershell",),
    "Python": ("python",),
    "React": ("react", "react.js", "reactjs"),
    "REST APIs": ("rest api", "rest apis", "restful api", "restful services"),
    "Salesforce": ("salesforce",),
    "ServiceNow": ("servicenow",),
    "SIEM": ("siem", "security information and event management"),
    "Snowflake": ("snowflake",),
    "SQL": ("sql", "structured query language"),
    "SQL Server": ("sql server", "mssql"),
    "Tableau": ("tableau",),
    "Terraform": ("terraform",),
    "TypeScript": ("typescript",),
    "Windows": ("windows", "windows server"),
    "ETL": ("etl", "extract transform load", "data pipeline", "data pipelines"),
    "Data Analysis": ("data analysis", "analytics", "data analytics"),
    "Data Visualization": (
        "data visualization",
        "data visualisation",
        "dashboards",
        "dashboarding",
    ),
    "Project Management": ("project management", "program management"),
    "Technical Support": (
        "technical support",
        "it support",
        "help desk",
        "service desk",
    ),
    "Testing": ("software testing", "unit testing", "quality assurance", "qa"),
}

SOFT_SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "Communication": (
        "communication",
        "communicate",
        "written and verbal",
        "presentation skills",
    ),
    "Collaboration": (
        "collaboration",
        "collaborate",
        "teamwork",
        "cross-functional",
        "cross functional",
    ),
    "Leadership": ("leadership", "lead teams", "mentoring", "mentor"),
    "Problem Solving": (
        "problem solving",
        "problem-solving",
        "troubleshooting",
        "analytical thinking",
    ),
    "Attention to Detail": (
        "attention to detail",
        "detail-oriented",
        "detail oriented",
    ),
    "Time Management": (
        "time management",
        "prioritize",
        "prioritization",
        "multiple priorities",
    ),
    "Adaptability": ("adaptability", "adaptable", "flexible", "ambiguity"),
    "Stakeholder Management": (
        "stakeholder management",
        "stakeholder communication",
        "stakeholder needs",
        "business partners",
    ),
}

RELATED_CONCEPTS: dict[str, set[str]] = {
    "communication": {"documentation", "present", "presentation", "stakeholder"},
    "collaboration": {"team", "cross functional", "stakeholder"},
    "leadership": {"managed", "led", "mentored", "supervised"},
    "project management": {"project", "planned", "coordinated", "delivered"},
    "etl": {"pipeline", "transform", "extract", "load", "data processing"},
    "data visualization": {"dashboard", "reporting", "kpi", "charts"},
    "problem solving": {"resolved", "diagnosed", "troubleshooting", "debugged"},
    "technical support": {"users", "issues", "tickets", "service desk"},
    "testing": {"validated", "verification", "test", "quality"},
}

_CANONICAL_BY_ALIAS = {
    alias.casefold(): canonical
    for canonical, aliases in SKILL_ALIASES.items()
    for alias in (canonical, *aliases)
}


def normalize_text(value: str) -> str:
    value = value.casefold().replace("&", " and ")
    value = re.sub(r"[^a-z0-9+#./]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def contains_negation(value: str) -> bool:
    normalized = normalize_text(value)
    return bool(
        re.search(
            r"\b(?:not|never|without|lacks?|lacking|"
            r"no\s+(?:experience|knowledge|exposure|proficiency))\b",
            normalized,
        )
    )


def canonicalize_skill(value: str) -> str:
    normalized = normalize_text(value)
    return _CANONICAL_BY_ALIAS.get(normalized, value.strip())


def contains_phrase(text: str, phrase: str) -> bool:
    normalized_text = f" {normalize_text(text)} "
    normalized_phrase = normalize_text(phrase)
    if not normalized_phrase:
        return False
    # Short tokens such as C and R need hard word boundaries.
    return bool(
        re.search(
            rf"(?<![a-z0-9+#]){re.escape(normalized_phrase)}(?![a-z0-9+#])",
            normalized_text,
        )
    )


def extract_known_skills(
    text: str, additional_candidates: Iterable[str] = ()
) -> list[str]:
    found: list[str] = []
    for canonical, aliases in SKILL_ALIASES.items():
        if any(contains_phrase(text, alias) for alias in (canonical, *aliases)):
            found.append(canonical)
    for candidate in additional_candidates:
        candidate = candidate.strip()
        if candidate and contains_phrase(text, candidate):
            canonical = canonicalize_skill(candidate)
            if canonical not in found:
                found.append(canonical)
    return found


def extract_soft_skills(text: str) -> list[str]:
    return [
        canonical
        for canonical, aliases in SOFT_SKILL_ALIASES.items()
        if any(contains_phrase(text, alias) for alias in (canonical, *aliases))
    ]


def unique_casefold(values: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        cleaned = re.sub(r"\s+", " ", value).strip(" \t\r\n,;:.•-")
        key = cleaned.casefold()
        if cleaned and key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result
