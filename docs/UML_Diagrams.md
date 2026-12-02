# UML Diagrams — HireSync (MatchCV)

## 1. Use Case Diagram

```mermaid
flowchart LR
    Student(["Student / Job Seeker"])
    Company(["Company / Recruiter"])
    Admin(["Super Administrator"])
    AIService(["External AI Service\n(Gemini / Groq)"])

    subgraph HireSync["HireSync (MatchCV) System"]
        UC1["UC-01: Minimal Student Registration (4 Fields)"]
        UC2["UC-02: Upload PDF Resume & Consent"]
        UC3["UC-03: AI / Local Fallback Profile Generation"]
        UC4["UC-04: View Weighted Job Matches & Apply"]
        UC5["UC-05: Replace Resume (Preserve App Versions)"]
        UC6["UC-06: Submit Fraud / Misconduct Report"]
        UC7["UC-07: Company Registration & Verification Docs"]
        UC8["UC-08: Publish Jobs & Rank Applicants"]
        UC9["UC-09: Shortlist, Reject & Schedule Interviews"]
        UC10["UC-10: Approve / Reject Company Accounts"]
        UC11["UC-11: Suspend / Ban Users & Revoke Sessions"]
        UC12["UC-12: Moderate Jobs, Reports & Fraud Flags"]
        UC13["UC-13: Inspect Immutable Audit Logs"]
    end

    Student --> UC1
    Student --> UC2
    Student --> UC3
    Student --> UC4
    Student --> UC5
    Student --> UC6

    Company --> UC7
    Company --> UC8
    Company --> UC9
    Company --> UC6

    Admin --> UC10
    Admin --> UC11
    Admin --> UC12
    Admin --> UC13

    UC3 -.->|"Redacted Text (with Consent)"| AIService
```

---

## 2. Class Diagram

```mermaid
classDiagram
    class User {
        +int id
        +string full_name
        +string email
        +string role
        +string account_status
        +int session_version
        +datetime suspended_until
        +set_password(raw)
        +check_password(raw) bool
        +get_id() string
    }

    class AIProvider {
        <<abstract>>
        +string provider_name
        +analyze_resume(redacted_text) dict*
    }

    class GeminiProvider {
        +string api_key
        +string model
        +analyze_resume(redacted_text) dict
    }

    class GroqProvider {
        +string api_key
        +string model
        +analyze_resume(redacted_text) dict
    }

    class ResumeAnalyzer {
        -AIProvider ai_provider
        -LocalResumeAnalyzer local_analyzer
        +process_student_resume(student, file_storage, consent_external_ai) ResumeVersion
    }

    class CandidateProfile {
        +int id
        +int user_id
        +string professional_headline
        +string professional_summary
        +json technical_skills_json
        +json education_json
        +json experience_json
        +json projects_json
        +string analysis_provider
        +bool used_fallback
        +int current_resume_version_id
    }

    class CompanyVerification {
        <<CompanyProfile & CompanyVerificationDocument>>
        +int id
        +int user_id
        +string company_name
        +string verification_status
        +int verified_by_admin_id
        +datetime verified_at
        +string rejection_reason
        +is_approved_and_active() bool
    }

    class ModerationService {
        +approve_company(company, admin, notes)
        +reject_company(company, admin, reason)
        +suspend_user(user, admin, reason, duration_days)
        +ban_user(user, admin, reason)
        +restore_user(user, admin, reason)
        +revoke_user_sessions(user, reason, admin_id)
        +moderate_job(job, admin, new_status, reason)
        +resolve_report(report, admin, new_status, notes)
        +record_audit(admin_id, action, target_type, target_id, reason) AuditLog
    }

    class Report {
        +int id
        +int reporter_id
        +string reported_entity_type
        +int reported_entity_id
        +string category
        +string status
        +string resolution_notes
    }

    class BanRecord {
        +int id
        +int user_id
        +int admin_id
        +bool is_permanent
        +string reason
        +bool is_active
        +datetime lifted_at
    }

    class AuditLog {
        +int id
        +int admin_id
        +string action
        +string target_type
        +int target_id
        +string reason
        +datetime created_at
    }

    AIProvider <|-- GeminiProvider
    AIProvider <|-- GroqProvider
    ResumeAnalyzer --> AIProvider : uses
    ResumeAnalyzer --> CandidateProfile : populates
    User "1" --> "0..1" CandidateProfile : owns
    User "1" --> "0..1" CompanyVerification : manages
    User "1" --> "0..*" BanRecord : receives
    User "1" --> "0..*" Report : submits
    ModerationService ..> CompanyVerification : verifies
    ModerationService ..> BanRecord : creates
    ModerationService ..> Report : resolves
    ModerationService ..> AuditLog : appends
```

---

## 3. Sequence Diagrams

### 3A. PDF Upload & AI Profile Generation

```mermaid
sequenceDiagram
    actor S as Student
    participant UI as Onboarding Page
    participant PDF as PDFService (PyMuPDF)
    participant PII as PIIRedactor
    participant RA as ResumeAnalyzer
    participant AI as Gemini/Groq API
    participant LF as LocalResumeAnalyzer
    participant DB as PostgreSQL

    S->>UI: Upload PDF + Consent Toggle
    UI->>RA: process_student_resume()
    RA->>PDF: validate_and_extract_pdf()
    PDF-->>RA: Extracted text + SHA-256 hash + private path
    RA->>PII: extract_local_contact_info() & redact_pii_for_ai()
    alt Consent Given & API Configured
        RA->>AI: analyze_resume(redacted_text)
        alt Valid JSON & Pydantic Pass
            AI-->>RA: Structured JSON
        else Timeout / 429 / Malformed JSON
            RA->>LF: analyze_resume(text)
            LF-->>RA: Fallback JSON (used_fallback=True)
        end
    else No Consent or No API Key
        RA->>LF: analyze_resume(text)
        LF-->>RA: Fallback JSON (used_fallback=True)
    end
    RA->>DB: Save ResumeVersion, ResumeKeyword, CandidateProfile, FraudFlags
    DB-->>UI: Redirect to Student Dashboard with Ranked Jobs
```

### 3B. Company Registration & Administrator Approval

```mermaid
sequenceDiagram
    actor C as Company Recruiter
    participant Auth as Auth Routes
    participant FD as FraudDetector
    participant DB as PostgreSQL
    actor A as Super Administrator
    participant MS as ModerationService

    C->>Auth: Submit /company/register + optional verification doc
    Auth->>DB: Create User & CompanyProfile (Pending Verification)
    Auth->>FD: check_company_registration()
    FD->>DB: Create FraudFlags if suspicious (no auto-ban)
    Auth-->>C: Redirect to /company/pending (blocked from posting)
    A->>MS: Review company details & private docs -> Approve
    MS->>DB: Update status='Approved', create ModerationAction & AuditLog
    MS-->>C: Notification: Approved (can now post jobs)
```

### 3C. Candidate Job Application

```mermaid
sequenceDiagram
    actor S as Student
    participant Dash as Student Dashboard / Job Detail
    participant Stu as Student Routes
    participant Rec as RecommendationEngine
    participant DB as PostgreSQL

    S->>Dash: Click Apply on Job
    Dash-->>S: Show Confirmation Modal (Resume Version + Profile Preview)
    S->>Stu: POST /student/jobs/<id>/apply (confirm_share=yes)
    Stu->>DB: Check duplicate (student_id, job_id)
    Stu->>Rec: compute_match(profile, job)
    Stu->>DB: Insert Application (linked to current resume_version_id + snapshot)
    Stu->>DB: Create Notification for Company
    Stu-->>S: Redirect to Application History
```

### 3D. Administrator Account Banning & Session Revocation

```mermaid
sequenceDiagram
    actor A as Super Administrator
    participant AdminR as Admin Routes
    participant MS as ModerationService
    participant DB as PostgreSQL
    actor U as Banned User Browser

    A->>AdminR: POST /admin/users/<id>/moderate (action=ban, reason)
    AdminR->>MS: ban_user(user, admin, reason)
    MS->>DB: Set user.account_status='banned', increment session_version
    MS->>DB: Insert RevokedSession, BanRecord, AuditLog
    MS->>DB: If company -> hide active Jobs (hidden_by_company_status)
    U->>AdminR: Next authenticated request with old session cookie
    AdminR->>DB: load_user() checks token_version == user.session_version
    DB-->>AdminR: Mismatch -> Session rejected immediately
    AdminR-->>U: Logout & redirect to /account/restricted (appeal option)
```

---

## 4. Activity Diagrams

### 4A. Student Onboarding & AI Resume Processing

```mermaid
flowchart TD
    Start([Start]) --> Reg["Register with 4 Fields\n(Name, Email, Password, Confirm)"]
    Reg --> Onboard["Redirect to PDF Upload Onboarding"]
    Onboard --> Validate{"Valid Text-Based\nPDF <= 5MB?"}
    Validate -- No --> Err["Show Validation / Scanned PDF Error"] --> Onboard
    Validate -- Yes --> Extract["Extract Text (PyMuPDF) & Store Privately"]
    Extract --> Redact["Extract Contacts Locally & Redact PII"]
    Redact --> Consent{"External AI Consent\n& Key Configured?"}
    Consent -- Yes --> CallAI["Call Gemini / Groq API"]
    CallAI --> ValidJSON{"Valid Pydantic\nJSON?"}
    ValidJSON -- Yes --> SaveAI["Save AI Profile (used_fallback=False)"]
    ValidJSON -- No --> Fallback["Run LocalResumeAnalyzer"]
    Consent -- No --> Fallback
    Fallback --> SaveFB["Save Fallback Profile (used_fallback=True)"]
    SaveAI --> Rank["Calculate Weighted Job Scores & Show Dashboard"]
    SaveFB --> Rank
    Rank --> End([End])
```

### 4B. Company Verification & Administrative Report Investigation

```mermaid
flowchart TD
    CStart([Company Registers]) --> Pending["Status: Pending Verification"]
    Pending --> FraudCheck["Run Rule-Based Fraud Checks\n(Flag Only, Never Auto-Ban)"]
    FraudCheck --> AdminReview["Super Admin Reviews Profile & Private Docs"]
    AdminReview --> Decision{"Approve?"}
    Decision -- Approve --> Approved["Status: Approved\nUnlock Job Posting & AuditLog"]
    Decision -- Reject --> Rejected["Status: Rejected with Reason\nNotify Company & AuditLog"]

    RStart([User Submits Report]) --> RPending["Report Status: Pending"]
    RPending --> RInv["Admin Marks Under Investigation"]
    RInv --> Evidence["Inspect Entity, Fraud Flags & Evidence"]
    Evidence --> Action{"Misconduct Confirmed?"}
    Action -- Yes --> Enforce["Moderate Job / Suspend / Ban Account\n+ Resolve Report + AuditLog"]
    Action -- No --> Dismiss["Mark Report Dismissed + AuditLog"]
```
