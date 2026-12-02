import io

from extensions import db
from models import Application, CompanyProfile, Job, ResumeVersion, User
from services.recommendation import rank_jobs_for_student
from tests.conftest import make_pdf_bytes


def test_minimal_student_signup_and_onboarding_flow(client, app):
    resp = client.get("/register")
    assert resp.status_code == 200
    assert b"Full Name" in resp.data
    assert b"Confirm Password" in resp.data
    assert b"Work Experience" not in resp.data

    reg_resp = client.post(
        "/register",
        data={
            "full_name": "Neha Gupta",
            "email": "neha@college.edu",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
        follow_redirects=False,
    )
    assert reg_resp.status_code == 302
    assert "/student/onboarding" in reg_resp.headers["Location"]

    pdf_bytes = make_pdf_bytes([
        "Neha Gupta",
        "Python & Flask Engineer",
        "SKILLS",
        "Python, Flask, PostgreSQL, REST APIs, Git",
        "EDUCATION",
        "MCA, Pune University, 2025",
    ])
    up_resp = client.post(
        "/student/onboarding",
        data={"resume": (io.BytesIO(pdf_bytes), "neha_cv.pdf"), "consent_external_ai": ""},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert up_resp.status_code == 200
    assert b"Analyzed via Local Fallback" in up_resp.data
    assert b"Neha Gupta" in up_resp.data


def test_resume_replacement_preserves_applied_version_and_recalculates_matches(client, app):
    with app.app_context():
        comp_user = User(full_name="Recruiter", email="hr@acme.io", role="company", account_status="active")
        comp_user.set_password("Company@123")
        db.session.add(comp_user)
        db.session.flush()
        comp = CompanyProfile(
            user_id=comp_user.id,
            company_name="Acme Tech",
            recruiter_name="Recruiter",
            official_email="hr@acme.io",
            website="https://acme.io",
            industry="Software",
            location="Bengaluru",
            description="Tech company",
            verification_status="Approved",
        )
        db.session.add(comp)
        db.session.flush()

        job_python = Job(
            company_id=comp.id,
            title="Python Backend Developer",
            location="Bengaluru",
            job_type="Full-time",
            description="Build Flask and PostgreSQL REST APIs.",
            required_skills_json=["Python", "Flask", "PostgreSQL", "REST APIs"],
            preferred_skills_json=["Docker"],
            min_experience_months=0,
        )
        job_react = Job(
            company_id=comp.id,
            title="React TypeScript Frontend Engineer",
            location="Remote",
            job_type="Full-time",
            description="Build modern React, TypeScript, Next.js, and Tailwind CSS web apps.",
            required_skills_json=["React", "TypeScript", "Next.js", "Tailwind CSS"],
            preferred_skills_json=["Figma"],
            min_experience_months=0,
        )
        db.session.add_all([job_python, job_react])
        db.session.commit()
        job_python_id = job_python.id
        job_react_id = job_react.id

    client.post(
        "/register",
        data={
            "full_name": "Arjun Nair",
            "email": "arjun@college.edu",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    v1_pdf = make_pdf_bytes(["Arjun Nair", "SKILLS", "Python, Flask, PostgreSQL, REST APIs, Docker"])
    client.post(
        "/student/onboarding",
        data={"resume": (io.BytesIO(v1_pdf), "arjun_v1.pdf")},
        content_type="multipart/form-data",
    )

    with app.app_context():
        student = User.query.filter_by(email="arjun@college.edu").first()
        jp = db.session.get(Job, job_python_id)
        jr = db.session.get(Job, job_react_id)
        ranked_v1 = rank_jobs_for_student(student.candidate_profile, [jp, jr])
        assert ranked_v1[0][0].id == job_python_id
        v1_score_python = ranked_v1[0][1].score

    client.post(f"/student/jobs/{job_python_id}/apply", data={"confirm_share": "yes"}, follow_redirects=True)
    dup_resp = client.post(f"/student/jobs/{job_python_id}/apply", data={"confirm_share": "yes"}, follow_redirects=True)
    assert b"already applied" in dup_resp.data

    with app.app_context():
        student = User.query.filter_by(email="arjun@college.edu").first()
        assert Application.query.filter_by(student_id=student.id, job_id=job_python_id).count() == 1
        app_v1 = Application.query.filter_by(student_id=student.id, job_id=job_python_id).first()
        rv1_id = app_v1.resume_version_id

    v2_pdf = make_pdf_bytes(["Arjun Nair", "SKILLS", "React, TypeScript, Next.js, Tailwind CSS, Figma, JavaScript"])
    client.post(
        "/student/resume/upload",
        data={"resume": (io.BytesIO(v2_pdf), "arjun_v2.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    with app.app_context():
        student = User.query.filter_by(email="arjun@college.edu").first()
        versions = ResumeVersion.query.filter_by(student_id=student.id).order_by(ResumeVersion.version_number).all()
        assert len(versions) == 2
        assert versions[0].is_current is False
        assert versions[1].is_current is True

        app_v1 = Application.query.filter_by(student_id=student.id, job_id=job_python_id).first()
        assert app_v1.resume_version_id == rv1_id
        assert app_v1.resume_version.version_number == 1

        jp = db.session.get(Job, job_python_id)
        jr = db.session.get(Job, job_react_id)
        ranked_v2 = rank_jobs_for_student(student.candidate_profile, [jp, jr])
        assert ranked_v2[0][0].id == job_react_id
        assert ranked_v2[0][1].score > v1_score_python * 0.5
