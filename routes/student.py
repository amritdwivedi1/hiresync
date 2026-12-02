from pathlib import Path
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from extensions import db
from models import Application, CompanyProfile, Job, Notification, Report, ResumeVersion, SavedJob
from routes import role_required
from services.fraud_detector import FraudDetector
from services.moderation_service import ModerationService
from services.pdf_service import PDFValidationError
from services.recommendation import compute_match, rank_jobs_for_student
from services.resume_analyzer import ResumeAnalyzer
from services.skill_normalizer import normalize_skill_list

student_bp = Blueprint("student", __name__)


@student_bp.route("/student/onboarding", methods=["GET", "POST"])
@role_required("student")
def onboarding():
    if request.method == "POST":
        resume_file = request.files.get("resume")
        consent_external = request.form.get("consent_external_ai") == "on"
        analyzer = ResumeAnalyzer()
        try:
            rv = analyzer.process_student_resume(
                student=current_user,
                file_storage=resume_file,
                consent_external_ai=consent_external,
            )
        except PDFValidationError as exc:
            flash(str(exc), "danger")
            return render_template("student/onboarding.html")

        provider_msg = (
            "Local Resume Fallback Analyzer (no external AI used)"
            if rv.used_fallback
            else f"AI Provider ({rv.analysis_provider.title()})"
        )
        flash(
            f"Resume v{rv.version_number} analyzed via {provider_msg}. Your professional profile is ready!",
            "success",
        )
        return redirect(url_for("student.dashboard"))

    return render_template("student/onboarding.html", profile=current_user.candidate_profile)


@student_bp.route("/student/resume/upload", methods=["POST"])
@role_required("student")
def replace_resume():
    """Replace existing resume, generating a new ResumeVersion while keeping old versions on past applications."""
    resume_file = request.files.get("resume")
    consent_external = request.form.get("consent_external_ai") == "on"
    analyzer = ResumeAnalyzer()
    try:
        rv = analyzer.process_student_resume(
            student=current_user,
            file_storage=resume_file,
            consent_external_ai=consent_external,
        )
    except PDFValidationError as exc:
        flash(str(exc), "danger")
        return redirect(request.referrer or url_for("student.dashboard"))

    mode_label = "Local Fallback Analyzer" if rv.used_fallback else f"AI ({rv.analysis_provider})"
    flash(
        f"Uploaded Resume v{rv.version_number} ({mode_label}). Your profile and job compatibility scores have been updated; previous applications preserve their original resume version.",
        "success",
    )
    return redirect(url_for("student.dashboard"))


@student_bp.route("/student/dashboard")
@role_required("student")
def dashboard():
    profile = current_user.candidate_profile
    if profile is None or profile.current_resume_version_id is None:
        return redirect(url_for("student.onboarding"))

    active_jobs = (
        Job.query.join(CompanyProfile)
        .filter(
            Job.is_active.is_(True),
            Job.moderation_status == "active",
            CompanyProfile.verification_status == "Approved",
            CompanyProfile.is_deleted.is_(False),
        )
        .all()
    )
    ranked_jobs = rank_jobs_for_student(profile, active_jobs)
    applications = Application.query.filter_by(student_id=current_user.id).order_by(Application.created_at.desc()).all()
    applied_job_ids = {a.job_id for a in applications}
    saved_job_ids = {s.job_id for s in current_user.saved_jobs}
    current_rv = db.session.get(ResumeVersion, profile.current_resume_version_id)

    interview_notifications = [
        n for n in current_user.notifications if n.category == "interview"
    ][:5]
    all_notifications = current_user.notifications[:8]

    return render_template(
        "student/dashboard.html",
        profile=profile,
        current_rv=current_rv,
        ranked_jobs=ranked_jobs,
        applications=applications,
        applied_job_ids=applied_job_ids,
        saved_job_ids=saved_job_ids,
        interview_notifications=interview_notifications,
        all_notifications=all_notifications,
    )


@student_bp.route("/student/profile", methods=["GET", "POST"])
@role_required("student")
def profile():
    cand_profile = current_user.candidate_profile
    if cand_profile is None:
        return redirect(url_for("student.onboarding"))

    if request.method == "POST":
        edited_fields = list(cand_profile.user_edited_fields_json or [])
        updates = {
            "extracted_full_name": (request.form.get("extracted_full_name") or "").strip(),
            "extracted_phone": (request.form.get("extracted_phone") or "").strip(),
            "location": (request.form.get("location") or "").strip(),
            "professional_headline": (request.form.get("professional_headline") or "").strip(),
            "professional_summary": (request.form.get("professional_summary") or "").strip(),
            "linkedin_url": (request.form.get("linkedin_url") or "").strip(),
            "github_url": (request.form.get("github_url") or "").strip(),
            "portfolio_url": (request.form.get("portfolio_url") or "").strip(),
        }
        for field, val in updates.items():
            if getattr(cand_profile, field) != (val or None):
                setattr(cand_profile, field, val or None)
                if field not in edited_fields:
                    edited_fields.append(field)

        raw_tech = request.form.get("technical_skills")
        if raw_tech is not None:
            new_tech = normalize_skill_list([s.strip() for s in raw_tech.split(",") if s.strip()])
            if new_tech != (cand_profile.technical_skills_json or []):
                cand_profile.technical_skills_json = new_tech
                if "technical_skills" not in edited_fields:
                    edited_fields.append("technical_skills")

        raw_soft = request.form.get("soft_skills")
        if raw_soft is not None:
            new_soft = normalize_skill_list([s.strip() for s in raw_soft.split(",") if s.strip()])
            if new_soft != (cand_profile.soft_skills_json or []):
                cand_profile.soft_skills_json = new_soft
                if "soft_skills" not in edited_fields:
                    edited_fields.append("soft_skills")

        cand_profile.user_edited_fields_json = edited_fields
        if edited_fields:
            cand_profile.profile_source = "user_edited"
        db.session.commit()
        flash("Profile details updated. Your verified account email remains protected.", "success")
        return redirect(url_for("student.profile"))

    current_rv = (
        db.session.get(ResumeVersion, cand_profile.current_resume_version_id)
        if cand_profile.current_resume_version_id
        else None
    )
    resume_versions = current_user.resume_versions
    return render_template(
        "student/profile.html",
        profile=cand_profile,
        current_rv=current_rv,
        resume_versions=resume_versions,
    )


@student_bp.route("/student/jobs/<int:job_id>/save", methods=["POST"])
@role_required("student")
def toggle_save_job(job_id: int):
    job = db.session.get(Job, job_id)
    if job is None or not job.is_publicly_visible:
        abort(404)
    existing = SavedJob.query.filter_by(student_id=current_user.id, job_id=job.id).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        flash("Removed from saved jobs.", "info")
    else:
        db.session.add(SavedJob(student_id=current_user.id, job_id=job.id))
        db.session.commit()
        flash("Job saved to your list.", "success")
    return redirect(request.referrer or url_for("student.dashboard"))


@student_bp.route("/student/saved-jobs")
@role_required("student")
def saved_jobs():
    saved = SavedJob.query.filter_by(student_id=current_user.id).order_by(SavedJob.created_at.desc()).all()
    profile = current_user.candidate_profile
    items = []
    for s in saved:
        if s.job and s.job.is_publicly_visible:
            items.append((s.job, compute_match(profile, s.job)))
    return render_template("student/saved_jobs.html", items=items)


@student_bp.route("/student/jobs/<int:job_id>/apply", methods=["POST"])
@role_required("student")
def apply_job(job_id: int):
    job = db.session.get(Job, job_id)
    if job is None or not job.is_publicly_visible:
        flash("This job is not available for applications.", "danger")
        return redirect(url_for("public.job_list"))

    profile = current_user.candidate_profile
    if profile is None or profile.current_resume_version_id is None:
        flash("Please upload your PDF resume before applying to jobs.", "warning")
        return redirect(url_for("student.onboarding"))

    if request.form.get("confirm_share") != "yes":
        flash("Please confirm before sharing your resume and profile with the company.", "warning")
        return redirect(url_for("public.job_detail", job_id=job.id))

    existing = Application.query.filter_by(job_id=job.id, student_id=current_user.id).first()
    if existing:
        flash("You have already applied to this job.", "info")
        return redirect(url_for("student.applications"))

    rv = db.session.get(ResumeVersion, profile.current_resume_version_id)
    if rv is None:
        flash("Active resume version not found. Please re-upload your resume.", "danger")
        return redirect(url_for("student.onboarding"))

    match = compute_match(profile, job)
    snapshot = {
        "full_name": profile.extracted_full_name or current_user.full_name,
        "verified_email": current_user.email,
        "phone": profile.extracted_phone,
        "location": profile.location,
        "headline": profile.professional_headline,
        "summary": profile.professional_summary,
        "skills": profile.all_skills,
        "total_experience_months": profile.total_experience_months,
        "resume_version_number": rv.version_number,
        "resume_filename": rv.original_filename,
    }

    app_record = Application(
        job_id=job.id,
        student_id=current_user.id,
        resume_version_id=rv.id,
        status="Applied",
        match_score=match.score,
        match_explanation_json=match.to_dict(),
        profile_snapshot_json=snapshot,
        consent_confirmed=True,
    )
    db.session.add(app_record)
    db.session.flush()

    db.session.add(
        Notification(
            user_id=job.company.user_id,
            title=f"New Applicant for {job.title}",
            message=f"{current_user.full_name} applied using Resume v{rv.version_number} ({match.score}% match).",
            category="application",
            link=url_for("company.job_applicants", job_id=job.id),
        )
    )
    FraudDetector.check_application_frequency(current_user)
    db.session.commit()

    flash(f"Application submitted to {job.company.company_name} with {match.score}% compatibility!", "success")
    return redirect(url_for("student.applications"))


@student_bp.route("/student/applications")
@role_required("student")
def applications():
    apps = Application.query.filter_by(student_id=current_user.id).order_by(Application.created_at.desc()).all()
    return render_template("student/applications.html", applications=apps)


@student_bp.route("/student/report", methods=["GET", "POST"])
@role_required("student")
def submit_report():
    companies = CompanyProfile.query.filter_by(is_deleted=False).order_by(CompanyProfile.company_name).all()
    jobs = Job.query.order_by(Job.created_at.desc()).limit(50).all()

    if request.method == "POST":
        entity_type = request.form.get("entity_type") or ""
        entity_id_raw = request.form.get("entity_id") or ""
        category = (request.form.get("category") or "").strip()
        description = (request.form.get("description") or "").strip()
        evidence_text = (request.form.get("evidence_text") or "").strip()

        if entity_type not in {"company", "job"} or not entity_id_raw.isdigit() or not category or len(description) < 10:
            flash("Please select a valid company or job, category, and provide a detailed description.", "danger")
            return render_template("student/report.html", companies=companies, jobs=jobs)

        entity_id = int(entity_id_raw)
        if entity_type == "company":
            target = db.session.get(CompanyProfile, entity_id)
            label = target.company_name if target else f"Company #{entity_id}"
        else:
            target = db.session.get(Job, entity_id)
            label = target.title if target else f"Job #{entity_id}"

        if target is None:
            flash("Selected entity does not exist.", "danger")
            return render_template("student/report.html", companies=companies, jobs=jobs)

        report = Report(
            reporter_id=current_user.id,
            reported_entity_type=entity_type,
            reported_entity_id=entity_id,
            reported_label=label,
            category=category,
            description=description,
            evidence_text=evidence_text or None,
            status="Pending",
        )
        db.session.add(report)
        FraudDetector.flag_from_report(entity_type, entity_id, label, category)
        db.session.commit()
        flash("Thank you. Your report has been submitted to the Super Administrator for investigation.", "success")
        return redirect(url_for("student.dashboard"))

    return render_template(
        "student/report.html",
        companies=companies,
        jobs=jobs,
        pre_type=request.args.get("entity_type", ""),
        pre_id=request.args.get("entity_id", ""),
    )


@student_bp.route("/resumes/<int:version_id>/preview")
@student_bp.route("/resumes/<int:version_id>/download")
@login_required
def access_resume_file(version_id: int):
    """Strictly authorized private resume access for owning student, applied approved company, or super admin."""
    if current_user.account_status != "active":
        abort(403)

    rv = db.session.get(ResumeVersion, version_id)
    if rv is None:
        abort(404)

    authorized = False
    if current_user.role == "super_admin":
        authorized = True
        ModerationService.record_audit(
            admin_id=current_user.id,
            action="SENSITIVE_RESUME_VIEW",
            target_type="resume_version",
            target_id=rv.id,
            target_label=f"Student #{rv.student_id} Resume v{rv.version_number}",
            reason="Administrator accessed private resume file",
        )
        db.session.commit()
    elif current_user.role == "student" and rv.student_id == current_user.id:
        authorized = True
    elif current_user.role == "company" and current_user.company_profile and current_user.company_profile.is_approved_and_active:
        applied_match = (
            Application.query.join(Job)
            .filter(
                Job.company_id == current_user.company_profile.id,
                Application.student_id == rv.student_id,
                Application.resume_version_id == rv.id,
            )
            .first()
        )
        authorized = applied_match is not None

    if not authorized:
        abort(403)

    file_path = Path(rv.file_path)
    if not file_path.exists():
        abort(404)

    as_attachment = request.path.endswith("/download") or request.args.get("download") == "1"
    return send_file(
        file_path,
        mimetype="application/pdf",
        as_attachment=as_attachment,
        download_name=rv.original_filename,
    )
