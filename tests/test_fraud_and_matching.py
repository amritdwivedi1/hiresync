import io

from werkzeug.datastructures import FileStorage

from extensions import db
from models import CompanyProfile, FraudFlag, Job, User
from services.fraud_detector import FraudDetector
from services.recommendation import compute_match
from services.resume_analyzer import ResumeAnalyzer
from tests.conftest import create_student_user, make_pdf_bytes


def test_duplicate_resume_hash_flagged_without_autoban(app):
    with app.app_context():
        s1 = create_student_user(email="dup1@stu.edu", name="Student A")
        s2 = create_student_user(email="dup2@stu.edu", name="Student B")
        shared_pdf = make_pdf_bytes(["Identical Resume", "SKILLS", "Python, Flask, SQL"])

        analyzer = ResumeAnalyzer()
        analyzer.process_student_resume(s1, FileStorage(stream=io.BytesIO(shared_pdf), filename="cv1.pdf"), consent_external_ai=False)
        analyzer.process_student_resume(s2, FileStorage(stream=io.BytesIO(shared_pdf), filename="cv2.pdf"), consent_external_ai=False)

        flag = FraudFlag.query.filter_by(entity_type="student", entity_id=s2.id, rule_code="DUPLICATE_RESUME_HASH").first()
        assert flag is not None
        assert flag.severity == "high"
        db.session.refresh(s2)
        assert s2.account_status == "active"


def test_upfront_fee_job_flagged_and_weighted_matching_explainable(app):
    with app.app_context():
        c_user = User(full_name="HR", email="hr@flags.io", role="company", account_status="active")
        c_user.set_password("Company@123")
        db.session.add(c_user)
        db.session.flush()
        comp = CompanyProfile(
            user_id=c_user.id,
            company_name="Flags Corp",
            recruiter_name="HR",
            official_email="hr@flags.io",
            website="https://flags.io",
            industry="IT",
            location="Remote",
            description="Corp",
            verification_status="Approved",
        )
        db.session.add(comp)
        db.session.flush()

        scam_job = Job(
            company_id=comp.id,
            title="Data Entry Specialist",
            location="Remote",
            description="Candidates must pay a refundable security deposit and registration fee of ₹1500 before onboarding.",
            required_skills_json=["Excel", "SQL"],
        )
        db.session.add(scam_job)
        db.session.flush()
        flags = FraudDetector.check_job_posting(scam_job)
        db.session.commit()

        assert any(f.rule_code == "UPFRONT_FEE_REQUEST" for f in flags)

        stu = create_student_user(email="matcher@stu.edu")
        pdf = make_pdf_bytes(["Matcher Student", "SKILLS", "Python, SQL"])
        ResumeAnalyzer().process_student_resume(stu, FileStorage(stream=io.BytesIO(pdf), filename="m.pdf"), consent_external_ai=False)
        res = compute_match(stu.candidate_profile, scam_job)
        assert "SQL" in res.matched_skills
        assert "Excel" in res.missing_skills
        assert 0.0 < res.score < 100.0
        assert "Required skills:" in res.explanation
