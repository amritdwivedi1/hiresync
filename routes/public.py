from datetime import datetime, timezone
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user

from extensions import db
from models import AccountAppeal, CompanyProfile, Job, User
from services.recommendation import compute_match

public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def index():
    total_jobs = (
        Job.query.join(CompanyProfile)
        .filter(
            Job.is_active.is_(True),
            Job.moderation_status == "active",
            CompanyProfile.verification_status == "Approved",
            CompanyProfile.is_deleted.is_(False),
        )
        .count()
    )
    total_companies = CompanyProfile.query.filter_by(verification_status="Approved", is_deleted=False).count()
    total_students = User.query.filter_by(role="student", account_status="active").count()
    featured_jobs = (
        Job.query.join(CompanyProfile)
        .filter(
            Job.is_active.is_(True),
            Job.moderation_status == "active",
            CompanyProfile.verification_status == "Approved",
            CompanyProfile.is_deleted.is_(False),
        )
        .order_by(Job.created_at.desc())
        .limit(6)
        .all()
    )
    return render_template(
        "index.html",
        total_jobs=total_jobs,
        total_companies=total_companies,
        total_students=total_students,
        featured_jobs=featured_jobs,
    )


@public_bp.route("/jobs")
def job_list():
    q = (request.args.get("q") or "").strip()
    job_type = (request.args.get("job_type") or "").strip()
    location = (request.args.get("location") or "").strip()

    query = Job.query.join(CompanyProfile).filter(
        Job.is_active.is_(True),
        Job.moderation_status == "active",
        CompanyProfile.verification_status == "Approved",
        CompanyProfile.is_deleted.is_(False),
    )

    if q:
        like_q = f"%{q}%"
        query = query.filter(
            db.or_(
                Job.title.ilike(like_q),
                Job.description.ilike(like_q),
                CompanyProfile.company_name.ilike(like_q),
            )
        )
    if job_type:
        query = query.filter(Job.job_type == job_type)
    if location:
        query = query.filter(Job.location.ilike(f"%{location}%"))

    jobs = query.order_by(Job.created_at.desc()).all()

    match_map = {}
    if current_user.is_authenticated and current_user.role == "student" and current_user.candidate_profile:
        for job in jobs:
            match_map[job.id] = compute_match(current_user.candidate_profile, job)

    return render_template(
        "jobs/list.html",
        jobs=jobs,
        match_map=match_map,
        q=q,
        job_type=job_type,
        location=location,
    )


@public_bp.route("/jobs/<int:job_id>")
def job_detail(job_id: int):
    job = db.session.get(Job, job_id)
    if job is None:
        return render_template("errors/404.html"), 404

    is_owner_or_admin = current_user.is_authenticated and (
        current_user.role == "super_admin"
        or (current_user.role == "company" and current_user.company_profile and current_user.company_profile.id == job.company_id)
    )
    if not job.is_publicly_visible and not is_owner_or_admin:
        flash("This job listing is no longer active or available.", "warning")
        return redirect(url_for("public.job_list"))

    match_result = None
    already_applied = False
    is_saved = False
    if current_user.is_authenticated and current_user.role == "student":
        if current_user.candidate_profile:
            match_result = compute_match(current_user.candidate_profile, job)
        already_applied = any(a.job_id == job.id for a in current_user.applications)
        is_saved = any(s.job_id == job.id for s in current_user.saved_jobs)

    return render_template(
        "jobs/detail.html",
        job=job,
        match_result=match_result,
        already_applied=already_applied,
        is_saved=is_saved,
    )


@public_bp.route("/account/restricted", methods=["GET", "POST"])
def account_restricted():
    restricted_user_id = session.get("restricted_user_id")
    user = db.session.get(User, restricted_user_id) if restricted_user_id else None

    if request.method == "POST":
        if user is None:
            flash("No restricted account context found. Please sign in to check account status.", "warning")
            return redirect(url_for("auth.login"))
        reason = (request.form.get("appeal_reason") or "").strip()
        if len(reason) < 10:
            flash("Please provide a clear explanation (at least 10 characters) for your review request.", "danger")
        else:
            existing_pending = AccountAppeal.query.filter_by(user_id=user.id, status="Pending").first()
            if existing_pending:
                flash("You already have a pending review request under investigation by the Super Administrator.", "info")
            else:
                db.session.add(AccountAppeal(user_id=user.id, reason=reason, status="Pending"))
                db.session.commit()
                flash("Your review request has been submitted to the Super Administrator.", "success")
        return redirect(url_for("public.account_restricted"))

    existing_appeal = AccountAppeal.query.filter_by(user_id=user.id).order_by(AccountAppeal.created_at.desc()).first() if user else None
    return render_template(
        "errors/account_restricted.html",
        restricted_user=user,
        existing_appeal=existing_appeal,
        now=datetime.now(timezone.utc),
    )
