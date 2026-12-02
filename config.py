import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-hiresync-matchcv-secret-key-change-in-prod")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://amrit@localhost:5432/matchcv",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # Private storage outside static/
    STORAGE_DIR = BASE_DIR / "storage"
    RESUME_STORAGE_DIR = STORAGE_DIR / "resumes"
    COMPANY_DOC_STORAGE_DIR = STORAGE_DIR / "company_docs"
    EVIDENCE_STORAGE_DIR = STORAGE_DIR / "evidence"

    MAX_RESUME_SIZE_BYTES = int(os.environ.get("MAX_RESUME_SIZE_BYTES", 5 * 1024 * 1024))
    MAX_DOC_SIZE_BYTES = int(os.environ.get("MAX_DOC_SIZE_BYTES", 5 * 1024 * 1024))
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024

    # AI Provider Configuration (configurable via env vars, never hardcoded keys)
    AI_PROVIDER = os.environ.get("AI_PROVIDER", "gemini").strip().lower()
    AI_TIMEOUT_SECONDS = int(os.environ.get("AI_TIMEOUT_SECONDS", 20))
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
    GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
    GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile").strip()

    # Data retention policy days before permanent purge eligibility
    DATA_RETENTION_DAYS = int(os.environ.get("DATA_RETENTION_DAYS", 30))


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://amrit@localhost:5432/matchcv_test",
    )
    AI_PROVIDER = "local"
    GEMINI_API_KEY = ""
    GROQ_API_KEY = ""
