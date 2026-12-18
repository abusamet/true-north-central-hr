# True North Central HR — Specification
Owner: Abu Samet Ibna Haque · True North Digital · Original implementation.

## Modules
1. Public career portal: hero, search/filter, job detail, CV-builder apply, Application ID, candidate auth.
2. Candidate dashboard: pipeline status, admit card, notices, profile.
3. Exam engine: MCQ+written, timer/auto-submit, MCQ scoring, written marking queue, proctoring-lite.
4. HR admin: stats, job CRUD, applicants, bulk status, exams, interviews, offers, notices, multi-company, roles, audit, CSV.
5. Employee core: directory, attendance, leave, payroll/payslip, announcements (notices).
6. Profile Strength /100 (Personal/Education/Work/Training/Social/Career) with boost prompts; never blocks applying.
7. Guest Dashboard by Application Code + mobile (scoped guest session).
8. Exam Check-In (irreversible, timestamped, no-pause timer, auto-submit warning) + Written Test & Status lookup (marks/remarks post-evaluation).
9. Viva Guest Panel (panelist ID+passcode, assigned sessions, locked 0-100 scores).
10. External Examiner blind marking (identity hidden, marks capped at written total, remarks feed candidate status).
11. Joining & Onboarding (code+mobile or HR token, appointment letter, bank/emergency/document self-onboarding).
12. Staff self-registration with Super Admin activation; homepage six-portal cards, company categories, lifecycle pillars.

## Roles
Super Admin (all + role/staff activation), HR Admin/HR (recruitment + people), Dept Head (HR-level views), Finance (payroll), Employee (staff), Candidate (own data only). Guest panelists/examiners use scoped ID+passcode sessions, not user accounts.

## Data & safety
SQLite persistence, PBKDF2 password hashing, bearer sessions, audit log, fictional seed data only.
Production requires HTTPS, credential rotation, backups and a privacy review.
