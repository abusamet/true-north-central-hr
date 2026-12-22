# Changelog
## v0.7.0 — 2026-12-22
Reasons and evidence for each change are in `RESEARCH.md`.

**Security and exams**
- Employee, payslip, leave and attendance data was readable without signing in. Every private endpoint now
  needs sign-in and checks the role and department.
- Sessions expire, two-step codes are really asked for, repeated failures are slowed down, printed pages are
  escaped, and pages may run only the app's own scripts.
- Exams have one guarded entrance: Hall PIN, time window and single attempt. Answers save as you type and
  survive a reload or lost connection. Marks stay hidden until HR publishes them.

**Pay, attendance and hiring**
- Payslips show how each line was calculated. Paid lines are locked, loans stop when repaid, and joining
  months are prorated. Tax estimate, provident fund, bonus and overtime pay are settings.
- Generic bank and bKash/Nagad/Rocket payment file; people with missing details are listed.
- Holidays and weekly days off are never marked absent. ZKTeco-style device push with HR approval.
- Match score works again and lists its reasons. A hired candidate becomes an employee record in one step.

**Interface**
- New design system, 3D compass, motion that respects reduced-motion and data-saver, dark mode, phone layout,
  offline page and complete Bangla text.
- Real screens for every staff module, plus command search (Ctrl/⌘ K), notifications, calendar, saved filters,
  bulk actions with undo, first steps, analytics with sources, and an exam builder.
- Admit cards, ID cards, payslips and reports share one A4 letterhead; admit and ID cards have working QR codes.

**Platform**
- `app.py` is split into the `tnhr` package. WAL, indexes, compression and caching.
- Webhooks are signed and sent, API keys work (read-only), and email is sent over SMTP when configured.
- Tests grew from 220 to 300.
## v0.6.0 — 2026-12-18
- Central-command homepage (original True North copy/branding): navy top bar with
  Portals/Capabilities/Governance/Careers + Staff Sign In, dark navy grid hero with
  eyebrow/headline/CTAs/stats card, Choose Your Entry Point (4 portal cards + examiner
  and joining pill links), six Operational Capabilities cards, reporting-lines cards,
  navy footer with portal links.
- Staff sign-in centered card: navy header block, Sign in with Google, divider,
  email/username + password eye toggle, teal Sign In, register/IT Auth Setup links,
  public portals card (Careers / MCQ Test / Viva Guest / External Examiner).
- Careers portal: header bar with Homepage/Open Circulars/My Dashboard/Exam Hall tabs,
  search bar + filters, job list cards (code, due date, Applied/CV Locked badge),
  two-column job detail (duties/requirements, compensation) with navy locked-CV banner
  for submitted applications.
- All features/functions preserved; mobile responsive, dark mode, EN/BN. 220 tests.
## v0.5.0 — 2026-12-18
- Clean minimalistic UI redesign (navy/gold, white space, subtle borders/shadows, one accent).
- Mobile + PC optimized: responsive breakpoints, hamburger menu + bottom navigation on mobile,
  sticky blurred header, 44px+ touch targets, 16px form text (no iOS zoom), full-width mobile forms,
  tables scroll horizontally in wrappers, staff sidebar becomes a 2-column module grid on mobile.
- Skeleton loading states, skip-to-content link, aria-current nav, print stylesheet.
- Dark mode and EN/BN preserved; no features removed. 215 tests.
## v0.4.0 — 2026-12-18
- Staff Workspace (role sidebar + permission matrix), employee mgmt, Auto Attendance (QR/geofence/
  shifts/auto-absent/auto-checkout/biometric CSV/corrections), leave balances, payroll runs.
- Pipeline/merit/CRM/match score, exam/viva/examiner mgmt + examiner payments + 3rd-examiner flag.
- HRMS modules (appraisal→exit), approval inbox, self-service.
- Automation Engine (13 jobs, rules, outbox dry-run, cron/scheduler), Month-End Report Pack.
- Professional A4 print system, Admin AI Assistant (offline EN/BN/Banglish, confirmed actions).
- Universal CRUD + trash, EN/BN + dark mode + PWA + a11y, search, backup, API keys/webhooks,
  TOTP, sessions, rate limiting, deep-link jobs, expired auto-close, duplicate detection, FAQ/privacy/terms/status.
- Codespaces devcontainer + Makefile. 210 tests.
## v0.3.0 — 2026-12-18
- Exam portal: windows/countdown/waiting room auto-unlock, Hall PIN entry, screen-lock proctoring
  (5s warning, 2nd leave auto-submit), single attempt, sequential admit cards.
- Staff Authentication: unified sign-in, Google OAuth adapter stub, initial-password forced change.
- Written portal MCQ-qualified gate + Selection-Only Status (marks confidential).
- Guest dashboard tabs/header, Master CV 6 sections (25/20/20/10/15/10), locked CV snapshots.
- Org structure/reporting lines/org chart, employee transfer with continuity.
- Joining & Appointment: TN-ONB token toggle, letter download, offer accept/decline timestamped.
- FEATURES checklist in README. 141 tests.

## v0.2.0 — 2026-12-18
- Profile Strength /100, Guest Dashboard, Exam Check-In + written status, Viva Guest Panel,
  External Examiner blind marking, Joining & Onboarding, staff self-registration with activation,
  homepage portal cards/company categories/lifecycle pillars. 88 tests.

## v0.1.0 — 2026-12-18
- Initial release: career portal, candidate dashboard, exam engine, HR admin, employee core.
