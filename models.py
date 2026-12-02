from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(32), nullable=False, index=True)  # student | company | super_admin
    account_status = db.Column(
        db.String(32), nullable=False, default="active", index=True
    )  # active | suspended | banned | soft_deleted
    email_verified = db.Column(db.Boolean, nullable=False, default=True)
    session_version = db.Column(db.Integer, nullable=False, default=1)
    suspended_until = db.Column(db.DateTime(timezone=True), nullable=True)
    restriction_reason = db.Column(db.Text, nullable=True)
    deleted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    candidate_profile = db.relationship(
        "CandidateProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    company_profile = db.relationship(
        "CompanyProfile",
        back_populates="user",
        uselist=False,
        foreign_keys="CompanyProfile.user_id",
        cascade="all, delete-orphan",
    )
    resume_versions = db.relationship(
        "ResumeVersion", back_populates="student", cascade="all, delete-orphan", order_by="ResumeVersion.version_number.desc()"
    )
    applications = db.relationship(
        "Application", back_populates="student", cascade="all, delete-orphan", order_by="Application.created_at.desc()"
    )
    saved_jobs = db.relationship(
        "SavedJob", back_populates="student", cascade="all, delete-orphan"
    )
    notifications = db.relationship(
        "Notification", back_populates="user", cascade="all, delete-orphan", order_by="Notification.created_at.desc()"
    )
    ban_records = db.relationship(
        "BanRecord",
        back_populates="user",
        foreign_keys="BanRecord.user_id",
        cascade="all, delete-orphan",
        order_by="BanRecord.created_at.desc()",
    )

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def get_id(self) -> str:
        # Encode session_version inside Flask-Login user id token so banned/revoked sessions invalidate immediately
        return f"{self.id}:{self.session_version}"

    @property
    def is_active_account(self) -> bool:
        return self.account_status == "active"

    def __repr__(self) -> str:
        return f"<User {self.id} {self.email} ({self.role}, {self.account_status})>"


class RevokedSession(db.Model):
    __tablename__ = "revoked_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    revoked_session_version = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    revoked_by_admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    revoked_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class CandidateProfile(db.Model):
    __tablename__ = "candidate_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)

    extracted_full_name = db.Column(db.String(150), nullable=True)
    extracted_email = db.Column(db.String(255), nullable=True)
    extracted_phone = db.Column(db.String(64), nullable=True)
    location = db.Column(db.String(150), nullable=True)
    professional_headline = db.Column(db.String(255), nullable=True)
    professional_summary = db.Column(db.Text, nullable=True)

    linkedin_url = db.Column(db.String(500), nullable=True)
    github_url = db.Column(db.String(500), nullable=True)
    portfolio_url = db.Column(db.String(500), nullable=True)

    education_json = db.Column(db.JSON, nullable=False, default=list)
    technical_skills_json = db.Column(db.JSON, nullable=False, default=list)
    soft_skills_json = db.Column(db.JSON, nullable=False, default=list)
    programming_languages_json = db.Column(db.JSON, nullable=False, default=list)
    frameworks_json = db.Column(db.JSON, nullable=False, default=list)
    databases_json = db.Column(db.JSON, nullable=False, default=list)
    tools_json = db.Column(db.JSON, nullable=False, default=list)
    experience_json = db.Column(db.JSON, nullable=False, default=list)
    internships_json = db.Column(db.JSON, nullable=False, default=list)
    projects_json = db.Column(db.JSON, nullable=False, default=list)
    certifications_json = db.Column(db.JSON, nullable=False, default=list)
    achievements_json = db.Column(db.JSON, nullable=False, default=list)
    keywords_json = db.Column(db.JSON, nullable=False, default=list)
    recommended_job_roles_json = db.Column(db.JSON, nullable=False, default=list)
    suitable_categories_json = db.Column(db.JSON, nullable=False, default=list)

    total_experience_months = db.Column(db.Integer, nullable=True)
    analysis_provider = db.Column(db.String(64), nullable=True)
    analysis_status = db.Column(db.String(64), nullable=False, default="pending")
    used_fallback = db.Column(db.Boolean, nullable=False, default=False)
    profile_source = db.Column(db.String(64), nullable=False, default="pending")  # ai_extracted | local_extracted | user_edited
    user_edited_fields_json = db.Column(db.JSON, nullable=False, default=list)

    current_resume_version_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="candidate_profile")

    @property
    def all_skills(self) -> list[str]:
        seen = []
        for bucket in (
            self.technical_skills_json or [],
            self.programming_languages_json or [],
            self.frameworks_json or [],
            self.databases_json or [],
            self.tools_json or [],
        ):
            for s in bucket:
                if s and s not in seen:
                    seen.append(s)
        return seen


class ResumeVersion(db.Model):
    __tablename__ = "resume_versions"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = db.Column(db.Integer, nullable=False, default=1)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False, unique=True)
    file_path = db.Column(db.String(500), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    file_hash = db.Column(db.String(64), nullable=False, index=True)

    extracted_text = db.Column(db.Text, nullable=False, default="")
    redacted_text = db.Column(db.Text, nullable=False, default="")
    analysis_provider = db.Column(db.String(64), nullable=False, default="local_fallback")
    analysis_status = db.Column(db.String(64), nullable=False, default="completed")
    used_fallback = db.Column(db.Boolean, nullable=False, default=False)
    fallback_reason = db.Column(db.String(255), nullable=True)
    parsed_json = db.Column(db.JSON, nullable=False, default=dict)

    consent_given = db.Column(db.Boolean, nullable=False, default=False)
    consent_timestamp = db.Column(db.DateTime(timezone=True), nullable=True)
    is_current = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    student = db.relationship("User", back_populates="resume_versions")
    keywords = db.relationship("ResumeKeyword", back_populates="resume_version", cascade="all, delete-orphan")
    applications = db.relationship("Application", back_populates="resume_version")


class ResumeKeyword(db.Model):
    __tablename__ = "resume_keywords"

    id = db.Column(db.Integer, primary_key=True)
    resume_version_id = db.Column(db.Integer, db.ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    keyword = db.Column(db.String(120), nullable=False, index=True)
    category = db.Column(db.String(64), nullable=False, default="keyword")  # skill | soft_skill | keyword | role

    resume_version = db.relationship("ResumeVersion", back_populates="keywords")


class CompanyProfile(db.Model):
    __tablename__ = "company_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    company_name = db.Column(db.String(200), nullable=False, index=True)
    recruiter_name = db.Column(db.String(150), nullable=False)
    official_email = db.Column(db.String(255), nullable=False)
    website = db.Column(db.String(500), nullable=False)
    industry = db.Column(db.String(120), nullable=False)
    location = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)

    verification_status = db.Column(
        db.String(40), nullable=False, default="Pending Verification", index=True
    )  # Pending Verification | Approved | Rejected | Suspended | Banned
    verified_by_admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    rejection_reason = db.Column(db.Text, nullable=True)
    is_deleted = db.Column(db.Boolean, nullable=False, default=False)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="company_profile", foreign_keys=[user_id])
    documents = db.relationship(
        "CompanyVerificationDocument", back_populates="company", cascade="all, delete-orphan"
    )
    jobs = db.relationship("Job", back_populates="company", cascade="all, delete-orphan")

    @property
    def is_approved_and_active(self) -> bool:
        return (
            not self.is_deleted
            and self.verification_status == "Approved"
            and self.user is not None
            and self.user.account_status == "active"
        )


class CompanyVerificationDocument(db.Model):
    __tablename__ = "company_verification_documents"

    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False, unique=True)
    file_path = db.Column(db.String(500), nullable=False)
    mime_type = db.Column(db.String(120), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    file_hash = db.Column(db.String(64), nullable=False)
    uploaded_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    company = db.relationship("CompanyProfile", back_populates="documents")


class Job(db.Model):
    __tablename__ = "jobs"

    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False, index=True)
    location = db.Column(db.String(150), nullable=False)
    job_type = db.Column(db.String(64), nullable=False, default="Full-time")  # Full-time | Internship | Part-time | Contract | Remote
    salary_min = db.Column(db.Integer, nullable=True)
    salary_max = db.Column(db.Integer, nullable=True)
    salary_display = db.Column(db.String(120), nullable=True)
    description = db.Column(db.Text, nullable=False)
    required_skills_json = db.Column(db.JSON, nullable=False, default=list)
    preferred_skills_json = db.Column(db.JSON, nullable=False, default=list)
    min_experience_months = db.Column(db.Integer, nullable=False, default=0)
    education_requirement = db.Column(db.String(200), nullable=True)
    category = db.Column(db.String(120), nullable=True)

    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    moderation_status = db.Column(
        db.String(40), nullable=False, default="active", index=True
    )  # active | suspended | removed | closed_by_company | hidden_by_company_status
    moderation_reason = db.Column(db.Text, nullable=True)
    moderated_by_admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    moderated_at = db.Column(db.DateTime(timezone=True), nullable=True)
    description_hash = db.Column(db.String(64), nullable=True, index=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    company = db.relationship("CompanyProfile", back_populates="jobs")
    applications = db.relationship("Application", back_populates="job", cascade="all, delete-orphan")
    saved_by = db.relationship("SavedJob", back_populates="job", cascade="all, delete-orphan")

    @property
    def is_publicly_visible(self) -> bool:
        return (
            self.is_active
            and self.moderation_status == "active"
            and self.company is not None
            and self.company.is_approved_and_active
        )


class SavedJob(db.Model):
    __tablename__ = "saved_jobs"
    __table_args__ = (db.UniqueConstraint("student_id", "job_id", name="uq_saved_job_student_job"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    student = db.relationship("User", back_populates="saved_jobs")
    job = db.relationship("Job", back_populates="saved_by")


class Application(db.Model):
    __tablename__ = "applications"
    __table_args__ = (db.UniqueConstraint("job_id", "student_id", name="uq_application_job_student"),)

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_version_id = db.Column(db.Integer, db.ForeignKey("resume_versions.id", ondelete="RESTRICT"), nullable=False)
    status = db.Column(
        db.String(40), nullable=False, default="Applied", index=True
    )  # Applied | Shortlisted | Interview Scheduled | Selected | Rejected
    match_score = db.Column(db.Float, nullable=False, default=0.0)
    match_explanation_json = db.Column(db.JSON, nullable=False, default=dict)
    profile_snapshot_json = db.Column(db.JSON, nullable=False, default=dict)
    consent_confirmed = db.Column(db.Boolean, nullable=False, default=True)
    recruiter_notes = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    job = db.relationship("Job", back_populates="applications")
    student = db.relationship("User", back_populates="applications")
    resume_version = db.relationship("ResumeVersion", back_populates="applications")
    interviews = db.relationship(
        "InterviewSchedule", back_populates="application", cascade="all, delete-orphan", order_by="InterviewSchedule.scheduled_at.desc()"
    )


class InterviewSchedule(db.Model):
    __tablename__ = "interview_schedules"

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True)
    scheduled_by_company_id = db.Column(db.Integer, db.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False)
    scheduled_at = db.Column(db.DateTime(timezone=True), nullable=False)
    mode = db.Column(db.String(64), nullable=False, default="Online Video")  # Online Video | In-Person | Phone
    meeting_link_or_location = db.Column(db.String(500), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(32), nullable=False, default="Scheduled")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    application = db.relationship("Application", back_populates="interviews")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(64), nullable=False, default="info")  # info | interview | moderation | application
    link = db.Column(db.String(300), nullable=True)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="notifications")


class Report(db.Model):
    __tablename__ = "reports"

    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    reported_entity_type = db.Column(db.String(40), nullable=False, index=True)  # company | job | student
    reported_entity_id = db.Column(db.Integer, nullable=False, index=True)
    reported_label = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    evidence_text = db.Column(db.Text, nullable=True)
    evidence_file_path = db.Column(db.String(500), nullable=True)
    status = db.Column(
        db.String(40), nullable=False, default="Pending", index=True
    )  # Pending | Under Investigation | Resolved | Dismissed
    resolution_notes = db.Column(db.Text, nullable=True)
    resolved_by_admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    reporter = db.relationship("User", foreign_keys=[reporter_id])


class ModerationAction(db.Model):
    __tablename__ = "moderation_actions"

    id = db.Column(db.Integer, primary_key=True)
    target_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    target_company_id = db.Column(db.Integer, db.ForeignKey("company_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action_type = db.Column(db.String(64), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    duration_days = db.Column(db.Integer, nullable=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    internal_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class BanRecord(db.Model):
    __tablename__ = "ban_records"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_permanent = db.Column(db.Boolean, nullable=False, default=True)
    reason = db.Column(db.Text, nullable=False)
    internal_notes = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    lifted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    lifted_by_admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="ban_records", foreign_keys=[user_id])


class AccountAppeal(db.Model):
    __tablename__ = "account_appeals"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(32), nullable=False, default="Pending", index=True)  # Pending | Approved | Rejected
    admin_response = db.Column(db.Text, nullable=True)
    reviewed_by_admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    user = db.relationship("User", foreign_keys=[user_id])


class FraudFlag(db.Model):
    __tablename__ = "fraud_flags"

    id = db.Column(db.Integer, primary_key=True)
    entity_type = db.Column(db.String(40), nullable=False, index=True)  # student | company | job | resume
    entity_id = db.Column(db.Integer, nullable=False, index=True)
    entity_label = db.Column(db.String(255), nullable=False)
    rule_code = db.Column(db.String(64), nullable=False, index=True)
    severity = db.Column(db.String(24), nullable=False, default="medium")  # low | medium | high
    reason = db.Column(db.Text, nullable=False)
    details_json = db.Column(db.JSON, nullable=False, default=dict)
    status = db.Column(db.String(32), nullable=False, default="open", index=True)  # open | reviewed | dismissed
    reviewed_by_admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = db.Column(db.String(100), nullable=False, index=True)
    target_type = db.Column(db.String(64), nullable=False, index=True)
    target_id = db.Column(db.Integer, nullable=True)
    target_label = db.Column(db.String(255), nullable=True)
    reason = db.Column(db.Text, nullable=True)
    details_json = db.Column(db.JSON, nullable=False, default=dict)
    ip_address = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    admin = db.relationship("User", foreign_keys=[admin_id])
