"""Optional live AI verification script (runs only when GEMINI_API_KEY or GROQ_API_KEY is set)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app
from services.ai_providers import get_configured_ai_provider
from services.pii_redactor import redact_pii_for_ai
from services.resume_analyzer import ResumeAnalysisSchema

SAMPLE_RESUME = """
Ananya Sharma
Backend Software Engineer | Bengaluru, India
Email: ananya.sharma@example.com | Phone: +91 9876543210

SUMMARY
Software Engineer with 2 years of experience building Python, Flask, and PostgreSQL web services.

EDUCATION
MCA - Bengaluru University, 2024

EXPERIENCE
Software Engineer | FinEdge Tech | Jul 2024 - Present
- Built REST APIs with Flask, SQLAlchemy, and PostgreSQL.
- Containerized services with Docker and automated pytest pipelines.

SKILLS
Python, Flask, PostgreSQL, SQL, Docker, Git, REST APIs, Communication
"""


def main():
    app = create_app()
    provider = get_configured_ai_provider(app.config)
    if provider is None:
        print("No live GEMINI_API_KEY or GROQ_API_KEY configured in environment; skipping live API check.")
        return

    print(f"Testing live provider: {provider.provider_name}")
    redacted = redact_pii_for_ai(SAMPLE_RESUME)
    raw = provider.analyze_resume(redacted)
    validated = ResumeAnalysisSchema.model_validate(raw)
    print(json.dumps(validated.model_dump(), indent=2))


if __name__ == "__main__":
    main()
