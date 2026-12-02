from datetime import datetime, timezone
from pathlib import Path

import click
from flask import Flask, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, logout_user

from config import Config
from extensions import csrf, db, login_manager, migrate
from models import RevokedSession, User
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.company import company_bp
from routes.public import public_bp
from routes.student import student_bp


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Ensure private storage directories exist
    for key in ("RESUME_STORAGE_DIR", "COMPANY_DOC_STORAGE_DIR", "EVIDENCE_STORAGE_DIR"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    @login_manager.user_loader
    def load_user(user_token: str):
        if not user_token or ":" not in str(user_token):
            return None
        try:
            uid_str, ver_str = str(user_token).split(":", 1)
            uid = int(uid_str)
            ver = int(ver_str)
        except ValueError:
            return None

        user = db.session.get(User, uid)
        if user is None:
            return None

        # Immediate session revocation check
        if user.session_version != ver:
            return None
        revoked = RevokedSession.query.filter_by(user_id=user.id, revoked_session_version=ver).first()
        if revoked is not None:
            return None

        return user

    @app.before_request
    def enforce_account_status():
        # Allow static assets and public restriction appeal page without loop
        if request.endpoint in {"static", "public.account_restricted", "auth.logout"}:
            return None

        if current_user.is_authenticated:
            # Check temporary suspension expiry
            if current_user.account_status == "suspended" and current_user.suspended_until:
                if current_user.suspended_until <= datetime.now(timezone.utc):
                    current_user.account_status = "active"
                    current_user.suspended_until = None
                    current_user.restriction_reason = None
                    if current_user.role == "company" and current_user.company_profile and current_user.company_profile.verification_status == "Suspended":
                        current_user.company_profile.verification_status = (
                            "Approved"
                            if current_user.company_profile.verified_at and not current_user.company_profile.rejection_reason
                            else "Pending Verification"
                        )
                    db.session.commit()

            # Verify session version matches and account is active
            sess_ver = session.get("session_version")
            if sess_ver is not None and sess_ver != current_user.session_version:
                logout_user()
                session.pop("session_version", None)
                flash("Your session has been revoked. Please sign in again.", "danger")
                return redirect(url_for("auth.login"))

            if current_user.account_status in {"banned", "suspended", "soft_deleted"}:
                restricted_id = current_user.id
                logout_user()
                session.pop("session_version", None)
                session["restricted_user_id"] = restricted_id
                flash("Your account is currently restricted and cannot access platform features.", "danger")
                return redirect(url_for("public.account_restricted"))

        return None

    # Register blueprints
    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(company_bp)
    app.register_blueprint(admin_bp)

    # Error handlers
    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("errors/404.html"), 404

    # Secure CLI command to create Super Administrator (never public registration)
    @app.cli.command("create-admin")
    @click.option("--name", prompt="Full Name", help="Super Administrator full name")
    @click.option("--email", prompt="Email Address", help="Super Administrator email")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True, help="Admin password")
    def create_admin(name: str, email: str, password: str):
        """Create a Super Administrator account securely via CLI."""
        clean_email = email.strip().lower()
        if User.query.filter_by(email=clean_email).first():
            click.echo(f"Error: User with email {clean_email} already exists.")
            raise SystemExit(1)
        admin = User(
            full_name=name.strip(),
            email=clean_email,
            role="super_admin",
            account_status="active",
            email_verified=True,
        )
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Super Administrator created: {clean_email}")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5050)
