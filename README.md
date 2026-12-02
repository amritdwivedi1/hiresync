# HireSync · MatchCV — AI-Powered Smart Job Portal & Recruitment System

HireSync (`MatchCV`) is a full-stack Flask + PostgreSQL AI recruitment platform designed around a zero-friction candidate workflow: **upload a PDF resume once, automatically generate a structured professional profile, discover explainable weighted job matches, and apply in one confirmation click**—backed by company verification and full Super Administrator governance.

## Key Capabilities

- **Three Independent Roles**: Student / Job Seeker, Company / Recruiter, and Super Administrator (dedicated `/admin/login`, no public admin registration).
- **4-Field Student Registration**: Full Name, Email Address, Password, Confirm Password -> immediate redirect to PDF-only resume onboarding (`/student/onboarding`).
- **AI Resume Processing Engine (`services/resume_analyzer.py`)**:
  - PyMuPDF (`pymupdf`) PDF validation & text extraction (blocks non-PDFs, oversized/corrupted/empty PDFs, and detects scanned image-only PDFs).
  - Private storage outside `static/` (`storage/resumes/`), served strictly via authorized endpoints.
  - Explicit consent before external AI processing + local PII redaction (`services/pii_redactor.py`) + prompt-injection defenses treating resumes as untrusted data.
  - Configurable free-tier **Gemini** (`GEMINI_API_KEY`) or **Groq** (`GROQ_API_KEY`) JSON extraction validated with **Pydantic v2** (`ResumeAnalysisSchema`).
  - Automatic **Free Local Fallback** (`LocalResumeAnalyzer`) with skill dictionaries, alias normalization (`services/skill_normalizer.py`), regex contact extraction, and section parsing.
- **Resume Versioning & Safe Replacement**: Replacing a resume creates a new `ResumeVersion`, updates the profile, and recalculates job scores while preserving the exact `resume_version_id` attached to previously submitted applications.
- **Weighted Explainable Matching (`services/recommendation.py`)**: Scores jobs on required skills (45%), preferred skills (15%), unigram/bigram cosine similarity (25%), experience fit (10%), and education fit (5%), showing matched & missing skills.
- **Company Verification & Dashboard**: Companies start in `Pending Verification`, cannot post jobs or view candidates until approved by Super Admin, and lose access immediately if suspended/banned (with active jobs hidden automatically).
- **Super Administrator Control & Fraud Detection**: Real DB analytics, student & company management, private verification document review, job moderation, report investigation, suspension/ban with immediate `session_version` revocation + `RevokedSession`, rule-based AI-assisted fraud flags (no auto-ban), and immutable `AuditLog`.

## Quick Start (macOS / Apple Silicon)

```bash
cd ~/Desktop/MatchCV
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Configure environment (copy .env.example to .env and optionally add free GEMINI_API_KEY or GROQ_API_KEY)
cp .env.example .env

# Run PostgreSQL migrations
flask --app app.py db upgrade

# Provision the Super Administrator account (no pre-filled students or companies)
python seed.py

# Or create a custom Super Administrator via CLI
flask --app app.py create-admin

# Start development server
python app.py
```

## Super Admin Credentials (from `seed.py`)

| Role | Email | Password | Login URL |
|------|-------|----------|-----------|
| Super Admin | `admin@hiresync.local` | `Admin@12345` | `/admin/login` |

Students (`/register`) and Companies (`/company/register`) register directly through the web UI and are saved live in PostgreSQL.

## Running Automated Tests

```bash
.venv/bin/pytest -v
```

## Academic Documentation

- [SRS & System Architecture](docs/SRS_and_Architecture.md)
- [UML Diagrams (Use Case, Class, Sequence, Activity)](docs/UML_Diagrams.md)
- [Use Case Points (UCP) Estimation](docs/Use_Case_Points_Estimation.md)
- [Agile / Scrum Backlog & Sprint Plan](docs/Agile_Scrum_Plan.md)
- [Functional, Security & UAT Testing](docs/Testing_and_UAT.md)
