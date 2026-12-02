# Software Requirements Specification (SRS) & Architecture — HireSync (MatchCV)

## 1. Purpose & Updated Application Concept
HireSync (`MatchCV`) is an AI-powered Smart Online Job Portal & Recruitment System built to eliminate lengthy candidate profile forms. Students register with four fields, upload a PDF resume once, and receive an automatically generated professional profile and weighted job compatibility rankings. Companies undergo administrative verification prior to posting jobs, and a Super Administrator governs platform safety, moderation, fraud flags, and audit trails.

## 2. System Actors & Roles
1. **Student / Job Seeker (`student`)**: Minimal signup, PDF upload/replacement, AI/local profile review, job discovery, one-confirmation application, job saving, interview notifications, and fraud reporting.
2. **Company / Recruiter (`company`)**: Company onboarding with optional verification documents, `Pending Verification` gate, job publishing, applicant ranking & filtering, authorized resume viewing, shortlisting/rejection/interview scheduling/selection, and candidate reporting.
3. **Super Administrator (`super_admin`)**: Provisioned via CLI/seed only (no public signup), dedicated `/admin/login`, real-time analytics, company approval/rejection, student & company suspension/ban with immediate session revocation, job moderation, report investigation, fraud-flag triage, and immutable audit logging.
4. **External AI Service (`AIProvider`)**: Configurable free-tier Gemini (`gemini-2.5-flash`) or Groq (`llama-3.3-70b-versatile`) JSON extraction service, backed by an offline `LocalResumeAnalyzer` fallback.

## 3. Functional Requirements Summary
- **FR-1 Simplified Student Registration**: Only Full Name, Email Address, Password, and Confirm Password; immediate redirect to `/student/onboarding`.
- **FR-2 PDF Validation & Extraction**: Accept `.pdf` only, validate magic bytes (`%PDF-`), enforce max size (`5 MB`), detect corrupted/empty/scanned PDFs via `pymupdf`, compute SHA-256 hash, store in private `storage/resumes/`.
- **FR-3 Privacy & Consent**: Obtain explicit user consent before external AI processing; locally extract contacts and redact emails/phones/addresses/IDs before calling external AI; never overwrite verified account email.
- **FR-4 AI + Local Fallback**: Validate AI output against Pydantic `ResumeAnalysisSchema`; automatically fall back to `LocalResumeAnalyzer` on timeout, HTTP 429 rate limit, malformed JSON, or absent API key; clearly display analysis source in UI.
- **FR-5 Resume Replacement**: Create incremental `ResumeVersion`, recalculate recommendations, preserve earlier `resume_version_id` references on submitted `Application` records.
- **FR-6 Weighted Explainable Matching**: `0.45 * required_skills + 0.15 * preferred_skills + 0.25 * cosine_similarity + 0.10 * experience_fit + 0.05 * education_fit`, surfacing matched and missing skills.
- **FR-7 Company Verification Gate**: `Pending Verification`, `Approved`, `Rejected`, `Suspended`, `Banned`; unapproved companies cannot publish jobs or view candidate data; approval is explicitly marked as platform moderation, not legal verification.
- **FR-8 Super Admin Control & Session Revocation**: Increment `session_version` + insert `RevokedSession` on suspend/ban; enforce account status on every protected request; auto-hide suspended/banned company jobs while preserving student application history; log all actions in append-only `AuditLog`.
- **FR-9 Rule-Based Fraud Detection**: Flag duplicate resume hashes, spam registrations, free webmail company domains, duplicate jobs, upfront recruitment fee patterns, and rapid application bursts without auto-banning.

## 4. PostgreSQL Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o| CANDIDATE_PROFILES : owns
    USERS ||--o| COMPANY_PROFILES : manages
    USERS ||--o{ RESUME_VERSIONS : uploads
    USERS ||--o{ APPLICATIONS : submits
    USERS ||--o{ SAVED_JOBS : bookmarks
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ BAN_RECORDS : receives
    USERS ||--o{ REVOKED_SESSIONS : invalidates
    USERS ||--o{ ACCOUNT_APPEALS : submits
    USERS ||--o{ REPORTS : files
    USERS ||--o{ AUDIT_LOGS : records

    RESUME_VERSIONS ||--o{ RESUME_KEYWORDS : indexes
    RESUME_VERSIONS ||--o{ APPLICATIONS : snapshots

    COMPANY_PROFILES ||--o{ COMPANY_VERIFICATION_DOCUMENTS : attaches
    COMPANY_PROFILES ||--o{ JOBS : publishes

    JOBS ||--o{ APPLICATIONS : receives
    JOBS ||--o{ SAVED_JOBS : saved_in
    APPLICATIONS ||--o{ INTERVIEW_SCHEDULES : schedules
```

## 5. Non-Functional & Security Architecture
- **Authentication & Session Security**: Werkzeug salted PBKDF2 password hashing, HttpOnly `SameSite=Lax` cookies, CSRF protection via Flask-WTF, session version token validation (`id:session_version`) on every request.
- **Private Document Access Control**: Resumes and verification documents are stored outside `static/` and streamed only via authorized endpoints (`/resumes/<id>/preview`, `/admin/company-docs/<id>`).
- **Prompt Injection Defense**: Resume content is wrapped inside `<UNTRUSTED_RESUME_TEXT>` delimiters with system instructions prohibiting instruction execution or data fabrication.
- **Compatibility**: Lightweight Python 3.12+ / PostgreSQL 18 / Bootstrap 5 stack verified on macOS Apple Silicon.
