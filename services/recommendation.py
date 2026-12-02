import math
import re
from collections import Counter
from dataclasses import dataclass

from models import CandidateProfile, Job
from services.skill_normalizer import normalize_skill_list

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#.-]{1,}")


@dataclass
class MatchResult:
    score: float
    matched_skills: list[str]
    missing_skills: list[str]
    preferred_matched: list[str]
    required_skill_pct: float
    preferred_skill_pct: float
    text_similarity_pct: float
    experience_fit_pct: float
    education_fit_pct: float
    explanation: str

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "matched_skills": self.matched_skills,
            "missing_skills": self.missing_skills,
            "preferred_matched": self.preferred_matched,
            "required_skill_pct": self.required_skill_pct,
            "preferred_skill_pct": self.preferred_skill_pct,
            "text_similarity_pct": self.text_similarity_pct,
            "experience_fit_pct": self.experience_fit_pct,
            "education_fit_pct": self.education_fit_pct,
            "explanation": self.explanation,
        }


def _tokenize(text: str) -> list[str]:
    if not text:
        return []
    tokens = TOKEN_RE.findall(text.lower())
    stopwords = {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "will",
        "have", "has", "been", "being", "into", "using", "used", "work", "working",
        "role", "team", "experience", "skills", "candidate", "ability", "strong",
    }
    unigrams = [t for t in tokens if t not in stopwords and len(t) > 1]
    bigrams = [f"{unigrams[i]}_{unigrams[i + 1]}" for i in range(len(unigrams) - 1)]
    return unigrams + bigrams


def _cosine_similarity(tokens_a: list[str], tokens_b: list[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    ca = Counter(tokens_a)
    cb = Counter(tokens_b)
    # Lightweight IDF-like weighting: downweight overly repetitive words using log(1 + tf)
    wa = {k: 1.0 + math.log(v) for k, v in ca.items()}
    wb = {k: 1.0 + math.log(v) for k, v in cb.items()}
    common = set(wa.keys()) & set(wb.keys())
    dot = sum(wa[k] * wb[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in wa.values()))
    norm_b = math.sqrt(sum(v * v for v in wb.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def _candidate_text_blob(profile: CandidateProfile) -> str:
    parts = [
        profile.professional_headline or "",
        profile.professional_summary or "",
        " ".join(profile.all_skills),
        " ".join(profile.soft_skills_json or []),
        " ".join(profile.keywords_json or []),
        " ".join(profile.recommended_job_roles_json or []),
    ]
    for edu in profile.education_json or []:
        if isinstance(edu, dict):
            parts.append(f"{edu.get('degree', '')} {edu.get('field_of_study', '')} {edu.get('institution', '')}")
    for exp in profile.experience_json or []:
        if isinstance(exp, dict):
            parts.append(f"{exp.get('title', '')} {exp.get('description', '')}")
    for intern in profile.internships_json or []:
        if isinstance(intern, dict):
            parts.append(f"{intern.get('role', '')} {intern.get('description', '')}")
    for proj in profile.projects_json or []:
        if isinstance(proj, dict):
            parts.append(f"{proj.get('title', '')} {proj.get('description', '')} {' '.join(proj.get('technologies', []))}")
    return " ".join(parts)


def _job_text_blob(job: Job) -> str:
    parts = [
        job.title or "",
        job.category or "",
        job.description or "",
        job.education_requirement or "",
        " ".join(job.required_skills_json or []),
        " ".join(job.preferred_skills_json or []),
    ]
    return " ".join(parts)


def compute_match(profile: CandidateProfile | None, job: Job) -> MatchResult:
    """
    Weighted compatibility scoring:
      - 45% Required Skills Overlap (canonical normalized skills)
      - 15% Preferred Skills Overlap
      - 25% Keyword & Semantic Text Similarity (unigram/bigram cosine similarity)
      - 15% Experience (10%) & Education (5%) Compatibility
    """
    if profile is None:
        req = normalize_skill_list(job.required_skills_json or [])
        return MatchResult(
            score=0.0,
            matched_skills=[],
            missing_skills=req,
            preferred_matched=[],
            required_skill_pct=0.0,
            preferred_skill_pct=0.0,
            text_similarity_pct=0.0,
            experience_fit_pct=0.0,
            education_fit_pct=0.0,
            explanation="Upload a PDF resume to generate your compatibility score.",
        )

    cand_skills_list = normalize_skill_list(profile.all_skills + (profile.soft_skills_json or []))
    cand_skills_map = {s.lower(): s for s in cand_skills_list}
    cand_keywords_lower = {k.lower() for k in (profile.keywords_json or [])}

    req_skills = normalize_skill_list(job.required_skills_json or [])
    pref_skills = normalize_skill_list(job.preferred_skills_json or [])

    matched_skills: list[str] = []
    missing_skills: list[str] = []
    for req in req_skills:
        low = req.lower()
        if low in cand_skills_map or low in cand_keywords_lower:
            matched_skills.append(req)
        else:
            missing_skills.append(req)

    preferred_matched = [
        p for p in pref_skills if p.lower() in cand_skills_map or p.lower() in cand_keywords_lower
    ]

    req_ratio = (len(matched_skills) / len(req_skills)) if req_skills else 0.75
    pref_ratio = (len(preferred_matched) / len(pref_skills)) if pref_skills else req_ratio

    # Text & keyword cosine similarity
    cand_tokens = _tokenize(_candidate_text_blob(profile))
    job_tokens = _tokenize(_job_text_blob(job))
    raw_cos = _cosine_similarity(cand_tokens, job_tokens)
    # Boost moderately to map realistic resume-to-JD cosine (0.15-0.65) onto intuitive 0-1 range
    text_ratio = min(1.0, raw_cos * 1.65)

    # Experience compatibility
    cand_months = profile.total_experience_months if profile.total_experience_months is not None else 0
    min_months = job.min_experience_months or 0
    if min_months <= 0:
        exp_ratio = 1.0
    elif cand_months >= min_months:
        exp_ratio = 1.0
    else:
        exp_ratio = max(0.25, cand_months / float(min_months))

    # Education compatibility
    edu_req = (job.education_requirement or "").strip().lower()
    if not edu_req:
        edu_ratio = 1.0
    else:
        edu_blob = " ".join(
            f"{e.get('degree', '')} {e.get('field_of_study', '')} {e.get('institution', '')}".lower()
            for e in (profile.education_json or [])
            if isinstance(e, dict)
        )
        if not edu_blob:
            edu_ratio = 0.4
        else:
            req_words = {w for w in re.findall(r"[a-z0-9]+", edu_req) if len(w) > 1}
            overlap = sum(1 for w in req_words if w in edu_blob)
            edu_ratio = min(1.0, 0.5 + 0.5 * (overlap / max(1, len(req_words))))

    weighted = (0.45 * req_ratio) + (0.15 * pref_ratio) + (0.25 * text_ratio) + (0.10 * exp_ratio) + (0.05 * edu_ratio)
    score_pct = round(max(0.0, min(100.0, weighted * 100.0)), 1)

    req_pct = round(req_ratio * 100.0, 1)
    pref_pct = round(pref_ratio * 100.0, 1)
    text_pct = round(text_ratio * 100.0, 1)
    exp_pct = round(exp_ratio * 100.0, 1)
    edu_pct = round(edu_ratio * 100.0, 1)

    explanation_parts = [
        f"Required skills: {len(matched_skills)}/{len(req_skills)} ({req_pct}%)" if req_skills else "Required skills: flexible",
        f"Preferred skills: {len(preferred_matched)}/{len(pref_skills)}" if pref_skills else "Preferred skills: N/A",
        f"Role/keyword relevance: {text_pct}%",
        f"Experience fit: {exp_pct}% ({cand_months} mo vs {min_months} mo min)",
    ]
    explanation = " | ".join(explanation_parts)

    return MatchResult(
        score=score_pct,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        preferred_matched=preferred_matched,
        required_skill_pct=req_pct,
        preferred_skill_pct=pref_pct,
        text_similarity_pct=text_pct,
        experience_fit_pct=exp_pct,
        education_fit_pct=edu_pct,
        explanation=explanation,
    )


def rank_jobs_for_student(profile: CandidateProfile | None, jobs: list[Job]) -> list[tuple[Job, MatchResult]]:
    scored = [(job, compute_match(profile, job)) for job in jobs]
    scored.sort(key=lambda pair: pair[1].score, reverse=True)
    return scored
