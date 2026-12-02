# Agile / Scrum Backlog & Sprint Plan — HireSync (MatchCV)

## 1. Product Backlog (Updated)

| ID | Epic | User Story | Priority | Points | Sprint |
|----|------|------------|----------|--------|--------|
| US-01 | Onboarding | As a student, I want to register with only 4 fields and jump directly to PDF upload so I avoid long forms. | Must | 3 | Sprint 1 |
| US-02 | AI Engine | As a student, I want PyMuPDF + Gemini/Groq to extract my skills, education, projects, and experience into JSON validated by Pydantic. | Must | 8 | Sprint 1 |
| US-03 | Privacy | As a student, I want my consent requested before external AI processing and my PII redacted locally beforehand. | Must | 5 | Sprint 1 |
| US-04 | Resilience | As a platform operator, I want a free local fallback analyzer when AI keys are absent or rate-limited/timed out. | Must | 8 | Sprint 2 |
| US-05 | Candidate Profile | As a student, I want an auto-generated profile with resume preview, optional editing, and resume replacement preserving old application versions. | Must | 8 | Sprint 2 |
| US-06 | Matching | As a student, I want jobs ranked by weighted compatibility with matched/missing skills and one-click confirmation apply. | Must | 8 | Sprint 2 |
| US-07 | Company Gate | As a Super Admin, I want newly registered companies held in Pending Verification until manually approved or rejected. | Must | 5 | Sprint 3 |
| US-08 | Recruitment | As an approved company, I want to post jobs, sort applicants by match %, shortlist/reject, and schedule interviews. | Must | 8 | Sprint 3 |
| US-09 | Governance | As a Super Admin, I want to suspend/ban accounts with immediate session revocation, auto-hide banned company jobs, and review appeals. | Must | 13 | Sprint 4 |
| US-10 | Safety | As a user, I want to report fraud/misconduct; as an Admin, I want rule-based fraud flags and immutable audit logs. | Must | 8 | Sprint 4 |
| US-11 | QA & Docs | As a team, we need automated pytest suites covering PDF/AI/RBAC/moderation plus updated UML, UCP, and UAT documentation. | Must | 8 | Sprint 4 |

**Total Backlog Story Points:** 82

---

## 2. Sprint Plan

### Sprint 1 — Foundation, PostgreSQL Schema & 4-Field Student Onboarding
- **Goal**: Establish Flask + PostgreSQL schema migrations, simplified 4-field registration, PDF validation (`pymupdf`), private storage, and PII redaction.
- **Velocity Target**: 16 points.

### Sprint 2 — AI Pipeline, Local Fallback, Auto-Profile & Weighted Matching
- **Goal**: Implement `GeminiProvider`, `GroqProvider`, Pydantic validation, `LocalResumeAnalyzer`, `ResumeVersion` preservation, and `RecommendationEngine`.
- **Velocity Target**: 24 points.

### Sprint 3 — Company Verification Workflow & Recruiter Dashboard
- **Goal**: Separate company signup with verification docs, `Pending Verification` access guard, job publishing, applicant compatibility ranking, and interview notifications.
- **Velocity Target**: 21 points.

### Sprint 4 — Super Admin Control Plane, Fraud Flags, Audit Logs & Full QA
- **Goal**: Dedicated `/admin/login`, analytics dashboard, suspension/ban with `session_version` revocation, report investigation, `FraudDetector`, immutable `AuditLog`, automated `pytest` suite, and academic documentation.
- **Velocity Target**: 21 points.
