# Functional, Security & UAT Testing — HireSync (MatchCV)

## 1. Automated Test Coverage (`tests/`)

All automated tests execute against an isolated PostgreSQL test database (`matchcv_test`) and temporary private storage directory using `pytest`. External AI APIs are mocked for deterministic repeatability, while `scripts/verify_live_ai.py` verifies live Gemini/Groq API connectivity when free-tier credentials are supplied.

| Test Category | Scenario Verified | Test Function |
|---|---|---|
| PDF Validation | Valid PDF upload, extraction & private storage | `test_valid_pdf_upload_and_mocked_ai_profile_generation` |
| PDF Validation | Invalid extension (`.docx`) & invalid magic bytes | `test_invalid_pdf_extension_and_signature` |
| PDF Validation | Oversized PDF (> 5 MB) rejected | `test_oversized_pdf_rejected` |
| PDF Validation | Corrupted PDF rejected cleanly | `test_corrupted_pdf_rejected` |
| PDF Validation | Empty file & blank-page PDF rejected | `test_empty_resume_rejected` |
| PDF Validation | Scanned image-only PDF detected & rejected | `test_scanned_pdf_handling` |
| AI & Fallback | AI timeout triggers `LocalResumeAnalyzer` | `test_ai_timeout_triggers_local_fallback` |
| AI & Fallback | HTTP 429 rate limit triggers `LocalResumeAnalyzer` | `test_ai_rate_limit_429_triggers_local_fallback` |
| AI & Fallback | Malformed AI JSON triggers `LocalResumeAnalyzer` | `test_malformed_ai_json_triggers_local_fallback` |
| Student Flow | 4-field signup -> onboarding -> profile generation | `test_minimal_student_signup_and_onboarding_flow` |
| Student Flow | Resume replacement preserves v1 on applied jobs & recalculates matches | `test_resume_replacement_preserves_applied_version_and_recalculates_matches` |
| Company Flow | Pending company blocked from posting; admin approve/reject unlocks/blocks | `test_company_registration_pending_block_and_admin_approval_rejection` |
| Access Control | Unauthenticated, other student, and non-applied company blocked (403) from resume | `test_unauthorized_resume_access_prevented` |
| Security & RBAC | Non-admin blocked from `/admin/*`; no public admin signup | `test_unauthorized_admin_access_blocked` |
| Moderation | Suspension & permanent ban immediately revoke active sessions & block login | `test_student_suspension_ban_session_revocation_and_login_block` |
| Moderation | Banned company jobs automatically hidden (`hidden_by_company_status`) + `AuditLog` | `test_company_suspension_and_ban_automatically_hide_jobs_and_log_audit` |
| Reporting | Report submission & Super Admin resolution logged to `AuditLog` | `test_report_submission_and_admin_resolution` |
| Fraud Detection | Duplicate resume SHA-256 hash flagged without auto-banning | `test_duplicate_resume_hash_flagged_without_autoban` |
| Fraud & Matching | Upfront fee scam job flagged & weighted matching explanation verified | `test_upfront_fee_job_flagged_and_weighted_matching_explainable` |

---

## 2. User Acceptance Testing (UAT) Scenarios

1. **UAT-01 Zero-Form Student Onboarding**:
   - *Steps*: Register at `/register` with 4 fields -> upload `resume.pdf` -> verify redirect to `/student/dashboard`.
   - *Expected*: Profile populated automatically with extracted skills, education, projects, and ranked job matches.
2. **UAT-02 Privacy & Verified Email Integrity**:
   - *Steps*: Upload a PDF containing a different personal email than the account login email.
   - *Expected*: `User.email` remains the verified account email; `CandidateProfile` displays both clearly separated.
3. **UAT-03 Company Verification Gate**:
   - *Steps*: Register at `/company/register` -> attempt to visit `/company/jobs/new` -> log in as Super Admin -> approve company -> post job.
   - *Expected*: Blocked while `Pending Verification`; enabled after Super Admin approval.
4. **UAT-04 Immediate Session Revocation on Ban**:
   - *Steps*: Keep student logged in on Browser A; Super Admin bans student on Browser B; refresh Browser A.
   - *Expected*: Browser A is immediately logged out and redirected away; future logins route to `/account/restricted` with an appeal form.
5. **UAT-05 Fraud Flag Triage Without Auto-Ban**:
   - *Steps*: Post a job requesting a "registration fee" or upload identical PDFs on two student accounts.
   - *Expected*: Accounts remain active until Super Admin inspects `/admin/fraud-flags` and takes an explicit decision.
