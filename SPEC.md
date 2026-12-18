# True North Central HR — Specification
Owner: Abu Samet Ibna Haque · True North Digital · Original implementation.

## Modules
1. Public career portal: hero, search/filter, job detail, CV-builder apply, Application ID, candidate auth.
2. Candidate dashboard: pipeline status, admit card, notices, profile.
3. Exam engine: MCQ+written, timer/auto-submit, MCQ scoring, written marking queue, proctoring-lite.
4. HR admin: stats, job CRUD, applicants, bulk status, exams, interviews, offers, notices, multi-company, roles, audit, CSV.
5. Employee core: directory, attendance, leave, payroll/payslip, announcements (notices).

## Roles
Super Admin (all + role management), HR (recruitment + people), Dept Head (HR-level views), Candidate (own data only).

## Data & safety
SQLite persistence, PBKDF2 password hashing, bearer sessions, audit log, fictional seed data only.
Production requires HTTPS, credential rotation, backups and a privacy review.
