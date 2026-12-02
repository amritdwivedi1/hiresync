import hashlib
import re
from datetime import datetime, timedelta, timezone

from extensions import db
from models import Application, CompanyProfile, FraudFlag, Job, ResumeVersion, User

FREE_EMAIL_DOMAINS = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com", "protonmail.com", "rediffmail.com"}
FEE_SCAM_PATTERNS = [
    r"\bregistration\s+fee\b",
    r"\bsecurity\s+deposit\b",
    r"\btraining\s+fee\b",
    r"\bpay\s+(?:₹|rs\.?|inr|\$|usd)?\s*\d+\s*(?:for|before)\b",
    r"\brefundable\s+deposit\b",
    r"\bupfront\s+(?:fee|payment|charges?)\b",
    r"\bprocessing\s+fee\b",
]


class FraudDetector:
    """
    Rule-based AI-assisted fraud/suspicion detection module.
    Generates FraudFlag records for administrative review — NEVER automatically bans accounts.
    """

    @staticmethod
    def _add_flag_if_new(
        entity_type: str,
        entity_id: int,
        entity_label: str,
        rule_code: str,
        severity: str,
        reason: str,
        details: dict | None = None,
    ) -> FraudFlag | None:
        existing = FraudFlag.query.filter_by(
            entity_type=entity_type,
            entity_id=entity_id,
            rule_code=rule_code,
            status="open",
        ).first()
        if existing:
            return existing
        flag = FraudFlag(
            entity_type=entity_type,
            entity_id=entity_id,
            entity_label=entity_label[:255],
            rule_code=rule_code,
            severity=severity,
            reason=reason,
            details_json=details or {},
            status="open",
        )
        db.session.add(flag)
        return flag

    @classmethod
    def check_resume_upload(cls, student: User, resume_version: ResumeVersion) -> list[FraudFlag]:
        flags: list[FraudFlag] = []
        dup = (
            ResumeVersion.query.filter(
                ResumeVersion.file_hash == resume_version.file_hash,
                ResumeVersion.student_id != student.id,
            )
            .first()
        )
        if dup:
            other_user = db.session.get(User, dup.student_id)
            flag = cls._add_flag_if_new(
                entity_type="student",
                entity_id=student.id,
                entity_label=f"{student.full_name} ({student.email})",
                rule_code="DUPLICATE_RESUME_HASH",
                severity="high",
                reason="Uploaded PDF resume matches the exact SHA-256 hash of a resume uploaded by another student account.",
                details={
                    "file_hash": resume_version.file_hash,
                    "matching_student_id": dup.student_id,
                    "matching_student_email": other_user.email if other_user else None,
                },
            )
            if flag:
                flags.append(flag)
        return flags

    @classmethod
    def check_student_registration(cls, student: User) -> list[FraudFlag]:
        flags: list[FraudFlag] = []
        window_start = datetime.now(timezone.utc) - timedelta(minutes=15)
        recent_same_name = User.query.filter(
            User.role == "student",
            User.id != student.id,
            db.func.lower(User.full_name) == student.full_name.strip().lower(),
            User.created_at >= window_start,
        ).count()
        if recent_same_name >= 2:
            flag = cls._add_flag_if_new(
                entity_type="student",
                entity_id=student.id,
                entity_label=f"{student.full_name} ({student.email})",
                rule_code="REPEATED_SPAM_REGISTRATION",
                severity="medium",
                reason=f"Detected {recent_same_name + 1} student registrations with identical name within 15 minutes.",
                details={"recent_count": recent_same_name + 1},
            )
            if flag:
                flags.append(flag)
        return flags

    @classmethod
    def check_company_registration(cls, company: CompanyProfile) -> list[FraudFlag]:
        flags: list[FraudFlag] = []
        email_domain = company.official_email.split("@")[-1].lower() if "@" in company.official_email else ""
        if email_domain in FREE_EMAIL_DOMAINS:
            flag = cls._add_flag_if_new(
                entity_type="company",
                entity_id=company.id,
                entity_label=company.company_name,
                rule_code="FREE_WEBMAIL_COMPANY_EMAIL",
                severity="medium",
                reason=f"Company registered using free consumer webmail domain ({email_domain}) instead of a corporate domain.",
                details={"email_domain": email_domain, "website": company.website},
            )
            if flag:
                flags.append(flag)

        if not company.documents:
            flag = cls._add_flag_if_new(
                entity_type="company",
                entity_id=company.id,
                entity_label=company.company_name,
                rule_code="MISSING_SUPPORTING_DOCS",
                severity="low",
                reason="Company registered without optional supporting verification documents; manual website/identity review advised.",
                details={"website": company.website},
            )
            if flag:
                flags.append(flag)

        dup_company = CompanyProfile.query.filter(
            CompanyProfile.id != company.id,
            db.func.lower(CompanyProfile.company_name) == company.company_name.strip().lower(),
            CompanyProfile.is_deleted.is_(False),
        ).first()
        if dup_company:
            flag = cls._add_flag_if_new(
                entity_type="company",
                entity_id=company.id,
                entity_label=company.company_name,
                rule_code="DUPLICATE_COMPANY_NAME",
                severity="high",
                reason=f"Company name '{company.company_name}' duplicates an existing company profile (#{dup_company.id}).",
                details={"existing_company_id": dup_company.id},
            )
            if flag:
                flags.append(flag)

        return flags

    @classmethod
    def check_job_posting(cls, job: Job) -> list[FraudFlag]:
        flags: list[FraudFlag] = []
        text_blob = f"{job.title} {job.description}".lower()

        for pattern in FEE_SCAM_PATTERNS:
            if re.search(pattern, text_blob, re.IGNORECASE):
                flag = cls._add_flag_if_new(
                    entity_type="job",
                    entity_id=job.id,
                    entity_label=f"{job.title} ({job.company.company_name if job.company else 'Unknown'})",
                    rule_code="UPFRONT_FEE_REQUEST",
                    severity="high",
                    reason="Job description mentions upfront recruitment fees, registration fees, or security deposits.",
                    details={"matched_pattern": pattern},
                )
                if flag:
                    flags.append(flag)
                break

        desc_hash = job.description_hash or hashlib.sha256(
            f"{job.title.strip().lower()}::{job.description.strip().lower()}".encode("utf-8")
        ).hexdigest()
        dup_job = Job.query.filter(
            Job.id != job.id,
            Job.description_hash == desc_hash,
            Job.moderation_status != "removed",
        ).first()
        if dup_job:
            flag = cls._add_flag_if_new(
                entity_type="job",
                entity_id=job.id,
                entity_label=f"{job.title} ({job.company.company_name if job.company else 'Unknown'})",
                rule_code="DUPLICATE_JOB_POSTING",
                severity="medium",
                reason=f"Job title and description match existing listing #{dup_job.id}.",
                details={"duplicate_job_id": dup_job.id},
            )
            if flag:
                flags.append(flag)

        return flags

    @classmethod
    def check_application_frequency(cls, student: User) -> list[FraudFlag]:
        flags: list[FraudFlag] = []
        window_start = datetime.now(timezone.utc) - timedelta(minutes=10)
        recent_apps = Application.query.filter(
            Application.student_id == student.id,
            Application.created_at >= window_start,
        ).count()
        if recent_apps >= 8:
            flag = cls._add_flag_if_new(
                entity_type="student",
                entity_id=student.id,
                entity_label=f"{student.full_name} ({student.email})",
                rule_code="UNUSUAL_APPLICATION_FREQUENCY",
                severity="medium",
                reason=f"Student submitted {recent_apps} applications within 10 minutes.",
                details={"recent_applications": recent_apps},
            )
            if flag:
                flags.append(flag)
        return flags

    @classmethod
    def flag_from_report(cls, entity_type: str, entity_id: int, entity_label: str, category: str) -> FraudFlag | None:
        return cls._add_flag_if_new(
            entity_type=entity_type,
            entity_id=entity_id,
            entity_label=entity_label,
            rule_code="USER_REPORTED_ACTIVITY",
            severity="medium",
            reason=f"Reported by user under category: {category}. Requires administrator review.",
            details={"category": category},
        )
