from datetime import datetime, timedelta, timezone
from flask import request

from extensions import db
from models import (
    AuditLog,
    BanRecord,
    CompanyProfile,
    Job,
    ModerationAction,
    Notification,
    Report,
    RevokedSession,
    User,
)


def _client_ip() -> str | None:
    try:
        return request.remote_addr
    except RuntimeError:
        return None


class ModerationService:
    """Centralizes administrative moderation, session revocation, notifications, and immutable audit logs."""

    @staticmethod
    def record_audit(
        admin_id: int | None,
        action: str,
        target_type: str,
        target_id: int | None,
        target_label: str,
        reason: str | None = None,
        details: dict | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            admin_id=admin_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            target_label=target_label[:255] if target_label else None,
            reason=reason,
            details_json=details or {},
            ip_address=_client_ip(),
        )
        db.session.add(entry)
        return entry

    @staticmethod
    def revoke_user_sessions(user: User, reason: str, admin_id: int | None) -> None:
        revoked = RevokedSession(
            user_id=user.id,
            revoked_session_version=user.session_version,
            reason=reason[:255],
            revoked_by_admin_id=admin_id,
        )
        db.session.add(revoked)
        user.session_version += 1

    @staticmethod
    def _hide_company_jobs(company: CompanyProfile, reason: str, admin_id: int | None) -> int:
        active_jobs = Job.query.filter_by(company_id=company.id, is_active=True).all()
        count = 0
        for job in active_jobs:
            job.is_active = False
            job.moderation_status = "hidden_by_company_status"
            job.moderation_reason = reason
            job.moderated_by_admin_id = admin_id
            job.moderated_at = datetime.now(timezone.utc)
            count += 1
        return count

    @classmethod
    def approve_company(cls, company: CompanyProfile, admin: User, notes: str = "") -> None:
        company.verification_status = "Approved"
        company.verified_by_admin_id = admin.id
        company.verified_at = datetime.now(timezone.utc)
        company.rejection_reason = None
        if company.user and company.user.account_status != "active":
            company.user.account_status = "active"
            company.user.restriction_reason = None
            company.user.suspended_until = None

        db.session.add(
            ModerationAction(
                target_user_id=company.user_id,
                target_company_id=company.id,
                admin_id=admin.id,
                action_type="approve_company",
                reason=notes or "Company profile and submitted details approved by Super Administrator.",
                internal_notes=notes or None,
            )
        )
        db.session.add(
            Notification(
                user_id=company.user_id,
                title="Company Account Approved",
                message="Your company profile has been approved by the Super Administrator. You can now publish jobs and manage applicants.",
                category="moderation",
                link="/company/dashboard",
            )
        )
        cls.record_audit(
            admin_id=admin.id,
            action="COMPANY_APPROVED",
            target_type="company",
            target_id=company.id,
            target_label=company.company_name,
            reason=notes or "Approved after administrative review",
        )
        db.session.commit()

    @classmethod
    def reject_company(cls, company: CompanyProfile, admin: User, reason: str, notes: str = "") -> None:
        if not reason.strip():
            raise ValueError("Rejection reason is required.")
        company.verification_status = "Rejected"
        company.rejection_reason = reason.strip()
        company.verified_by_admin_id = admin.id
        company.verified_at = datetime.now(timezone.utc)

        db.session.add(
            ModerationAction(
                target_user_id=company.user_id,
                target_company_id=company.id,
                admin_id=admin.id,
                action_type="reject_company",
                reason=reason.strip(),
                internal_notes=notes or None,
            )
        )
        db.session.add(
            Notification(
                user_id=company.user_id,
                title="Company Verification Rejected",
                message=f"Your company verification request was rejected. Reason: {reason.strip()}",
                category="moderation",
                link="/company/pending",
            )
        )
        cls.record_audit(
            admin_id=admin.id,
            action="COMPANY_REJECTED",
            target_type="company",
            target_id=company.id,
            target_label=company.company_name,
            reason=reason.strip(),
        )
        db.session.commit()

    @classmethod
    def suspend_user(
        cls,
        user: User,
        admin: User,
        reason: str,
        duration_days: int = 7,
        internal_notes: str = "",
    ) -> None:
        if user.role == "super_admin":
            raise ValueError("Super Administrator accounts cannot be suspended via moderation.")
        if not reason.strip():
            raise ValueError("Suspension reason is required.")
        days = max(1, int(duration_days or 7))
        expires_at = datetime.now(timezone.utc) + timedelta(days=days)

        user.account_status = "suspended"
        user.suspended_until = expires_at
        user.restriction_reason = reason.strip()
        cls.revoke_user_sessions(user, f"Suspended: {reason.strip()}", admin.id)

        hidden_jobs = 0
        target_company_id = None
        if user.role == "company" and user.company_profile:
            user.company_profile.verification_status = "Suspended"
            target_company_id = user.company_profile.id
            hidden_jobs = cls._hide_company_jobs(
                user.company_profile,
                f"Automatically hidden due to company suspension: {reason.strip()}",
                admin.id,
            )

        db.session.add(
            ModerationAction(
                target_user_id=user.id,
                target_company_id=target_company_id,
                admin_id=admin.id,
                action_type="suspend",
                reason=reason.strip(),
                duration_days=days,
                expires_at=expires_at,
                internal_notes=internal_notes or None,
            )
        )
        db.session.add(
            Notification(
                user_id=user.id,
                title="Account Temporarily Suspended",
                message=f"Your account has been suspended for {days} days. Reason: {reason.strip()}",
                category="moderation",
                link="/account/restricted",
            )
        )
        action_code = "COMPANY_SUSPENDED" if user.role == "company" else "STUDENT_SUSPENDED"
        cls.record_audit(
            admin_id=admin.id,
            action=action_code,
            target_type=user.role,
            target_id=user.id,
            target_label=f"{user.full_name} ({user.email})",
            reason=reason.strip(),
            details={"duration_days": days, "hidden_jobs": hidden_jobs},
        )
        db.session.commit()

    @classmethod
    def ban_user(
        cls,
        user: User,
        admin: User,
        reason: str,
        internal_notes: str = "",
    ) -> None:
        if user.role == "super_admin":
            raise ValueError("Super Administrator accounts cannot be banned.")
        if not reason.strip():
            raise ValueError("Ban reason is required.")

        user.account_status = "banned"
        user.suspended_until = None
        user.restriction_reason = reason.strip()
        cls.revoke_user_sessions(user, f"Permanently banned: {reason.strip()}", admin.id)

        hidden_jobs = 0
        target_company_id = None
        if user.role == "company" and user.company_profile:
            user.company_profile.verification_status = "Banned"
            target_company_id = user.company_profile.id
            hidden_jobs = cls._hide_company_jobs(
                user.company_profile,
                f"Automatically hidden due to permanent company ban: {reason.strip()}",
                admin.id,
            )

        db.session.add(
            BanRecord(
                user_id=user.id,
                admin_id=admin.id,
                is_permanent=True,
                reason=reason.strip(),
                internal_notes=internal_notes or None,
                is_active=True,
            )
        )
        db.session.add(
            ModerationAction(
                target_user_id=user.id,
                target_company_id=target_company_id,
                admin_id=admin.id,
                action_type="ban",
                reason=reason.strip(),
                internal_notes=internal_notes or None,
            )
        )
        db.session.add(
            Notification(
                user_id=user.id,
                title="Account Permanently Banned",
                message=f"Your account has been permanently banned. Reason: {reason.strip()}",
                category="moderation",
                link="/account/restricted",
            )
        )
        cls.record_audit(
            admin_id=admin.id,
            action="ACCOUNT_BANNED",
            target_type=user.role,
            target_id=user.id,
            target_label=f"{user.full_name} ({user.email})",
            reason=reason.strip(),
            details={"hidden_jobs": hidden_jobs},
        )
        db.session.commit()

    @classmethod
    def restore_user(cls, user: User, admin: User, reason: str, internal_notes: str = "") -> None:
        if not reason.strip():
            raise ValueError("Restoration reason is required.")

        user.account_status = "active"
        user.suspended_until = None
        user.restriction_reason = None
        user.deleted_at = None

        # Deactivate active ban records if restored by Super Admin
        BanRecord.query.filter_by(user_id=user.id, is_active=True).update(
            {"is_active": False, "lifted_at": datetime.now(timezone.utc), "lifted_by_admin_id": admin.id}
        )

        target_company_id = None
        if user.role == "company" and user.company_profile:
            target_company_id = user.company_profile.id
            user.company_profile.is_deleted = False
            # Restore to Approved if previously verified, else Pending Verification
            if user.company_profile.verified_at is not None and not user.company_profile.rejection_reason:
                user.company_profile.verification_status = "Approved"
            else:
                user.company_profile.verification_status = "Pending Verification"

        db.session.add(
            ModerationAction(
                target_user_id=user.id,
                target_company_id=target_company_id,
                admin_id=admin.id,
                action_type="restore",
                reason=reason.strip(),
                internal_notes=internal_notes or None,
            )
        )
        db.session.add(
            Notification(
                user_id=user.id,
                title="Account Restored",
                message=f"Your account has been restored by an administrator. Note: {reason.strip()}",
                category="moderation",
                link="/",
            )
        )
        cls.record_audit(
            admin_id=admin.id,
            action="ACCOUNT_RESTORED",
            target_type=user.role,
            target_id=user.id,
            target_label=f"{user.full_name} ({user.email})",
            reason=reason.strip(),
        )
        db.session.commit()

    @classmethod
    def soft_delete_user(cls, user: User, admin: User, reason: str) -> None:
        if user.role == "super_admin":
            raise ValueError("Cannot delete Super Administrator account.")
        if not reason.strip():
            raise ValueError("Deletion reason is required.")

        user.account_status = "soft_deleted"
        user.deleted_at = datetime.now(timezone.utc)
        user.restriction_reason = reason.strip()
        cls.revoke_user_sessions(user, f"Soft deleted: {reason.strip()}", admin.id)

        target_company_id = None
        if user.role == "company" and user.company_profile:
            target_company_id = user.company_profile.id
            user.company_profile.is_deleted = True
            user.company_profile.verification_status = "Banned"
            cls._hide_company_jobs(user.company_profile, f"Company removed: {reason.strip()}", admin.id)

        db.session.add(
            ModerationAction(
                target_user_id=user.id,
                target_company_id=target_company_id,
                admin_id=admin.id,
                action_type="soft_delete",
                reason=reason.strip(),
            )
        )
        cls.record_audit(
            admin_id=admin.id,
            action="ACCOUNT_SOFT_DELETED",
            target_type=user.role,
            target_id=user.id,
            target_label=f"{user.full_name} ({user.email})",
            reason=reason.strip(),
        )
        db.session.commit()

    @classmethod
    def moderate_job(cls, job: Job, admin: User, new_status: str, reason: str) -> None:
        if new_status not in {"active", "suspended", "removed", "closed_by_company"}:
            raise ValueError("Invalid job moderation status.")
        if not reason.strip():
            raise ValueError("Moderation reason is required.")

        job.moderation_status = new_status
        job.is_active = new_status == "active"
        job.moderation_reason = reason.strip()
        job.moderated_by_admin_id = admin.id
        job.moderated_at = datetime.now(timezone.utc)

        if job.company:
            db.session.add(
                Notification(
                    user_id=job.company.user_id,
                    title=f"Job Listing Updated: {job.title}",
                    message=f"Listing status changed to '{new_status}' by administrator. Reason: {reason.strip()}",
                    category="moderation",
                    link="/company/dashboard",
                )
            )

        action_map = {
            "removed": "JOB_REMOVED",
            "suspended": "JOB_SUSPENDED",
            "active": "JOB_RESTORED",
            "closed_by_company": "JOB_CLOSED_BY_ADMIN",
        }
        cls.record_audit(
            admin_id=admin.id,
            action=action_map[new_status],
            target_type="job",
            target_id=job.id,
            target_label=job.title,
            reason=reason.strip(),
        )
        db.session.commit()

    @classmethod
    def resolve_report(cls, report: Report, admin: User, new_status: str, resolution_notes: str) -> None:
        if new_status not in {"Pending", "Under Investigation", "Resolved", "Dismissed"}:
            raise ValueError("Invalid report status.")
        report.status = new_status
        report.resolution_notes = resolution_notes.strip()
        report.resolved_by_admin_id = admin.id
        if new_status in {"Resolved", "Dismissed"}:
            report.resolved_at = datetime.now(timezone.utc)

        cls.record_audit(
            admin_id=admin.id,
            action="REPORT_UPDATED",
            target_type="report",
            target_id=report.id,
            target_label=f"Report #{report.id} ({report.reported_entity_type}:{report.reported_entity_id})",
            reason=resolution_notes.strip() or f"Status set to {new_status}",
            details={"new_status": new_status},
        )
        db.session.commit()
