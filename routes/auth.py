from datetime import datetime, timezone
from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user

from extensions import db
from models import CandidateProfile, CompanyProfile, CompanyVerificationDocument, User
from services.fraud_detector import FraudDetector
from services.pdf_service import save_private_verification_doc

auth_bp = Blueprint("auth", __name__)


def _redirect_for_role(user: User):
    if user.role == "super_admin":
        return redirect(url_for("admin.dashboard"))
    if user.role == "company":
        if user.company_profile and user.company_profile.verification_status == "Approved":
            return redirect(url_for("company.dashboard"))
        return redirect(url_for("company.pending"))
    # Student
    if user.candidate_profile and user.candidate_profile.current_resume_version_id:
        return redirect(url_for("student.dashboard"))
    return redirect(url_for("student.onboarding"))


def _check_account_login_allowed(user: User):
    if user.account_status == "suspended" and user.suspended_until:
        if user.suspended_until <= datetime.now(timezone.utc):
            user.account_status = "active"
            user.suspended_until = None
            user.restriction_reason = None
            if user.role == "company" and user.company_profile and user.company_profile.verification_status == "Suspended":
                user.company_profile.verification_status = (
                    "Approved" if user.company_profile.verified_at and not user.company_profile.rejection_reason else "Pending Verification"
                )
            db.session.commit()
            return True
    if user.account_status in ("banned", "suspended", "soft_deleted"):
        session["restricted_user_id"] = user.id
        return False
    return True


@auth_bp.route("/register", methods=["GET", "POST"])
def student_register():
    """Simplified student registration containing ONLY Full Name, Email, Password, Confirm Password."""
    if current_user.is_authenticated:
        return _redirect_for_role(current_user)

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        if not full_name or not email or not password or not confirm_password:
            flash("All four fields (Full Name, Email Address, Password, Confirm Password) are required.", "danger")
            return render_template("auth/student_register.html", full_name=full_name, email=email)

        if password != confirm_password:
            flash("Password and Confirm Password do not match.", "danger")
            return render_template("auth/student_register.html", full_name=full_name, email=email)

        if len(password) < 8:
            flash("Password must be at least 8 characters long.", "danger")
            return render_template("auth/student_register.html", full_name=full_name, email=email)

        if User.query.filter_by(email=email).first():
            flash("An account with this email address already exists.", "danger")
            return render_template("auth/student_register.html", full_name=full_name, email=email)

        student = User(
            full_name=full_name,
            email=email,
            role="student",
            account_status="active",
            email_verified=True,
        )
        student.set_password(password)
        db.session.add(student)
        db.session.flush()

        profile = CandidateProfile(user_id=student.id, analysis_status="pending", profile_source="pending")
        db.session.add(profile)
        db.session.flush()

        FraudDetector.check_student_registration(student)
        db.session.commit()

        login_user(student)
        session["session_version"] = student.session_version
        flash("Account created! Upload your PDF resume once to automatically build your profile.", "success")
        return redirect(url_for("student.onboarding"))

    return render_template("auth/student_register.html")


@auth_bp.route("/company/register", methods=["GET", "POST"])
def company_register():
    """Separate Company / Recruiter registration page; starts in Pending Verification status."""
    if current_user.is_authenticated:
        return _redirect_for_role(current_user)

    if request.method == "POST":
        company_name = (request.form.get("company_name") or "").strip()
        recruiter_name = (request.form.get("recruiter_name") or "").strip()
        official_email = (request.form.get("official_email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""
        website = (request.form.get("website") or "").strip()
        industry = (request.form.get("industry") or "").strip()
        location = (request.form.get("location") or "").strip()
        description = (request.form.get("description") or "").strip()
        doc_file = request.files.get("verification_document")

        form_vals = {
            "company_name": company_name,
            "recruiter_name": recruiter_name,
            "official_email": official_email,
            "website": website,
            "industry": industry,
            "location": location,
            "description": description,
        }

        if not all([company_name, recruiter_name, official_email, password, confirm_password, website, industry, location, description]):
            flash("Please complete all required company registration fields.", "danger")
            return render_template("auth/company_register.html", **form_vals)

        if password != confirm_password:
            flash("Password and Confirm Password do not match.", "danger")
            return render_template("auth/company_register.html", **form_vals)

        if len(password) < 8:
            flash("Password must be at least 8 characters long.", "danger")
            return render_template("auth/company_register.html", **form_vals)

        if User.query.filter_by(email=official_email).first():
            flash("An account with this official email already exists.", "danger")
            return render_template("auth/company_register.html", **form_vals)

        saved_doc = None
        if doc_file and doc_file.filename:
            try:
                saved_doc = save_private_verification_doc(
                    doc_file,
                    current_app.config["COMPANY_DOC_STORAGE_DIR"],
                    current_app.config.get("MAX_DOC_SIZE_BYTES", 5 * 1024 * 1024),
                )
            except ValueError as exc:
                flash(str(exc), "danger")
                return render_template("auth/company_register.html", **form_vals)

        user = User(
            full_name=recruiter_name,
            email=official_email,
            role="company",
            account_status="active",
            email_verified=True,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()

        company = CompanyProfile(
            user_id=user.id,
            company_name=company_name,
            recruiter_name=recruiter_name,
            official_email=official_email,
            website=website,
            industry=industry,
            location=location,
            description=description,
            verification_status="Pending Verification",
        )
        db.session.add(company)
        db.session.flush()

        if saved_doc:
            db.session.add(
                CompanyVerificationDocument(
                    company_id=company.id,
                    original_filename=saved_doc["original_filename"],
                    stored_filename=saved_doc["stored_filename"],
                    file_path=saved_doc["file_path"],
                    mime_type=saved_doc["mime_type"],
                    file_size=saved_doc["file_size"],
                    file_hash=saved_doc["file_hash"],
                )
            )
            db.session.flush()

        FraudDetector.check_company_registration(company)
        db.session.commit()

        login_user(user)
        session["session_version"] = user.session_version
        flash(
            "Company registered! Your account is currently Pending Verification by the Super Administrator.",
            "info",
        )
        return redirect(url_for("company.pending"))

    return render_template("auth/company_register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return _redirect_for_role(current_user)

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        user = User.query.filter_by(email=email).first()

        if user is None or not user.check_password(password):
            flash("Invalid email address or password.", "danger")
            return render_template("auth/login.html", email=email)

        if user.role == "super_admin":
            flash("Super Administrators must sign in through the dedicated Admin portal.", "warning")
            return redirect(url_for("auth.admin_login"))

        if not _check_account_login_allowed(user):
            return redirect(url_for("public.account_restricted"))

        login_user(user)
        session["session_version"] = user.session_version
        session.pop("restricted_user_id", None)
        return _redirect_for_role(user)

    return render_template("auth/login.html")


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    """Dedicated Super Administrator authentication route."""
    if current_user.is_authenticated:
        if current_user.role == "super_admin":
            return redirect(url_for("admin.dashboard"))
        flash("Access denied. Super Administrator credentials required.", "danger")
        return redirect(url_for("public.index"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        user = User.query.filter_by(email=email, role="super_admin").first()

        if user is None or not user.check_password(password):
            flash("Invalid Super Administrator credentials.", "danger")
            return render_template("auth/admin_login.html", email=email)

        if not _check_account_login_allowed(user):
            return redirect(url_for("public.account_restricted"))

        login_user(user)
        session["session_version"] = user.session_version
        return redirect(url_for("admin.dashboard"))

    return render_template("auth/admin_login.html")


@auth_bp.route("/logout", methods=["POST", "GET"])
def logout():
    logout_user()
    session.pop("session_version", None)
    flash("You have been signed out.", "info")
    return redirect(url_for("public.index"))
