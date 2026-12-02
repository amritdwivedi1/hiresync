import re
from services.pii_redactor import extract_local_contact_info
from services.skill_normalizer import extract_skills_from_text

SECTION_HEADERS = {
    "summary": re.compile(r"^(?:professional\s+summary|summary|profile|objective|about\s+me)\s*:?$", re.I),
    "education": re.compile(r"^(?:education|academic\s+background|qualifications|academics)\s*:?$", re.I),
    "experience": re.compile(r"^(?:work\s+experience|experience|employment\s+history|professional\s+experience)\s*:?$", re.I),
    "internships": re.compile(r"^(?:internships?|internship\s+experience|industrial\s+training)\s*:?$", re.I),
    "projects": re.compile(r"^(?:projects?|academic\s+projects?|personal\s+projects?|key\s+projects?)\s*:?$", re.I),
    "skills": re.compile(r"^(?:skills|technical\s+skills|core\s+competencies|technologies)\s*:?$", re.I),
    "certifications": re.compile(r"^(?:certifications?|licenses?\s*&?\s*certifications?|courses)\s*:?$", re.I),
    "achievements": re.compile(r"^(?:achievements?|awards|honors?|accomplishments)\s*:?$", re.I),
}

DEGREE_RE = re.compile(
    r"\b(B\.?Tech|M\.?Tech|B\.?E\.?|M\.?E\.?|BCA|MCA|B\.?Sc|M\.?Sc|B\.?S\.?|M\.?S\.?|MBA|Ph\.?D|Bachelor(?:'s)?|Master(?:'s)?|Diploma)\b",
    re.I,
)
YEAR_RE = re.compile(r"\b(19\d{2}|20[0-3]\d)\b")
DURATION_MONTHS_RE = re.compile(r"(\d+)\s*(?:\+\s*)?(months?|mos?|years?|yrs?)", re.I)

ROLE_RULES: list[tuple[set[str], str, str]] = [
    ({"Python", "Flask", "Django", "FastAPI", "PostgreSQL", "SQL"}, "Backend Python Developer", "Software Engineering"),
    ({"React", "JavaScript", "TypeScript", "HTML", "CSS", "Next.js"}, "Frontend Developer", "Web Development"),
    ({"Python", "React", "SQL", "Docker"}, "Full Stack Developer", "Software Engineering"),
    ({"Machine Learning", "Deep Learning", "TensorFlow", "PyTorch", "scikit-learn", "Pandas"}, "Machine Learning Engineer", "AI & Data Science"),
    ({"SQL", "Pandas", "NumPy", "Power BI", "Tableau", "Data Analysis"}, "Data Analyst", "AI & Data Science"),
    ({"Docker", "Kubernetes", "AWS", "CI/CD", "Linux"}, "DevOps / Cloud Engineer", "Cloud & Infrastructure"),
    ({"Selenium", "Playwright", "pytest"}, "QA Automation Engineer", "Quality Assurance"),
]


class LocalResumeAnalyzer:
    """Free, deterministic local fallback resume analyzer (no external API required)."""

    provider_name = "local_fallback"

    def analyze_resume(self, text: str, account_full_name: str | None = None) -> dict:
        lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
        contact = extract_local_contact_info(text)
        skills_data = extract_skills_from_text(text)
        sections = self._split_sections(lines)

        full_name = self._guess_name(lines) or account_full_name or ""
        summary_lines = sections.get("summary", [])
        professional_summary = " ".join(summary_lines[:4]).strip() if summary_lines else self._build_fallback_summary(skills_data)

        education = self._parse_education(sections.get("education", []))
        internships = self._parse_internships(sections.get("internships", []))
        experience = self._parse_experience(sections.get("experience", []), internships)
        projects = self._parse_projects(sections.get("projects", []), skills_data["technical_skills"])
        certifications = self._parse_certifications(sections.get("certifications", []))
        achievements = self._parse_list_items(sections.get("achievements", []))

        total_months = self._estimate_experience_months(sections.get("experience", []), sections.get("internships", []))
        recommended_roles, categories = self._recommend_roles(skills_data["technical_skills"], text)

        professional_headline = self._guess_headline(lines, recommended_roles, skills_data["technical_skills"])
        keywords = self._extract_keywords(skills_data, recommended_roles, text)

        return {
            "full_name": full_name,
            "professional_headline": professional_headline,
            "professional_summary": professional_summary,
            "location": contact.location,
            "education": education,
            "technical_skills": skills_data["technical_skills"],
            "soft_skills": skills_data["soft_skills"],
            "programming_languages": skills_data["programming_languages"],
            "frameworks": skills_data["frameworks"],
            "databases": skills_data["databases"],
            "tools_and_technologies": skills_data["tools_and_technologies"],
            "experience": experience,
            "internships": internships,
            "projects": projects,
            "certifications": certifications,
            "achievements": achievements,
            "keywords": keywords,
            "recommended_job_roles": recommended_roles,
            "suitable_job_categories": categories,
            "total_experience_months": total_months,
        }

    def _split_sections(self, lines: list[str]) -> dict[str, list[str]]:
        sections: dict[str, list[str]] = {"header": []}
        current = "header"
        for line in lines:
            matched_section = None
            clean_line = re.sub(r"^[•\-*#\s]+", "", line).strip()
            if len(clean_line) <= 45:
                for sec_name, pattern in SECTION_HEADERS.items():
                    if pattern.match(clean_line):
                        matched_section = sec_name
                        break
            if matched_section:
                current = matched_section
                sections.setdefault(current, [])
            else:
                sections.setdefault(current, []).append(line)
        return sections

    def _guess_name(self, lines: list[str]) -> str | None:
        for line in lines[:5]:
            if "@" in line or "http" in line.lower() or re.search(r"\d{5,}", line):
                continue
            words = line.split()
            if 2 <= len(words) <= 4 and all(re.match(r"^[A-Za-z.\-']+$", w) for w in words):
                # Skip common section headers
                if any(p.match(line) for p in SECTION_HEADERS.values()):
                    continue
                return line
        return None

    def _guess_headline(self, lines: list[str], roles: list[str], tech_skills: list[str]) -> str:
        for line in lines[1:6]:
            if "@" in line or "http" in line.lower() or re.search(r"\d{7,}", line):
                continue
            if any(p.match(line) for p in SECTION_HEADERS.values()):
                continue
            if 2 <= len(line.split()) <= 10 and any(
                kw in line.lower() for kw in ("developer", "engineer", "analyst", "scientist", "designer", "intern", "student", "mca", "b.tech")
            ):
                return line[:120]
        if roles:
            top_skills = ", ".join(tech_skills[:3])
            return f"{roles[0]}" + (f" | {top_skills}" if top_skills else "")
        if tech_skills:
            return f"Candidate skilled in {', '.join(tech_skills[:4])}"
        return "Software & Technology Candidate"

    def _build_fallback_summary(self, skills_data: dict[str, list[str]]) -> str:
        tech = skills_data.get("technical_skills", [])
        if tech:
            return f"Candidate with documented capabilities in {', '.join(tech[:6])}."
        return ""

    def _parse_education(self, lines: list[str]) -> list[dict]:
        entries: list[dict] = []
        for line in lines:
            if DEGREE_RE.search(line) or any(w in line.lower() for w in ("university", "college", "institute", "school")):
                years = YEAR_RE.findall(line)
                deg_match = DEGREE_RE.search(line)
                entries.append({
                    "institution": line[:120],
                    "degree": deg_match.group(0) if deg_match else "",
                    "field_of_study": "",
                    "graduation_year": int(years[-1]) if years else None,
                    "gpa": None,
                })
        return entries[:6]

    def _parse_internships(self, lines: list[str]) -> list[dict]:
        items = self._parse_grouped_entries(lines)
        return [
            {"company": item["title"], "role": item["title"], "duration": item["duration"], "description": item["description"]}
            for item in items
        ][:6]

    def _parse_experience(self, lines: list[str], existing_internships: list[dict]) -> list[dict]:
        items = self._parse_grouped_entries(lines)
        results = []
        for item in items:
            if "intern" in item["title"].lower() and not existing_internships:
                existing_internships.append({
                    "company": item["title"],
                    "role": item["title"],
                    "duration": item["duration"],
                    "description": item["description"],
                })
            else:
                results.append({
                    "company": item["title"],
                    "title": item["title"],
                    "duration": item["duration"],
                    "start_date": "",
                    "end_date": "",
                    "description": item["description"],
                })
        return results[:8]

    def _parse_grouped_entries(self, lines: list[str]) -> list[dict]:
        grouped: list[dict] = []
        current: dict | None = None
        for line in lines:
            is_bullet = line.startswith(("•", "-", "*", "–"))
            has_year_or_pipe = bool(YEAR_RE.search(line) or "|" in line or "—" in line or " - " in line)
            if not is_bullet and (current is None or has_year_or_pipe):
                if current:
                    grouped.append(current)
                dur_match = re.search(r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d{4}).{0,30}(?:Present|\d{4}))", line, re.I)
                current = {
                    "title": line[:140],
                    "duration": dur_match.group(1) if dur_match else "",
                    "description": "",
                }
            else:
                clean = line.lstrip("•-*– ").strip()
                if current is None:
                    current = {"title": clean[:100], "duration": "", "description": ""}
                else:
                    current["description"] = (current["description"] + " " + clean).strip()
        if current:
            grouped.append(current)
        return grouped

    def _parse_projects(self, lines: list[str], known_skills: list[str]) -> list[dict]:
        grouped = self._parse_grouped_entries(lines)
        projects = []
        for g in grouped[:6]:
            blob = f"{g['title']} {g['description']}".lower()
            techs = [s for s in known_skills if s.lower() in blob][:6]
            projects.append({
                "title": g["title"],
                "description": g["description"] or g["title"],
                "technologies": techs,
                "url": None,
            })
        return projects

    def _parse_certifications(self, lines: list[str]) -> list[dict]:
        certs = []
        for line in self._parse_list_items(lines)[:8]:
            years = YEAR_RE.findall(line)
            certs.append({
                "name": line[:150],
                "issuer": "",
                "year": int(years[-1]) if years else None,
            })
        return certs

    def _parse_list_items(self, lines: list[str]) -> list[str]:
        return [ln.lstrip("•-*– ").strip() for ln in lines if ln.lstrip("•-*– ").strip()][:12]

    def _estimate_experience_months(self, exp_lines: list[str], intern_lines: list[str]) -> int | None:
        combined = "\n".join(exp_lines + intern_lines)
        if not combined.strip():
            return 0
        total = 0
        for num_str, unit in DURATION_MONTHS_RE.findall(combined):
            val = int(num_str)
            if unit.lower().startswith("y"):
                total += val * 12
            else:
                total += val
        if total > 0:
            return min(total, 360)
        # Estimate from year spans like 2022 - 2024
        spans = re.findall(r"(20\d{2})\s*[-–to]+\s*(20\d{2}|Present|Current)", combined, re.I)
        for start_s, end_s in spans:
            start_y = int(start_s)
            end_y = 2026 if end_s.lower() in ("present", "current") else int(end_s)
            if end_y >= start_y:
                total += max(6, (end_y - start_y) * 12)
        return min(total, 360) if total > 0 else (3 if intern_lines else 0)

    def _recommend_roles(self, tech_skills: list[str], text: str) -> tuple[list[str], list[str]]:
        skill_set = set(tech_skills)
        scored_roles: list[tuple[int, str, str]] = []
        for req_set, role_name, category in ROLE_RULES:
            overlap = len(skill_set & req_set)
            if overlap >= 2:
                scored_roles.append((overlap, role_name, category))
        scored_roles.sort(reverse=True)
        roles = [r for _, r, _ in scored_roles[:4]]
        cats = []
        for _, _, c in scored_roles:
            if c not in cats:
                cats.append(c)
        if not roles and tech_skills:
            roles = ["Software Developer", "Junior Software Engineer"]
            cats = ["Software Engineering"]
        return roles, cats

    def _extract_keywords(self, skills_data: dict[str, list[str]], roles: list[str], text: str) -> list[str]:
        kws = list(skills_data.get("technical_skills", []))
        for r in roles:
            if r not in kws:
                kws.append(r)
        for domain_kw in ("API", "Microservices", "Full Stack", "Backend", "Frontend", "Cloud", "Testing", "Database", "Automation"):
            if re.search(rf"\b{re.escape(domain_kw)}\b", text, re.I) and domain_kw not in kws:
                kws.append(domain_kw)
        return kws[:25]
