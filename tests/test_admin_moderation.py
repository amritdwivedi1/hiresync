from extensions import db
from models import AuditLog, BanRecord, CompanyProfile, Job, Report, RevokedSession, User
from services.moderation_service import ModerationService
from tests.conftest import create_student_user, create_super_admin


def test_unauthorized_admin_access_blocked(client, app):
    with app.app_context():
        create_super_admin()
        student = create_student_user(email="normal@stu.edu")
        stu_email = student.email
        stu_id = student.id

    assert client.get("/admin/dashboard").status_code == 302
    assert client.get("/admin/register").status_code == 404

    client.post("/login", data={"email": stu_email, "password": "Student@123"})
    assert client.get("/admin/dashboard").status_code == 403
    assert client.post(f"/admin/users/{stu_id}/moderate", data={"action": "ban", "reason": "x"}).status_code == 403


def test_student_suspension_ban_session_revocation_and_login_block(app):
    with app.app_context():
        admin = create_super_admin()
        student = create_student_user(email="badactor@stu.edu")
        admin_email = admin.email
        stu_email = student.email
        stu_id = student.id

    stu_client = app.test_client()
    stu_client.post("/login", data={"email": stu_email, "password": "Student@123"})
    assert stu_client.get("/student/onboarding").status_code == 200

    admin_client = app.test_client()
    admin_client.post("/admin/login", data={"email": admin_email, "password": "Admin@1234"})
    admin_client.post(
        f"/admin/users/{stu_id}/moderate",
        data={"action": "suspend", "duration_days": "5", "reason": "Spam reports"},
    )

    with app.app_context():
        student = db.session.get(User, stu_id)
        assert student.account_status == "suspended"

    revoked_resp = stu_client.get("/student/onboarding", follow_redirects=False)
    assert revoked_resp.status_code == 302

    admin_client.post(
        f"/admin/users/{stu_id}/moderate",
        data={"action": "ban", "reason": "Confirmed fraudulent activity"},
    )
    with app.app_context():
        student = db.session.get(User, stu_id)
        assert student.account_status == "banned"
        assert BanRecord.query.filter_by(user_id=stu_id, is_active=True).count() == 1
        assert RevokedSession.query.filter_by(user_id=stu_id).count() >= 1

    login_resp = stu_client.post(
        "/login",
        data={"email": stu_email, "password": "Student@123"},
        follow_redirects=False,
    )
    assert login_resp.status_code == 302
    assert "/account/restricted" in login_resp.headers["Location"]
    assert stu_client.get("/student/dashboard").status_code == 302


def test_company_suspension_and_ban_automatically_hide_jobs_and_log_audit(app):
    with app.app_context():
        admin = create_super_admin()
        comp_user = User(full_name="Recruiter", email="hr@badcorp.io", role="company", account_status="active")
        comp_user.set_password("Company@123")
        db.session.add(comp_user)
        db.session.flush()

        comp = CompanyProfile(
            user_id=comp_user.id,
            company_name="BadCorp",
            recruiter_name="Recruiter",
            official_email="hr@badcorp.io",
            website="https://badcorp.io",
            industry="IT",
            location="Delhi",
            description="Test",
            verification_status="Approved",
        )
        db.session.add(comp)
        db.session.flush()

        job = Job(
            company_id=comp.id,
            title="Suspicious Job",
            location="Delhi",
            description="Pay registration fee.",
            required_skills_json=["Python"],
            is_active=True,
            moderation_status="active",
        )
        db.session.add(job)
        db.session.commit()
        assert job.is_publicly_visible is True

        ModerationService.ban_user(comp_user, admin, reason="Recruitment fee scam confirmed")
        db.session.refresh(job)
        db.session.refresh(comp)
        assert comp.verification_status == "Banned"
        assert job.is_active is False
        assert job.moderation_status == "hidden_by_company_status"
        assert job.is_publicly_visible is False

        audit = AuditLog.query.filter_by(action="ACCOUNT_BANNED", target_id=comp_user.id).first()
        assert audit is not None
        assert audit.admin_id == admin.id
        assert "scam" in audit.reason.lower()


def test_report_submission_and_admin_resolution(client, app):
    with app.app_context():
        admin = create_super_admin()
        student = create_student_user(email="reporter@stu.edu")
        comp_user = User(full_name="HR", email="hr@target.io", role="company", account_status="active")
        comp_user.set_password("Company@123")
        db.session.add(comp_user)
        db.session.flush()
        comp = CompanyProfile(
            user_id=comp_user.id,
            company_name="Target Co",
            recruiter_name="HR",
            official_email="hr@target.io",
            website="https://target.io",
            industry="IT",
            location="Pune",
            description="Desc",
            verification_status="Approved",
        )
        db.session.add(comp)
        db.session.commit()
        admin_email = admin.email
        stu_email = student.email
        stu_id = student.id
        comp_id = comp.id

    client.post("/login", data={"email": stu_email, "password": "Student@123"})
    resp = client.post(
        "/student/report",
        data={
            "entity_type": "company",
            "entity_id": str(comp_id),
            "category": "Requests for Recruitment Payments",
            "description": "They asked for ₹2000 upfront security deposit.",
            "evidence_text": "Email screenshot details",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with app.app_context():
        report = Report.query.filter_by(reporter_id=stu_id).first()
        assert report is not None
        assert report.status == "Pending"
        report_id = report.id
    client.post("/logout")

    client.post("/admin/login", data={"email": admin_email, "password": "Admin@1234"})
    client.post(
        f"/admin/reports/{report_id}/resolve",
        data={"status": "Resolved", "resolution_notes": "Company investigated and warned."},
    )
    with app.app_context():
        report = db.session.get(Report, report_id)
        assert report.status == "Resolved"
        assert AuditLog.query.filter_by(action="REPORT_UPDATED", target_id=report_id).count() == 1
