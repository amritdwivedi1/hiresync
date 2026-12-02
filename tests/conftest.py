import io
import shutil
import tempfile
from pathlib import Path

import pymupdf
import pytest

from app import create_app
from config import TestConfig
from extensions import db
from models import User


@pytest.fixture()
def app():
    tmp_storage = Path(tempfile.mkdtemp(prefix="matchcv_test_storage_"))

    class IsolatedTestConfig(TestConfig):
        STORAGE_DIR = tmp_storage
        RESUME_STORAGE_DIR = tmp_storage / "resumes"
        COMPANY_DOC_STORAGE_DIR = tmp_storage / "company_docs"
        EVIDENCE_STORAGE_DIR = tmp_storage / "evidence"

    test_app = create_app(IsolatedTestConfig)
    with test_app.app_context():
        db.drop_all()
        db.create_all()

    yield test_app

    with test_app.app_context():
        db.session.remove()
        db.drop_all()

    shutil.rmtree(tmp_storage, ignore_errors=True)


@pytest.fixture()
def client(app):
    return app.test_client()


def make_pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 50
    for line in lines:
        page.insert_text((50, y), line, fontsize=11)
        y += 16
    raw = doc.tobytes()
    doc.close()
    return raw


def make_scanned_image_pdf_bytes() -> bytes:
    """Create a PDF containing an embedded raster image with zero selectable text."""
    # 10x10 PNG generated via pymupdf Pixmap
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
    pix.clear_with(200)
    img_bytes = pix.tobytes("png")

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(50, 50, 250, 250), stream=img_bytes)
    raw = doc.tobytes()
    doc.close()
    return raw


def create_super_admin(email: str = "superadmin@test.local", password: str = "Admin@1234") -> User:
    admin = User(full_name="Super Admin", email=email, role="super_admin", account_status="active")
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    return admin


def create_student_user(email: str = "stu@test.local", password: str = "Student@123", name: str = "Test Student") -> User:
    u = User(full_name=name, email=email, role="student", account_status="active")
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    return u
