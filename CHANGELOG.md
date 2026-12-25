# Changelog
## v0.9.0 — 2026-12-25
No database change. Exam rules, blind marking and pay calculation are unchanged.

**Brand v1.0**
- Navy `#0A1428`, mint `#36E6B4` for actions, gold `#FFC247` for highlights. Sora for headings, Inter for text, JetBrains Mono for codes.
- Applied to every screen, printed documents, email, app icons and a new share picture. 38 colour pairs checked, 0 failures.
- The compass needle on the home page and loading screen is gone: it looked like a substitute for the logo. The logo itself still
  waits for the owner's file.

**Interface**
- Home page with three sample cards in 3D that follow the mouse. Staff home has larger key figures with depth.
- Charts grow in, buttons and cards respond to press. All of it stops with the reduced-motion setting.
- Approvals and notifications refresh by themselves every 20 seconds, and never while someone is typing or has a dialog open.
- Approve and Reject respond at once. If the server refuses, the row comes back with the reason.
- Keyboard shortcuts: `?` lists them, `G` then a letter opens a page. They can be switched off.

**Security and operation**
- `TNHR_DEMO=0` starts without sample data and without the published demo passwords. Use it on every public server.
- The server warns when demo accounts are active and other machines can connect.
- `deploy/`: install, update and daily backup for an OVHcloud server.

**Fixed**
- Running all tests in one command could write to the real `data.sqlite3`. Tests now always use a temporary database.
- After a file changed on a running server, browsers could load two copies of a module and staff pages failed.

**Going back.** Branch `backup/pre-v0.9-2026-12-25`, or `git checkout v0.8.1`. The database is the same in both versions.

## v0.8.1 — 2026-12-24
No database change. Exam rules, marking and pay are unchanged.

**Design check**
- Twelve original illustrations for empty screens, the application-received screen and a new "Page not found" page.
- An unknown address now says so. It used to show the home page without a word.
- Every page has one main heading, so screen readers can announce where you are.
- Empty lists no longer show a search box and filters with nothing to search.
- Sign-in and QR errors say what to do next.

**Going back.** `git checkout v0.8.0`. The database is the same in both versions.

## v0.8.0 — 2026-12-22
**New for staff**
- Goals, recognition, 360° feedback and pulse surveys. Pulse needs 5 answers and feedback 3 before anything is shown.
- Skills, internal jobs with a skills match, policies confirmed by typed name, joining and leaving checklists.
- Rotating shifts. Clock-in without internet is kept on the phone and sent later for HR approval.
- Interview booking warns about clashes. A read-only MCP server lets AI tools query data with a scoped API key.

**Brand (Gates 0–3 and 5–8 of `docs/brand/BRAND-PROMPT-v2.md`)**
- One generated colour file for screens, print, email and the app manifest; CI fails on a colour written elsewhere.
- Public Sans, Noto Sans Bengali and JetBrains Mono, self-hosted. Bangla amounts now line up digit under digit.
- Each status has its own icon shape. Pending leave and unpaid salary show beside the balance.
- Admit card in the Bangladeshi order with Roll No. and Tracking ID largest. Payslips say if they are unpaid.
- Branded email, live style guide at `/brand`, and a choice of digits in Bangla. The WebGL layer is retired.
- Gate 4 (logo) is waiting for the original compass file.

**Fixed**
- Clicking a menu right after closing a dialog could leave the old page on screen.
- The staff header broke at 320 px and pushed the bell off the screen.
- Two panel members could draw the same random ID, and the second could not be added.
- Suggested shortlists say why someone is not moved, and count only the people who were.
- Public pages such as Questions no longer carry signature lines or "Confidential".

**Going back.** Branch `brand/backup-pre-v2` is the state before the brand work and before v0.8.0. New tables and columns are ignored by v0.7.0.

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
