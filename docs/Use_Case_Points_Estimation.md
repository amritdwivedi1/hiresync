# Use Case Points (UCP) Estimation — HireSync (MatchCV)

Use Case Points estimation has been recalculated to incorporate the AI resume processing pipeline, local fallback, company verification workflow, fraud detection flags, and Super Administrator governance module.

## 1. Unadjusted Actor Weight (UAW)

| Actor | Type | Description | Weight |
|-------|------|-------------|--------|
| Student / Job Seeker | Complex | Interactive web UI across onboarding, AI profile, recommendations, and applications | 3 |
| Company / Recruiter | Complex | Interactive recruiter dashboard, applicant ranking, interview scheduling | 3 |
| Super Administrator | Complex | Multi-panel governance dashboard, verification, moderation, audit logs | 3 |
| External AI Service (Gemini / Groq) | Average | Structured JSON REST protocol integration with error/timeout handling | 2 |

$$\text{UAW} = 3 + 3 + 3 + 2 = 11$$

---

## 2. Unadjusted Use Case Weight (UUCW)

Classification rule: Simple (1–3 transactions, weight 5), Average (4–7 transactions, weight 10), Complex (8+ transactions, weight 15).

| ID | Use Case | Complexity | Weight |
|----|----------|------------|--------|
| UC-01 | Minimal Student Registration (4 fields) | Simple | 5 |
| UC-02 | PDF Resume Upload & Private Storage | Average | 10 |
| UC-03 | AI Resume Processing + PII Redaction + Local Fallback | Complex | 15 |
| UC-04 | Automatic Profile Generation & Optional Editing | Average | 10 |
| UC-05 | Resume Replacement & Version Preservation | Average | 10 |
| UC-06 | Weighted Job Recommendation & Explainable Scoring | Complex | 15 |
| UC-07 | Simplified Job Application with Confirmation | Average | 10 |
| UC-08 | Save Jobs & View Interview Notifications | Simple | 5 |
| UC-09 | Company Registration with Supporting Verification Docs | Average | 10 |
| UC-10 | Publish & Manage Job Listings (Approved Companies) | Average | 10 |
| UC-11 | Applicant Compatibility Ranking, Shortlist & Interview Scheduling | Complex | 15 |
| UC-12 | Submit User Report (Student / Company) | Simple | 5 |
| UC-13 | Super Admin Company Approval / Rejection | Average | 10 |
| UC-14 | Student & Company Suspension / Ban / Session Revocation | Complex | 15 |
| UC-15 | Job Listing Moderation & Auto-Hiding | Average | 10 |
| UC-16 | Report Investigation, Appeal Review & Fraud Flag Triage | Complex | 15 |
| UC-17 | Immutable Administrative Audit Log Inspection | Simple | 5 |

- Simple: 4 use cases × 5 = **20**
- Average: 8 use cases × 10 = **80**
- Complex: 5 use cases × 15 = **75**

$$\text{UUCW} = 20 + 80 + 75 = 175$$

---

## 3. Unadjusted Use Case Points (UUCP)

$$\text{UUCP} = \text{UAW} + \text{UUCW} = 11 + 175 = 186$$

---

## 4. Technical Complexity Factor (TCF)

| Factor | Description | Weight | Rating (0–5) | Weighted |
|--------|-------------|--------|--------------|----------|
| T1 | Distributed system (External AI REST + Postgres) | 2.0 | 3 | 6.0 |
| T2 | Response time / performance objectives | 1.0 | 4 | 4.0 |
| T3 | End-user efficiency (zero-form onboarding) | 1.0 | 5 | 5.0 |
| T4 | Complex internal processing (PyMuPDF, matching, fallback) | 1.0 | 5 | 5.0 |
| T5 | Code reusability (modular service layer) | 1.0 | 4 | 4.0 |
| T6 | Easy to install (env config, Flask-Migrate, seed) | 0.5 | 4 | 2.0 |
| T7 | Easy to use | 0.5 | 5 | 2.5 |
| T8 | Portability (macOS Apple Silicon / Linux) | 2.0 | 4 | 8.0 |
| T9 | Easy to change | 1.0 | 4 | 4.0 |
| T10 | Concurrency | 1.0 | 3 | 3.0 |
| T11 | Special security features (RBAC, session revocation, PII redaction, private storage) | 1.0 | 5 | 5.0 |
| T12 | Direct access for third parties (AI provider APIs) | 1.0 | 3 | 3.0 |
| T13 | Special user training facilities | 1.0 | 1 | 1.0 |

$$\text{TFactor} = 52.5$$
$$\text{TCF} = 0.6 + (0.01 \times 52.5) = 1.125$$

---

## 5. Environmental Complexity Factor (ECF)

| Factor | Description | Weight | Rating (0–5) | Weighted |
|--------|-------------|--------|--------------|----------|
| E1 | Familiarity with Agile/Scrum & Flask | 1.5 | 4 | 6.0 |
| E2 | Application experience | 0.5 | 4 | 2.0 |
| E3 | Object-oriented & modular design experience | 1.0 | 4 | 4.0 |
| E4 | Lead analyst capability | 0.5 | 4 | 2.0 |
| E5 | Motivation | 1.0 | 5 | 5.0 |
| E6 | Stable requirements | 2.0 | 4 | 8.0 |
| E7 | Part-time staff | -1.0 | 1 | -1.0 |
| E8 | Difficult programming language (Python) | -1.0 | 1 | -1.0 |

$$\text{EFactor} = 25.0$$
$$\text{ECF} = 1.4 + (-0.03 \times 25.0) = 0.65$$

---

## 6. Final Use Case Points & Effort Estimate

$$\text{UCP} = \text{UUCP} \times \text{TCF} \times \text{ECF} = 186 \times 1.125 \times 0.65 = 136.01\text{ UCP}$$

Using the industry-standard productivity factor of **20 person-hours per UCP**:

$$\text{Total Estimated Effort} = 136.01 \times 20 \approx 2,720\text{ person-hours}$$

Across a 4-developer student team over 4 two-week sprints (8 weeks), this translates to approximately 85 hours/week per contributor for full production hardening, documentation, and testing.
