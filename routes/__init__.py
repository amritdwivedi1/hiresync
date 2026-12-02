from functools import wraps
from flask import abort, flash, redirect, url_for
from flask_login import current_user, login_required


def role_required(*roles: str):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.account_status != "active":
                abort(403)
            if current_user.role not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def approved_company_required(fn):
    @wraps(fn)
    @role_required("company")
    def wrapper(*args, **kwargs):
        company = current_user.company_profile
        if company is None or not company.is_approved_and_active:
            flash(
                "Your company account must be approved by the Super Administrator before performing recruitment actions.",
                "warning",
            )
            return redirect(url_for("company.pending")), 403
        return fn(*args, **kwargs)
    return wrapper
