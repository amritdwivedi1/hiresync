from datetime import datetime, timedelta, timezone
from pathlib import Path
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from extensions import db
from models import (
    AccountAppeal,
    Application,
    AuditLog,
    BanRecord,
    CompanyProfile,
    CompanyVerificationDocument,
    FraudFlag,
    Job,
    ModerationAction,
    Report,
    User,
)
from routes import role_required
from services.moderation_service import ModerationService

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@role_required("super_admin")
def dashboard():
    stats = {
        "total_students": User.query.filter_by(role="student").filter(User.account_status != "soft_deleted").count(),
        "total_companies": CompanyProfile.query.filter_by(is_deleted=False).count(),
        "approved_companies": CompanyProfile.query.filter_by(verification_status="Approved", is_deleted=False).count(),
        "pending_companies": CompanyProfile.query.filter_by(verification_status="Pending Verification", is_deleted=False).count(),
        "suspended_accounts": User.query.filter_by(account_status="suspended").count(),
        "banned_accounts": User.query.filter_by(account_status="banned").count(),
        "active_jobs": Job.query.filter_by(is_active=True, moderation_status="active").count(),
        "removed_jobs": Job.query.filter(Job.moderation_status.in_(["removed", "suspended", "hidden_by_company_status"])).count(),
        "total_applications": Application.query.count(),
        "pending_reports": Report.query.filter(Report.status.in_(["Pending", "Under Investigation"])).count(),
        "open_fraud_flags": FraudFlag.query.filter_by(status="open").count(),
        "pending_appeals": AccountAppeal.query.filter_by(status="Pending").count(),
    }

    recent_audit = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(10).all()
    pending_company_list = CompanyProfile.query.filter_by(
        verification_status="Pending Verification", is_deleted=False
    ).order_by(CompanyProfile.created_at.desc()).limit(5).all()
    open_flags = FraudFlag.query.filter_by(status="open").order_by(FraudFlag.created_at.desc()).limit(6).all()

    # 7-day registration trends
    today = datetime.now(timezone.utc).date()
    trends = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        day_start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        day_end = day_start + timedelta(days=1)
        stu_cnt = User.query.filter(
            User.role == "student", User.created_at >= day_start, User.created_at < day_end
        ).count()
        comp_cnt = User.query.filter(
            User.role == "company", User.created_at >= day_start, User.created_at < day_end
        ).count()
        trends.append({"date": day.strftime("%b %d"), "students": stu_cnt, "companies": comp_cnt})

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        recent_audit=recent_audit,
        pending_company_list=pending_company_list,
        open_flags=open_flags,
        trends=trends,
    )


@admin_bp.route("/students")
@role_required("super_admin")
def students():
    q = (request.args.get("q") or "").strip()
    status_filter = (request.args.get("status") or "").strip()
    query = User.query.filter_by(role="student")
    if q:
        query = query.filter(db.or_(User.full_name.ilike(f"%{q}%"), User.email.ilike(f"%{q}%")))
    if status_filter:
        query = query.filter_by(account_status=status_filter)

    student_list = query.order_by(User.created_at.desc()).all()
    flagged_ids = {
        f.entity_id for f in FraudFlag.query.filter_by(entity_type="student", status="open").all()
    }
    return render_template(
        "admin/students.html",
        students=student_list,
        flagged_ids=flagged_ids,
        q=q,
        status_filter=status_filter,
    )


@admin_bp.route("/students/<int:user_id>")
@role_required("super_admin")
def student_detail(user_id: int):
    student = db.session.get(User, user_id)
    if student is None or student.role != "student":
        abort(404)
    flags = FraudFlag.query.filter_by(entity_type="student", entity_id=student.id).order_by(FraudFlag.created_at.desc()).all()
    reports = Report.query.filter_by(reported_entity_type="student", reported_entity_id=student.id).order_by(Report.created_at.desc()).all()
    history = ModerationAction.query.filter_by(target_user_id=student.id).order_by(ModerationAction.created_at.desc()).all()
    ModerationService.record_audit(
        admin_id=current_user.id,
        action="SENSITIVE_STUDENT_VIEW",
        target_type="student",
        target_id=student.id,
        target_label=f"{student.full_name} ({student.email})",
        reason="Administrator reviewed student profile & moderation history",
    )
    db.session.commit()
    return render_template(
        "admin/student_detail.html",
        student=student,
        profile=student.candidate_profile,
        flags=flags,
        reports=reports,
        history=history,
    )


@admin_bp.route("/companies")
@role_required("super_admin")
def companies():
    status_filter = (request.args.get("status") or "").strip()
    q = (request.args.get("q") or "").strip()
    query = CompanyProfile.query.filter_by(is_deleted=False)
    if status_filter:
        query = query.filter_by(verification_status=status_filter)
    if q:
        query = query.filter(
            db.or_(CompanyProfile.company_name.ilike(f"%{q}%"), CompanyProfile.official_email.ilike(f"%{q}%"))
        )
    company_list = query.order_by(CompanyProfile.created_at.desc()).all()
    flagged_ids = {
        f.entity_id for f in FraudFlag.query.filter_by(entity_type="company", status="open").all()
    }
    return render_template(
        "admin/companies.html",
        companies=company_list,
        flagged_ids=flagged_ids,
        status_filter=status_filter,
        q=q,
    )


@admin_bp.route("/companies/<int:company_id>")
@role_required("super_admin")
def company_detail(company_id: int):
    company = db.session.get(CompanyProfile, company_id)
    if company is None:
        abort(404)
    flags = FraudFlag.query.filter_by(entity_type="company", entity_id=company.id).order_by(FraudFlag.created_at.desc()).all()
    reports = Report.query.filter_by(reported_entity_type="company", reported_entity_id=company.id).order_by(Report.created_at.desc()).all()
    history = ModerationAction.query.filter_by(target_company_id=company.id).order_by(ModerationAction.created_at.desc()).all()
    return render_template(
        "admin/company_detail.html",
        company=company,
        flags=flags,
        reports=reports,
        history=history,
    )


@admin_bp.route("/company-docs/<int:doc_id>")
@role_required("super_admin")
def view_company_doc(doc_id: int):
    doc = db.session.get(CompanyVerificationDocument, doc_id)
    if doc is None:
        abort(404)
    ModerationService.record_audit(
        admin_id=current_user.id,
        action="SENSITIVE_COMPANY_DOC_VIEW",
        target_type="company_document",
        target_id=doc.id,
        target_label=f"{doc.company.company_name}: {doc.original_filename}",
        reason="Administrator inspected company verification document",
    )
    db.session.commit()
    path = Path(doc.file_path)
    if not path.exists():
        abort(404)
    return send_file(path, mimetype=doc.mime_type, as_attachment=False, download_name=doc.original_filename)


@admin_bp.route("/companies/<int:company_id>/approve", methods=["POST"])
@role_required("super_admin")
def approve_company(company_id: int):
    company = db.session.get(CompanyProfile, company_id)
    if company is None:
        abort(404)
    notes = (request.form.get("notes") or "").strip()
    ModerationService.approve_company(company, current_user, notes=notes)
    flash(f"Company '{company.company_name}' approved.", "success")
    return redirect(request.referrer or url_for("admin.company_detail", company_id=company.id))


@admin_bp.route("/companies/<int:company_id>/reject", methods=["POST"])
@role_required("super_admin")
def reject_company(company_id: int):
    company = db.session.get(CompanyProfile, company_id)
    if company is None:
        abort(404)
    reason = (request.form.get("reason") or "").strip()
    notes = (request.form.get("notes") or "").strip()
    try:
        ModerationService.reject_company(company, current_user, reason=reason, notes=notes)
        flash(f"Company '{company.company_name}' rejected.", "warning")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("admin.company_detail", company_id=company.id))


@admin_bp.route("/users/<int:user_id>/moderate", methods=["POST"])
@role_required("super_admin")
def moderate_user(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    action = (request.form.get("action") or "").strip()
    reason = (request.form.get("reason") or "").strip()
    internal_notes = (request.form.get("internal_notes") or "").strip()
    duration_days = request.form.get("duration_days") or "7"

    try:
        if action == "suspend":
            ModerationService.suspend_user(
                user, current_user, reason=reason, duration_days=int(duration_days), internal_notes=internal_notes
            )
            flash(f"Account {user.email} suspended for {duration_days} days.", "warning")
        elif action == "ban":
            ModerationService.ban_user(user, current_user, reason=reason, internal_notes=internal_notes)
            flash(f"Account {user.email} permanently banned and active sessions revoked.", "danger")
        elif action == "restore":
            ModerationService.restore_user(user, current_user, reason=reason, internal_notes=internal_notes)
            flash(f"Account {user.email} restored to active status.", "success")
        elif action == "soft_delete":
            ModerationService.soft_delete_user(user, current_user, reason=reason)
            flash(f"Account {user.email} soft-deleted.", "info")
        elif action == "permanent_delete":
            confirm_email = (request.form.get("confirm_email") or "").strip().lower()
            if confirm_email != user.email.lower():
                raise ValueError("Confirmation email did not match. Permanent deletion aborted.")
            if user.account_status != "soft_deleted":
                raise ValueError("Account must be soft-deleted first under data retention policy before permanent deletion.")
            retention_days = int(current_app.config.get("DATA_RETENTION_DAYS", 30))
            if user.deleted_at and (datetime.now(timezone.utc) - user.deleted_at).days < retention_days and request.form.get("override_retention") != "yes":
                raise ValueError(f"Retention window ({retention_days} days) has not elapsed; explicit fraud override required.")
            label = f"{user.full_name} ({user.email})"
            ModerationService.record_audit(
                admin_id=current_user.id,
                action="ACCOUNT_PERMANENTLY_DELETED",
                target_type=user.role,
                target_id=user.id,
                target_label=label,
                reason=reason or "Permanent deletion after retention confirmation",
            )
            db.session.delete(user)
            db.session.commit()
            flash(f"Account {label} permanently removed.", "danger")
            return redirect(url_for("admin.moderation"))
        else:
            flash("Unknown moderation action.", "danger")
    except ValueError as exc:
        flash(str(exc), "danger")

    return redirect(request.referrer or url_for("admin.dashboard"))


@admin_bp.route("/jobs")
@role_required("super_admin")
def jobs():
    q = (request.args.get("q") or "").strip()
    status_filter = (request.args.get("status") or "").strip()
    query = Job.query.join(CompanyProfile)
    if q:
        query = query.filter(db.or_(Job.title.ilike(f"%{q}%"), CompanyProfile.company_name.ilike(f"%{q}%")))
    if status_filter:
        query = query.filter(Job.moderation_status == status_filter)
    job_list = query.order_by(Job.created_at.desc()).all()
    flagged_job_ids = {f.entity_id for f in FraudFlag.query.filter_by(entity_type="job", status="open").all()}
    return render_template("admin/jobs.html", jobs=job_list, flagged_job_ids=flagged_job_ids, q=q, status_filter=status_filter)


@admin_bp.route("/jobs/<int:job_id>/moderate", methods=["POST"])
@role_required("super_admin")
def moderate_job(job_id: int):
    job = db.session.get(Job, job_id)
    if job is None:
        abort(404)
    new_status = request.form.get("status") or ""
    reason = (request.form.get("reason") or "").strip()
    try:
        ModerationService.moderate_job(job, current_user, new_status=new_status, reason=reason)
        flash(f"Job '{job.title}' updated to {new_status}.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("admin.jobs"))


@admin_bp.route("/reports")
@role_required("super_admin")
def reports():
    status_filter = (request.args.get("status") or "").strip()
    query = Report.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    report_list = query.order_by(Report.created_at.desc()).all()
    return render_template("admin/reports.html", reports=report_list, status_filter=status_filter)


@admin_bp.route("/reports/<int:report_id>/resolve", methods=["POST"])
@role_required("super_admin")
def resolve_report(report_id: int):
    report = db.session.get(Report, report_id)
    if report is None:
        abort(404)
    new_status = request.form.get("status") or ""
    notes = (request.form.get("resolution_notes") or "").strip()
    try:
        ModerationService.resolve_report(report, current_user, new_status=new_status, resolution_notes=notes)
        flash(f"Report #{report.id} updated to {new_status}.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.reports"))


@admin_bp.route("/moderation")
@role_required("super_admin")
def moderation():
    restricted_users = (
        User.query.filter(User.account_status.in_(["suspended", "banned", "soft_deleted"]))
        .order_by(User.updated_at.desc())
        .all()
    )
    ban_records = BanRecord.query.order_by(BanRecord.created_at.desc()).limit(30).all()
    appeals = AccountAppeal.query.order_by(AccountAppeal.created_at.desc()).all()
    return render_template(
        "admin/moderation.html",
        restricted_users=restricted_users,
        ban_records=ban_records,
        appeals=appeals,
    )


@admin_bp.route("/appeals/<int:appeal_id>/review", methods=["POST"])
@role_required("super_admin")
def review_appeal(appeal_id: int):
    appeal = db.session.get(AccountAppeal, appeal_id)
    if appeal is None:
        abort(404)
    decision = request.form.get("decision") or ""
    response_text = (request.form.get("admin_response") or "").strip()
    if decision not in {"Approved", "Rejected"}:
        flash("Invalid appeal decision.", "danger")
        return redirect(url_for("admin.moderation"))

    appeal.status = decision
    appeal.admin_response = response_text
    appeal.reviewed_by_admin_id = current_user.id
    appeal.reviewed_at = datetime.now(timezone.utc)

    if decision == "Approved" and appeal.user:
        ModerationService.restore_user(appeal.user, current_user, reason=f"Appeal approved: {response_text or 'Reviewed by Super Admin'}")
    else:
        ModerationService.record_audit(
            admin_id=current_user.id,
            action="APPEAL_REJECTED",
            target_type="appeal",
            target_id=appeal.id,
            target_label=f"Appeal #{appeal.id} by {appeal.user.email if appeal.user else appeal.user_id}",
            reason=response_text or "Appeal rejected",
        )
        db.session.commit()

    flash(f"Appeal #{appeal.id} marked as {decision}.", "success")
    return redirect(url_for("admin.moderation"))


@admin_bp.route("/fraud-flags")
@role_required("super_admin")
def fraud_flags():
    status_filter = (request.args.get("status") or "open").strip()
    query = FraudFlag.query
    if status_filter and status_filter != "all":
        query = query.filter_by(status=status_filter)
    flags = query.order_by(FraudFlag.created_at.desc()).all()
    return render_template("admin/fraud_flags.html", flags=flags, status_filter=status_filter)


@admin_bp.route("/fraud-flags/<int:flag_id>/update", methods=["POST"])
@role_required("super_admin")
def update_fraud_flag(flag_id: int):
    flag = db.session.get(FraudFlag, flag_id)
    if flag is None:
        abort(404)
    new_status = request.form.get("status") or ""
    if new_status not in {"reviewed", "dismissed"}:
        flash("Invalid flag status.", "danger")
        return redirect(url_for("admin.fraud_flags"))
    flag.status = new_status
    flag.reviewed_by_admin_id = current_user.id
    flag.reviewed_at = datetime.now(timezone.utc)
    ModerationService.record_audit(
        admin_id=current_user.id,
        action="FRAUD_FLAG_REVIEWED",
        target_type=flag.entity_type,
        target_id=flag.entity_id,
        target_label=flag.entity_label,
        reason=f"Fraud flag {flag.rule_code} marked {new_status}",
    )
    db.session.commit()
    flash(f"Flag #{flag.id} marked as {new_status}.", "success")
    return redirect(url_for("admin.fraud_flags"))


@admin_bp.route("/audit-logs")
@role_required("super_admin")
def audit_logs():
    action_filter = (request.args.get("action") or "").strip()
    query = AuditLog.query
    if action_filter:
        query = query.filter(AuditLog.action.ilike(f"%{action_filter}%"))
    logs = query.order_by(AuditLog.created_at.desc()).limit(200).all()
    return render_template("admin/audit_logs.html", logs=logs, action_filter=action_filter)
