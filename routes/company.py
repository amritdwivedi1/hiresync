import hashlib
from datetime import datetime, timezone
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from models import Application, InterviewSchedule, Job, Notification, Report, User
from routes import approved_company_required, role_required
from services.fraud_detector import FraudDetector
from services.recommendation import compute_match
from services.skill_normalizer import normalize_skill_list

company_bp = Blueprint("company", __name__)


@company_bp.route("/company/pending")
@role_required("company")
def pending():
    company = current_user.company_profile
    if company and company.is_approved_and_active:
        return redirect(url_for("company.dashboard"))
    return render_template("company/pending.html", company=company)


@company_bp.route("/company/dashboard")
@approved_company_required
def dashboard():
    company = current_user.company_profile
    jobs = Job.query.filter_by(company_id=company.id).order_by(Job.created_at.desc()).all()
    job_ids = [j.id for j in jobs]
    apps = Application.query.filter(Application.job_id.in_(job_ids)).order_by(Application.created_at.desc()).all() if job_ids else []

    stats = {
        "total_jobs": len(jobs),
        "active_jobs": sum(1 for j in jobs if j.is_active and j.moderation_status == "active"),
        "total_applicants": len(apps),
        "shortlisted": sum(1 for a in apps if a.status == "Shortlisted"),
        "interviews": sum(1 for a in apps if a.status == "Interview Scheduled"),
        "selected": sum(1 for a in apps if a.status == "Selected"),
    }
    notifications = current_user.notifications[:6]
    return render_template("company/dashboard.html", company=company, jobs=jobs, recent_apps=apps[:10], stats=stats, notifications=notifications)


@company_bp.route("/company/jobs/new", methods=["GET", "POST"])
@approved_company_required
def create_job():
    company = current_user.company_profile
    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        location = (request.form.get("location") or "").strip()
        job_type = (request.form.get("job_type") or "Full-time").strip()
        salary_display = (request.form.get("salary_display") or "").strip()
        category = (request.form.get("category") or "").strip()
        education_req = (request.form.get("education_requirement") or "").strip()
        description = (request.form.get("description") or "").strip()
        req_skills_raw = request.form.get("required_skills") or ""
        pref_skills_raw = request.form.get("preferred_skills") or ""
        min_exp_raw = request.form.get("min_experience_months") or "0"

        if not title or not location or not description:
            flash("Job title, location, and description are required.", "danger")
            return render_template("company/job_form.html", job=None)

        try:
            min_exp = max(0, int(min_exp_raw))
        except ValueError:
            min_exp = 0

        req_skills = normalize_skill_list([s.strip() for s in req_skills_raw.split(",") if s.strip()])
        pref_skills = normalize_skill_list([s.strip() for s in pref_skills_raw.split(",") if s.strip()])
        desc_hash = hashlib.sha256(f"{title.lower()}::{description.lower()}".encode("utf-8")).hexdigest()

        job = Job(
            company_id=company.id,
            title=title,
            location=location,
            job_type=job_type,
            salary_display=salary_display or None,
            category=category or None,
            education_requirement=education_req or None,
            description=description,
            required_skills_json=req_skills,
            preferred_skills_json=pref_skills,
            min_experience_months=min_exp,
            is_active=True,
            moderation_status="active",
            description_hash=desc_hash,
        )
        db.session.add(job)
        db.session.flush()
        FraudDetector.check_job_posting(job)
        db.session.commit()

        flash("Job listing published successfully!", "success")
        return redirect(url_for("company.dashboard"))

    return render_template("company/job_form.html", job=None)


@company_bp.route("/company/jobs/<int:job_id>/close", methods=["POST"])
@approved_company_required
def toggle_job_status(job_id: int):
    company = current_user.company_profile
    job = db.session.get(Job, job_id)
    if job is None or job.company_id != company.id:
        abort(403)
    if job.moderation_status in {"suspended", "removed"}:
        flash("This job was moderated by the Super Administrator and cannot be reopened directly.", "warning")
        return redirect(url_for("company.dashboard"))

    if job.is_active:
        job.is_active = False
        job.moderation_status = "closed_by_company"
        flash(f"Job '{job.title}' closed.", "info")
    else:
        job.is_active = True
        job.moderation_status = "active"
        flash(f"Job '{job.title}' reopened.", "success")
    db.session.commit()
    return redirect(url_for("company.dashboard"))


@company_bp.route("/company/jobs/<int:job_id>/applicants")
@approved_company_required
def job_applicants(job_id: int):
    company = current_user.company_profile
    job = db.session.get(Job, job_id)
    if job is None or job.company_id != company.id:
        abort(403)

    sort_by = request.args.get("sort", "match")
    status_filter = request.args.get("status", "")

    query = Application.query.filter_by(job_id=job.id)
    if status_filter:
        query = query.filter_by(status=status_filter)

    apps = query.all()
    # Recompute explanation if missing, keep stored score or fresh score
    enriched = []
    for app in apps:
        cand_profile = app.student.candidate_profile if app.student else None
        match = compute_match(cand_profile, job) if cand_profile else None
        enriched.append((app, cand_profile, match))

    if sort_by == "date":
        enriched.sort(key=lambda item: item[0].created_at, reverse=True)
    else:
        enriched.sort(key=lambda item: item[0].match_score, reverse=True)

    return render_template(
        "company/applicants.html",
        job=job,
        applicants=enriched,
        sort_by=sort_by,
        status_filter=status_filter,
    )


@company_bp.route("/company/applications/<int:app_id>/profile")
@approved_company_required
def view_applicant_profile(app_id: int):
    company = current_user.company_profile
    application = db.session.get(Application, app_id)
    if application is None or application.job.company_id != company.id:
        abort(403)

    cand_profile = application.student.candidate_profile
    match = compute_match(cand_profile, application.job) if cand_profile else None
    return render_template(
        "company/applicant_profile.html",
        application=application,
        student=application.student,
        profile=cand_profile,
        match=match,
    )


@company_bp.route("/company/applications/<int:app_id>/status", methods=["POST"])
@approved_company_required
def update_application_status(app_id: int):
    company = current_user.company_profile
    application = db.session.get(Application, app_id)
    if application is None or application.job.company_id != company.id:
        abort(403)

    new_status = request.form.get("status") or ""
    notes = (request.form.get("recruiter_notes") or "").strip()
    if new_status not in {"Applied", "Shortlisted", "Rejected", "Selected"}:
        flash("Invalid status selection.", "danger")
        return redirect(url_for("company.job_applicants", job_id=application.job_id))

    application.status = new_status
    if notes:
        application.recruiter_notes = notes

    db.session.add(
        Notification(
            user_id=application.student_id,
            title=f"Application Update: {application.job.title}",
            message=f"{company.company_name} updated your application status to '{new_status}'.",
            category="application",
            link=url_for("student.applications"),
        )
    )
    db.session.commit()
    flash(f"Candidate status updated to {new_status}.", "success")
    return redirect(request.referrer or url_for("company.job_applicants", job_id=application.job_id))


@company_bp.route("/company/applications/<int:app_id>/interview", methods=["POST"])
@approved_company_required
def schedule_interview(app_id: int):
    company = current_user.company_profile
    application = db.session.get(Application, app_id)
    if application is None or application.job.company_id != company.id:
        abort(403)

    dt_raw = (request.form.get("scheduled_at") or "").strip()
    mode = (request.form.get("mode") or "Online Video").strip()
    location_or_link = (request.form.get("meeting_link_or_location") or "").strip()
    notes = (request.form.get("notes") or "").strip()

    try:
        scheduled_dt = datetime.fromisoformat(dt_raw)
        if scheduled_dt.tzinfo is None:
            scheduled_dt = scheduled_dt.replace(tzinfo=timezone.utc)
    except ValueError:
        flash("Please provide a valid interview date and time.", "danger")
        return redirect(request.referrer or url_for("company.job_applicants", job_id=application.job_id))

    interview = InterviewSchedule(
        application_id=application.id,
        scheduled_by_company_id=company.id,
        scheduled_at=scheduled_dt,
        mode=mode,
        meeting_link_or_location=location_or_link or None,
        notes=notes or None,
        status="Scheduled",
    )
    application.status = "Interview Scheduled"
    db.session.add(interview)
    db.session.add(
        Notification(
            user_id=application.student_id,
            title=f"Interview Scheduled: {application.job.title}",
            message=(
                f"{company.company_name} scheduled a {mode} interview for "
                f"{scheduled_dt.strftime('%Y-%m-%d %H:%M UTC')}."
                + (f" Link/Location: {location_or_link}" if location_or_link else "")
            ),
            category="interview",
            link=url_for("student.applications"),
        )
    )
    db.session.commit()
    flash("Interview scheduled and student notified!", "success")
    return redirect(request.referrer or url_for("company.job_applicants", job_id=application.job_id))


@company_bp.route("/company/report", methods=["GET", "POST"])
@approved_company_required
def report_candidate():
    company = current_user.company_profile
    # Companies can only see/report students who actually applied to their jobs
    applied_students = (
        User.query.join(Application, Application.student_id == User.id)
        .join(Job, Job.id == Application.job_id)
        .filter(Job.company_id == company.id)
        .distinct()
        .all()
    )

    if request.method == "POST":
        student_id_raw = request.form.get("student_id") or ""
        category = (request.form.get("category") or "").strip()
        description = (request.form.get("description") or "").strip()
        evidence_text = (request.form.get("evidence_text") or "").strip()

        if not student_id_raw.isdigit() or not category or len(description) < 10:
            flash("Please choose an applicant, a report category, and describe the issue.", "danger")
            return render_template("company/report.html", students=applied_students)

        student_id = int(student_id_raw)
        if not any(s.id == student_id for s in applied_students):
            abort(403)

        student = db.session.get(User, student_id)
        label = f"{student.full_name} ({student.email})"
        report = Report(
            reporter_id=current_user.id,
            reported_entity_type="student",
            reported_entity_id=student.id,
            reported_label=label,
            category=category,
            description=description,
            evidence_text=evidence_text or None,
            status="Pending",
        )
        db.session.add(report)
        FraudDetector.flag_from_report("student", student.id, label, category)
        db.session.commit()
        flash("Candidate report submitted for Super Administrator review.", "success")
        return redirect(url_for("company.dashboard"))

    return render_template(
        "company/report.html",
        students=applied_students,
        pre_student_id=request.args.get("student_id", ""),
    )
