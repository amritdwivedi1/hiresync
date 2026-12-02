import re
from typing import Iterable

SKILL_ALIASES: dict[str, str] = {
    "py": "Python",
    "python3": "Python",
    "python": "Python",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ecmascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "java": "Java",
    "c++": "C++",
    "cpp": "C++",
    "c#": "C#",
    "csharp": "C#",
    "golang": "Go",
    "go": "Go",
    "rust": "Rust",
    "sql": "SQL",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "psql": "PostgreSQL",
    "mysql": "MySQL",
    "sqlite": "SQLite",
    "mongo": "MongoDB",
    "mongodb": "MongoDB",
    "redis": "Redis",
    "reactjs": "React",
    "react.js": "React",
    "react": "React",
    "nextjs": "Next.js",
    "next.js": "Next.js",
    "vuejs": "Vue.js",
    "vue.js": "Vue.js",
    "vue": "Vue.js",
    "angular": "Angular",
    "angularjs": "Angular",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "node": "Node.js",
    "expressjs": "Express.js",
    "express.js": "Express.js",
    "express": "Express.js",
    "flask": "Flask",
    "django": "Django",
    "fastapi": "FastAPI",
    "spring boot": "Spring Boot",
    "springboot": "Spring Boot",
    "html": "HTML",
    "html5": "HTML",
    "css": "CSS",
    "css3": "CSS",
    "bootstrap": "Bootstrap",
    "tailwind": "Tailwind CSS",
    "tailwindcss": "Tailwind CSS",
    "tailwind css": "Tailwind CSS",
    "docker": "Docker",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "GCP",
    "google cloud": "GCP",
    "azure": "Azure",
    "git": "Git",
    "github": "GitHub",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "linux": "Linux",
    "rest": "REST APIs",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
    "restful": "REST APIs",
    "graphql": "GraphQL",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "dl": "Deep Learning",
    "deep learning": "Deep Learning",
    "nlp": "NLP",
    "natural language processing": "NLP",
    "tf": "TensorFlow",
    "tensorflow": "TensorFlow",
    "pytorch": "PyTorch",
    "scikit-learn": "scikit-learn",
    "sklearn": "scikit-learn",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "data analysis": "Data Analysis",
    "power bi": "Power BI",
    "powerbi": "Power BI",
    "tableau": "Tableau",
    "excel": "Excel",
    "figma": "Figma",
    "agile": "Agile",
    "scrum": "Scrum",
    "jira": "Jira",
    "pytest": "pytest",
    "selenium": "Selenium",
    "playwright": "Playwright",
    "llm": "LLMs",
    "llms": "LLMs",
    "generative ai": "Generative AI",
    "genai": "Generative AI",
}

PROGRAMMING_LANGUAGES = {
    "Python", "JavaScript", "TypeScript", "Java", "C", "C++", "C#", "Go", "Rust", "SQL", "PHP", "Ruby", "Kotlin", "Swift", "R"
}
FRAMEWORKS = {
    "Flask", "Django", "FastAPI", "React", "Next.js", "Vue.js", "Angular", "Node.js", "Express.js",
    "Spring Boot", "Bootstrap", "Tailwind CSS", "TensorFlow", "PyTorch", "scikit-learn", "Selenium", "Playwright"
}
DATABASES = {"PostgreSQL", "MySQL", "SQLite", "MongoDB", "Redis", "Oracle", "DynamoDB"}
TOOLS = {
    "Docker", "Kubernetes", "AWS", "GCP", "Azure", "Git", "GitHub", "CI/CD", "Linux",
    "REST APIs", "GraphQL", "Power BI", "Tableau", "Excel", "Figma", "Jira", "pytest", "Pandas", "NumPy"
}
SOFT_SKILLS_LIST = [
    "Communication", "Leadership", "Teamwork", "Problem Solving", "Critical Thinking",
    "Time Management", "Adaptability", "Collaboration", "Presentation", "Analytical Thinking",
    "Project Management", "Attention to Detail", "Mentoring", "Agile", "Scrum"
]

ALL_TECHNICAL_CANONICAL = (
    PROGRAMMING_LANGUAGES | FRAMEWORKS | DATABASES | TOOLS | {
        "HTML", "CSS", "Machine Learning", "Deep Learning", "NLP", "Data Analysis", "LLMs", "Generative AI"
    }
)


def normalize_skill(raw: str) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r"\s+", " ", raw.strip())
    low = cleaned.lower()
    if low in SKILL_ALIASES:
        return SKILL_ALIASES[low]
    for canonical in ALL_TECHNICAL_CANONICAL | set(SOFT_SKILLS_LIST):
        if canonical.lower() == low:
            return canonical
    return cleaned


def normalize_skill_list(skills: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen_lower: set[str] = set()
    for item in skills or []:
        if not isinstance(item, str):
            continue
        norm = normalize_skill(item)
        if norm and norm.lower() not in seen_lower:
            seen_lower.add(norm.lower())
            result.append(norm)
    return result


def extract_skills_from_text(text: str) -> dict[str, list[str]]:
    """Extract and categorize skills from raw resume text using dictionary + alias matching."""
    if not text:
        return {
            "technical_skills": [],
            "soft_skills": [],
            "programming_languages": [],
            "frameworks": [],
            "databases": [],
            "tools_and_technologies": [],
        }

    low_text = text.lower()
    found_tech: list[str] = []
    seen_tech: set[str] = set()

    # Check aliases ordered by length desc to match multi-word terms first
    for alias in sorted(SKILL_ALIASES.keys(), key=len, reverse=True):
        # Use boundary checks that work for C++, C#, Node.js, CI/CD
        escaped = re.escape(alias)
        pattern = rf"(?<![a-z0-9]){escaped}(?![a-z0-9])"
        if re.search(pattern, low_text):
            canon = SKILL_ALIASES[alias]
            if canon.lower() not in seen_tech:
                seen_tech.add(canon.lower())
                found_tech.append(canon)

    # Also check single-letter language C carefully when surrounded by delimiters
    if re.search(r"(?:^|[,/\s|•])C(?:$|[,/\s|•])", text):
        if "c" not in seen_tech:
            seen_tech.add("c")
            found_tech.append("C")

    found_soft: list[str] = []
    seen_soft: set[str] = set()
    for s in SOFT_SKILLS_LIST:
        if re.search(rf"(?<![a-z0-9]){re.escape(s.lower())}(?![a-z0-9])", low_text):
            if s.lower() not in seen_soft:
                seen_soft.add(s.lower())
                found_soft.append(s)

    langs = [s for s in found_tech if s in PROGRAMMING_LANGUAGES]
    fws = [s for s in found_tech if s in FRAMEWORKS]
    dbs = [s for s in found_tech if s in DATABASES]
    tools = [s for s in found_tech if s in TOOLS]

    return {
        "technical_skills": found_tech,
        "soft_skills": found_soft,
        "programming_languages": langs,
        "frameworks": fws,
        "databases": dbs,
        "tools_and_technologies": tools,
    }
