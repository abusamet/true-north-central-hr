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
Super Admin (all + role/staff activation), HR Admin/HR (recruitment + people), Dept Head (own department only), Finance (payroll), Employee (staff), Candidate (own data only). Guest panelists/examiners use scoped ID+passcode sessions, not user accounts.

## Data & safety
SQLite persistence, PBKDF2 password hashing, bearer sessions, audit log, fictional seed data only.
Production requires HTTPS, credential rotation, backups and a privacy review.

13. Exam portal: windows (Upcoming/Live/Closed/Revised) + countdown, waiting room auto-unlock,
    Hall PIN entry (hashed), declaration, single attempt, shared MCQ+Written timer,
    screen-lock proctoring (5s warning, 2nd leave auto-submit), proctor-event log, HR check-in view.
14. Sequential admit cards (MCQ then Written) with print/download.
15. Staff Authentication: unified Email/Username/User ID sign-in (staff/panelist/examiner),
    Google OAuth adapter (GOOGLE_CLIENT_ID env, honest unconfigured state), initial password =
    registered mobile + forced change, IT Auth Setup panel.
16. Written portal MCQ-qualified gate; Selection-Only Status (marks confidential, HR-configurable).
17. Guest dashboard tabs/counts/header/refresh/sign-out; Master CV 6 sections (25/20/20/10/15/10)
    vs permanently locked submitted snapshots.
18. Org structure reporting lines + org chart; employee transfer with record continuity/history.
19. Joining & Appointment: code/token (TN-ONB-…) toggle + mobile verify, Open Joining Pass,
    approved letter download, offer accept/decline timestamped, onboarding paperwork.

20. Staff Workspace v0.4: role-based sidebar modules (dashboard, employees, auto-attendance QR/geofence/shifts,
    leave, payroll runs, pipeline/merit/CRM, exam/viva/examiner mgmt + examiner payments, onboarding,
    notices, reports, settings/users/org CRUD, audit, self-service) with permission matrix.
21. HRMS modules: appraisal, training, assets, documents/expiry, expenses, loans/EMI, tickets,
    disciplinary, promotion, resignation/exit, holidays, letters, approval inbox.
22. Automation Engine: 13 scheduled jobs, rules, notification outbox, cron endpoint, scheduler env.
23. Month-End Report Pack: executive summary, archive, deltas, print/CSV; dashboard defaults to it.
24. Professional A4 print system for all printables; generic admit-card structure.
25. Admin AI Assistant: offline EN/BN/Banglish intent engine, confirmed audit-logged actions, insights/anomalies.
26. Universal CRUD: edit/delete/select/bulk/soft-delete trash+restore; EN/BN, dark mode, PWA, a11y,
    global search, backup/restore, API keys/webhooks, TOTP, sessions, rate limiting, status page.
27. Codespaces devcontainer + Makefile.
28. Role home, calendar, notification centre, command search, saved filters, bulk undo, analytics with data sources.
29. Payroll engine with explained lines, loan ledger, locked paid lines, optional tax/PF/bonus, disbursement file.
30. Attendance device push with approval; signed webhooks; read-only API keys; SMTP; Google sign-in when configured.
31. Goals, recognition, 360° feedback (shown from 3 answers) and pulse surveys (shown from 5 answers).
32. Skills on employees and jobs, internal job board with an explained match; policies confirmed by typed name;
    joining and leaving checklists.
33. Shift rotation; offline clock-in sent later for HR approval; interview clash warning.
34. Read-only MCP server at `/mcp`, limited to API key scopes.
35. Brand system: one generated colour file for screens, print, email and manifest; self-hosted fonts; style guide at `/brand`.
