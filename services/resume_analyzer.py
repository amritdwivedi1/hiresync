from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flask import current_app
from pydantic import BaseModel, Field, field_validator

from extensions import db
from models import CandidateProfile, ResumeKeyword, ResumeVersion, User
from services.ai_providers import (
    AIProvider,
    AIProviderError,
    get_configured_ai_provider,
)
from services.fraud_detector import FraudDetector
from services.local_analyzer import LocalResumeAnalyzer
from services.pdf_service import ProcessedPDF, validate_and_extract_pdf
from services.pii_redactor import extract_local_contact_info, redact_pii_for_ai
from services.skill_normalizer import (
    DATABASES,
    FRAMEWORKS,
    PROGRAMMING_LANGUAGES,
    TOOLS,
    normalize_skill_list,
)


class EducationItem(BaseModel):
    institution: str = ""
    degree: str = ""
    field_of_study: str = ""
    graduation_year: int | str | None = None
    gpa: str | float | None = None


class ExperienceItem(BaseModel):
    company: str = ""
    title: str = ""
    duration: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""


class InternshipItem(BaseModel):
    company: str = ""
    role: str = ""
    duration: str = ""
    description: str = ""


class ProjectItem(BaseModel):
    title: str = ""
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    url: str | None = None


class CertificationItem(BaseModel):
    name: str = ""
    issuer: str = ""
    year: int | str | None = None


class ResumeAnalysisSchema(BaseModel):
    full_name: str = ""
    professional_headline: str = ""
    professional_summary: str = ""
    location: str | None = None
    education: list[EducationItem | dict[str, Any] | str] = Field(default_factory=list)
    technical_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    databases: list[str] = Field(default_factory=list)
    tools_and_technologies: list[str] = Field(default_factory=list)
    experience: list[ExperienceItem | dict[str, Any] | str] = Field(default_factory=list)
    internships: list[InternshipItem | dict[str, Any] | str] = Field(default_factory=list)
    projects: list[ProjectItem | dict[str, Any] | str] = Field(default_factory=list)
    certifications: list[CertificationItem | dict[str, Any] | str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    recommended_job_roles: list[str] = Field(default_factory=list)
    suitable_job_categories: list[str] = Field(default_factory=list)
    total_experience_months: int | None = None

    @field_validator("full_name", "professional_headline", "professional_summary", mode="before")
    @classmethod
    def _none_to_str(cls, v):
        return "" if v is None else str(v).strip()

    @field_validator(
        "technical_skills",
        "soft_skills",
        "programming_languages",
        "frameworks",
        "databases",
        "tools_and_technologies",
        "achievements",
        "keywords",
        "recommended_job_roles",
        "suitable_job_categories",
        mode="before",
    )
    @classmethod
    def _coerce_str_list(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [x.strip() for x in v.split(",") if x.strip()]
        if isinstance(v, list):
            return [str(x).strip() for x in v if x is not None and str(x).strip()]
        return []

    @field_validator("total_experience_months", mode="before")
    @classmethod
    def _coerce_months(cls, v):
        if v is None or v == "":
            return None
        try:
            val = int(v)
            return max(0, min(val, 600))
        except (TypeError, ValueError):
            return None


def _normalize_structured_items(items: list, kind: str) -> list[dict]:
    normalized = []
    for item in items or []:
        if isinstance(item, BaseModel):
            normalized.append(item.model_dump())
        elif isinstance(item, dict):
            normalized.append(item)
        elif isinstance(item, str) and item.strip():
            if kind == "education":
                normalized.append({"institution": item.strip(), "degree": "", "field_of_study": "", "graduation_year": None, "gpa": None})
            elif kind == "experience":
                normalized.append({"company": item.strip(), "title": item.strip(), "duration": "", "start_date": "", "end_date": "", "description": ""})
            elif kind == "internships":
                normalized.append({"company": item.strip(), "role": item.strip(), "duration": "", "description": ""})
            elif kind == "projects":
                normalized.append({"title": item.strip(), "description": "", "technologies": [], "url": None})
            elif kind == "certifications":
                normalized.append({"name": item.strip(), "issuer": "", "year": None})
    return normalized


class ResumeAnalyzer:
    """Coordinates PDF extraction, consent check, PII redaction, AI/Fallback analysis, validation, and DB update."""

    def __init__(self, ai_provider: AIProvider | None = None, local_analyzer: LocalResumeAnalyzer | None = None):
        self.ai_provider = ai_provider
        self.local_analyzer = local_analyzer or LocalResumeAnalyzer()

    def process_student_resume(
        self,
        student: User,
        file_storage,
        consent_external_ai: bool = True,
        ai_provider_override: AIProvider | None = None,
    ) -> ResumeVersion:
        storage_dir = Path(current_app.config["RESUME_STORAGE_DIR"])
        max_bytes = int(current_app.config.get("MAX_RESUME_SIZE_BYTES", 5 * 1024 * 1024))

        processed_pdf: ProcessedPDF = validate_and_extract_pdf(
            file_storage=file_storage,
            storage_dir=storage_dir,
            max_size_bytes=max_bytes,
        )

        contact = extract_local_contact_info(processed_pdf.extracted_text)
        redacted_text = redact_pii_for_ai(processed_pdf.extracted_text)

        provider = ai_provider_override or self.ai_provider or get_configured_ai_provider(current_app.config)

        used_fallback = False
        fallback_reason: str | None = None
        analysis_provider = "local_fallback"
        analysis_status = "completed"
        raw_result: dict | None = None

        if consent_external_ai and provider is not None:
            try:
                raw_ai = provider.analyze_resume(redacted_text)
                validated = ResumeAnalysisSchema.model_validate(raw_ai)
                raw_result = validated.model_dump()
                analysis_provider = provider.provider_name
                analysis_status = "completed"
            except (AIProviderError, Exception) as exc:
                used_fallback = True
                fallback_reason = str(exc)[:240]
                analysis_provider = "local_fallback"
                analysis_status = "fallback_completed"
        else:
            used_fallback = True
            fallback_reason = (
                "User opted for local-only processing without external AI consent."
                if not consent_external_ai
                else "External AI API key is not configured; used free local fallback."
            )
            analysis_provider = "local_fallback"
            analysis_status = "fallback_completed"

        if raw_result is None:
            local_raw = self.local_analyzer.analyze_resume(
                processed_pdf.extracted_text, account_full_name=student.full_name
            )
            raw_result = ResumeAnalysisSchema.model_validate(local_raw).model_dump()

        # Normalize skill buckets
        tech_skills = normalize_skill_list(raw_result.get("technical_skills", []))
        langs = normalize_skill_list(raw_result.get("programming_languages", []))
        fws = normalize_skill_list(raw_result.get("frameworks", []))
        dbs = normalize_skill_list(raw_result.get("databases", []))
        tools = normalize_skill_list(raw_result.get("tools_and_technologies", []))
        soft_skills = normalize_skill_list(raw_result.get("soft_skills", []))

        # Ensure technical_skills merges categorized buckets cleanly without duplicates
        merged_tech = normalize_skill_list(tech_skills + langs + fws + dbs + tools)
        if not langs:
            langs = [s for s in merged_tech if s in PROGRAMMING_LANGUAGES]
        if not fws:
            fws = [s for s in merged_tech if s in FRAMEWORKS]
        if not dbs:
            dbs = [s for s in merged_tech if s in DATABASES]
        if not tools:
            tools = [s for s in merged_tech if s in TOOLS]

        raw_result["technical_skills"] = merged_tech
        raw_result["programming_languages"] = langs
        raw_result["frameworks"] = fws
        raw_result["databases"] = dbs
        raw_result["tools_and_technologies"] = tools
        raw_result["soft_skills"] = soft_skills
        raw_result["education"] = _normalize_structured_items(raw_result.get("education", []), "education")
        raw_result["experience"] = _normalize_structured_items(raw_result.get("experience", []), "experience")
        raw_result["internships"] = _normalize_structured_items(raw_result.get("internships", []), "internships")
        raw_result["projects"] = _normalize_structured_items(raw_result.get("projects", []), "projects")
        raw_result["certifications"] = _normalize_structured_items(raw_result.get("certifications", []), "certifications")

        # Determine next resume version number; preserve old versions for existing applications
        latest_version = (
            ResumeVersion.query.filter_by(student_id=student.id)
            .order_by(ResumeVersion.version_number.desc())
            .first()
        )
        next_version_num = (latest_version.version_number + 1) if latest_version else 1

        ResumeVersion.query.filter_by(student_id=student.id, is_current=True).update({"is_current": False})

        resume_version = ResumeVersion(
            student_id=student.id,
            version_number=next_version_num,
            original_filename=processed_pdf.original_filename,
            stored_filename=processed_pdf.stored_filename,
            file_path=processed_pdf.file_path,
            file_size=processed_pdf.file_size,
            file_hash=processed_pdf.file_hash,
            extracted_text=processed_pdf.extracted_text,
            redacted_text=redacted_text,
            analysis_provider=analysis_provider,
            analysis_status=analysis_status,
            used_fallback=used_fallback,
            fallback_reason=fallback_reason,
            parsed_json=raw_result,
            consent_given=bool(consent_external_ai),
            consent_timestamp=datetime.now(timezone.utc) if consent_external_ai else None,
            is_current=True,
        )
        db.session.add(resume_version)
        db.session.flush()

        # Store indexed keywords
        kw_seen: set[str] = set()
        for kw in merged_tech:
            if kw.lower() not in kw_seen:
                kw_seen.add(kw.lower())
                db.session.add(ResumeKeyword(resume_version_id=resume_version.id, student_id=student.id, keyword=kw, category="skill"))
        for kw in soft_skills:
            if kw.lower() not in kw_seen:
                kw_seen.add(kw.lower())
                db.session.add(ResumeKeyword(resume_version_id=resume_version.id, student_id=student.id, keyword=kw, category="soft_skill"))
        for kw in raw_result.get("keywords", []):
            if kw and kw.lower() not in kw_seen:
                kw_seen.add(kw.lower())
                db.session.add(ResumeKeyword(resume_version_id=resume_version.id, student_id=student.id, keyword=kw[:120], category="keyword"))

        # Populate/Update CandidateProfile — NEVER overwrite student.email (verified account email)
        profile = student.candidate_profile
        if profile is None:
            profile = CandidateProfile(user_id=student.id)
            db.session.add(profile)

        profile.extracted_full_name = raw_result.get("full_name") or student.full_name
        profile.extracted_email = contact.email
        profile.extracted_phone = contact.phone
        profile.location = raw_result.get("location") or contact.location
        profile.linkedin_url = contact.linkedin_url
        profile.github_url = contact.github_url
        profile.portfolio_url = contact.portfolio_url
        profile.professional_headline = raw_result.get("professional_headline") or ""
        profile.professional_summary = raw_result.get("professional_summary") or ""
        profile.education_json = raw_result["education"]
        profile.technical_skills_json = merged_tech
        profile.soft_skills_json = soft_skills
        profile.programming_languages_json = langs
        profile.frameworks_json = fws
        profile.databases_json = dbs
        profile.tools_json = tools
        profile.experience_json = raw_result["experience"]
        profile.internships_json = raw_result["internships"]
        profile.projects_json = raw_result["projects"]
        profile.certifications_json = raw_result["certifications"]
        profile.achievements_json = raw_result.get("achievements", [])
        profile.keywords_json = normalize_skill_list(raw_result.get("keywords", [])) or merged_tech
        profile.recommended_job_roles_json = raw_result.get("recommended_job_roles", [])
        profile.suitable_categories_json = raw_result.get("suitable_job_categories", [])
        profile.total_experience_months = raw_result.get("total_experience_months")
        profile.analysis_provider = analysis_provider
        profile.analysis_status = analysis_status
        profile.used_fallback = used_fallback
        profile.profile_source = "local_extracted" if used_fallback else "ai_extracted"
        profile.user_edited_fields_json = []
        profile.current_resume_version_id = resume_version.id

        db.session.flush()

        # Run rule-based fraud detection (flagging only, never auto-banning)
        FraudDetector.check_resume_upload(student=student, resume_version=resume_version)

        db.session.commit()
        return resume_version
