import io
from werkzeug.datastructures import FileStorage

from extensions import db
from models import Application, CompanyProfile, Job, User
from services.resume_analyzer import ResumeAnalyzer
from tests.conftest import create_student_user, create_super_admin, make_pdf_bytes


def test_company_registration_pending_block_and_admin_approval_rejection(client, app):
    with app.app_context():
        admin = create_super_admin()
        admin_email = admin.email

    client.post(
        "/company/register",
        data={
            "company_name": "Alpha Corp",
            "recruiter_name": "Alice",
            "official_email": "alice@alphacorp.com",
            "website": "https://alphacorp.com",
            "industry": "FinTech",
            "location": "Mumbai",
            "description": "Financial software.",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    with app.app_context():
        comp_a = CompanyProfile.query.filter_by(official_email="alice@alphacorp.com").first()
        assert comp_a.verification_status == "Pending Verification"
        comp_a_id = comp_a.id

    post_resp = client.post(
        "/company/jobs/new",
        data={"title": "Blocked Job", "location": "Mumbai", "description": "Should fail"},
    )
    assert post_resp.status_code == 403
    with app.app_context():
        assert Job.query.count() == 0

    client.post("/logout")

    client.post(
        "/company/register",
        data={
            "company_name": "Shady Ltd",
            "recruiter_name": "Bob",
            "official_email": "bob@gmail.com",
            "website": "https://shady.example.com",
            "industry": "Staffing",
            "location": "Delhi",
            "description": "Agency",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    with app.app_context():
        comp_b = CompanyProfile.query.filter_by(official_email="bob@gmail.com").first()
        comp_b_id = comp_b.id
    client.post("/logout")

    client.post("/admin/login", data={"email": admin_email, "password": "Admin@1234"})
    client.post(f"/admin/companies/{comp_a_id}/approve", data={"notes": "Verified domain"})
    client.post(f"/admin/companies/{comp_b_id}/reject", data={"reason": "Unverifiable entity"})
    client.post("/logout")

    with app.app_context():
        comp_a = db.session.get(CompanyProfile, comp_a_id)
        comp_b = db.session.get(CompanyProfile, comp_b_id)
        assert comp_a.verification_status == "Approved"
        assert comp_b.verification_status == "Rejected"

    client.post("/login", data={"email": "alice@alphacorp.com", "password": "Password@123"})
    ok_resp = client.post(
        "/company/jobs/new",
        data={
            "title": "Software Engineer",
            "location": "Mumbai",
            "job_type": "Full-time",
            "required_skills": "Python, Flask",
            "description": "Backend engineering role.",
        },
        follow_redirects=True,
    )
    assert ok_resp.status_code == 200
    with app.app_context():
        assert Job.query.filter_by(company_id=comp_a_id, title="Software Engineer").count() == 1


def test_unauthorized_resume_access_prevented(client, app):
    with app.app_context():
        s1 = create_student_user(email="s1@edu.in", name="Student One")
        s2 = create_student_user(email="s2@edu.in", name="Student Two")
        pdf = make_pdf_bytes(["Student One", "SKILLS", "Python, SQL"])
        rv1 = ResumeAnalyzer().process_student_resume(
            s1, FileStorage(stream=io.BytesIO(pdf), filename="s1.pdf"), consent_external_ai=False
        )
        rv1_id = rv1.id
        s1_id = s1.id

        c_user = User(full_name="Rec", email="hr@other.io", role="company", account_status="active")
        c_user.set_password("Company@123")
        db.session.add(c_user)
        db.session.flush()
        comp_other = CompanyProfile(
            user_id=c_user.id,
            company_name="Other Corp",
            recruiter_name="Rec",
            official_email="hr@other.io",
            website="https://other.io",
            industry="IT",
            location="Pune",
            description="Other",
            verification_status="Approved",
        )
        db.session.add(comp_other)
        db.session.commit()
        comp_other_id = comp_other.id

    unauth = client.get(f"/resumes/{rv1_id}/preview")
    assert unauth.status_code == 302

    client.post("/login", data={"email": "s2@edu.in", "password": "Student@123"})
    other_stu = client.get(f"/resumes/{rv1_id}/preview")
    assert other_stu.status_code == 403
    client.post("/logout")

    client.post("/login", data={"email": "hr@other.io", "password": "Company@123"})
    no_app = client.get(f"/resumes/{rv1_id}/preview")
    assert no_app.status_code == 403

    with app.app_context():
        job = Job(
            company_id=comp_other_id,
            title="Backend Intern",
            location="Pune",
            description="Intern",
            required_skills_json=["Python"],
        )
        db.session.add(job)
        db.session.flush()
        db.session.add(
            Application(
                job_id=job.id,
                student_id=s1_id,
                resume_version_id=rv1_id,
                status="Applied",
                match_score=80.0,
            )
        )
        db.session.commit()

    allowed = client.get(f"/resumes/{rv1_id}/preview")
    assert allowed.status_code == 200
    assert allowed.mimetype == "application/pdf"
