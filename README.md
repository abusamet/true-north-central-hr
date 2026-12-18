<p align="center"><img src="assets/banner.svg" alt="True North Central HR" width="100%"></p>

<h1 align="center">True North Central HR</h1>
<p align="center"><b>Careers · Exams · People — one central HR portal for every True North company.</b></p>
<p align="center">
<img src="https://img.shields.io/badge/license-MIT-c9a227" alt="MIT">
<img src="https://img.shields.io/badge/python-3.11%2B-0a1f44" alt="Python">
<img src="https://img.shields.io/badge/version-v0.3.0-c9a227" alt="Version">
<img src="https://img.shields.io/badge/PRs-welcome-137a4b" alt="PRs welcome">
</p>

## Why this exists
Growing groups end up recruiting through scattered forms, inboxes and spreadsheets. True North Central HR puts the whole journey in one place: public career portal → application → screening → online exam with admit card → interview → offer → employee records, attendance, leave and payroll — across multiple companies and departments, with an audit log over everything.

Built by **Abu Samet Ibna Haque** for **True North Digital**. Original code, design and copy; navy/gold True North branding.

## Key features
- **Career portal** — job search/filter (keyword, department, location, type), job detail, CV-builder application form, instant Application ID (`TN-2026-0001`)
- **Candidate dashboard** — status pipeline (Applied → Screening → Shortlisted → Exam → Interview → Offer → Hired), admit card with roll + instructions, HR notices, profile edit
- **Online exam portal** — Available Exam Windows (Upcoming / Live / Window Closed / Revised Schedule) with live countdown, Verified Waiting Room (paper auto-unlocks at start), Exam Hall PIN check-in (HR-issued, stored hashed), one shared timer for Section A MCQ + Section B Written (plain-text box, autocorrect off), strict screen-lock proctoring (fullscreen, 5-second final warning, second leave auto-submits the single attempt), proctor-event log for HR
- **Sequential admit cards** — MCQ + Written cards unlock per stage, download/print view
- **Staff Authentication** — unified sign-in (Email OR Username/User ID + password, show/hide) for Staff, Viva Panelists and Written Examiners; Sign in with Google button (OAuth adapter, `GOOGLE_CLIENT_ID` env; honest not-configured demo state); new-staff initial password = registered mobile with forced change; IT Auth Setup panel
- **Written Test Portal & Selection Status** — only MCQ-qualified candidates unlock the written portal; Selection-Only Status mode keeps marks strictly confidential (selected / not selected / next stage), HR can switch marks visibility
- **Guest Candidate dashboard** — tabs My Applications & Shortlisting / Upcoming & Open Circulars / My Master CV (For Future Posts) with counts, profile header (photo, Guest Candidate Account, login email, auto-convert to Regular Employee Hub note), Refresh Status + Sign Out, live-updates notice
- **Master CV vs locked snapshots** — 6 numbered CV sections with pts badges, Expand/Collapse + Expand All/Collapse All, Save & Continue to Next Section, Save Master CV Changes; submitted post CVs are permanently locked snapshots, Master CV edits affect future posts only
- **Organization structure** — reporting lines (Direct Under Central Admin & HR; Direct Under Chairman monitored via Central HR), org chart, employee posting/transfer across companies with continuity of records + transfer history
- **Candidate Joining & Appointment** — toggle By Application Code / By Onboarding Token (`TN-ONB-…`), registered-mobile verification, Open Joining Pass, download approved appointment letter, confirm offer acceptance (accept/decline with timestamp), onboarding paperwork
- **HR admin** — stats dashboard, job CRUD (publish/close, vacancy, deadline, optional salary), applicant search/filter, CV view, bulk status moves, exam creation, admit-card issue, interview scheduling, printable offer letters, notice broadcast, multi-company/departments, roles (Super Admin / HR / Dept Head / Candidate), audit log, CSV export
- **Application Profile Strength /100** — category breakdown (Personal 25 / Educational 20 / Work 20 / Training 10 / Social 15 / Career 10, detail lines + Complete badges) with boost prompts; guidance only, never blocks applying
- **Guest Dashboard** — candidates track status, admit card and notices with Application Code + mobile, no password
- **Exam Check-In** — code + mobile, timestamped irreversible check-in, timer cannot pause, auto-submit warning; Written Test & Status lookup shows marks/remarks after evaluation
- **Viva Guest Panel** — panelist ID + passcode sign-in, assigned viva sessions, locked score submission
- **External Examiner** — examiner ID + passcode, blind marking queue (candidate identity hidden), marks + remarks
- **Joining & Onboarding** — access by application code + mobile or HR onboarding token, appointment letter view, digital self-onboarding (bank / emergency / document checklist)
- **Staff self-registration** — employees request accounts (Super Admin / HR Admin / Dept Head / Finance / Employee); Super Admin activation required before first login
- **Homepage portals** — six portal cards, operating-company categories, people-lifecycle pillars
- **Employee core** — directory, attendance check-in/out, leave apply/approve, payroll summary, printable payslips
- **Zero-install** — Python 3.11+ standard library only (http.server + SQLite), one command to run


## FEATURES checklist (verified)
Every item below is covered by the automated test suite (`python3 -m unittest discover -s tests`)
and was exercised in a live end-to-end smoke run on a fresh database before release.

| Feature | How verified |
|---|---|
| Career portal: search/filter, apply, Application ID | API tests + smoke apply flow |
| Guest Dashboard tabs/counts/header/Refresh/Sign Out | guest login API test + UI render |
| Master CV 6 sections, pts badges, expand/collapse, save & continue | CV-sections API test + UI |
| Submitted CV snapshot permanently locked; Master edits don't affect it | snapshot tests (edit returns 403) |
| Profile Strength exact weights 25/20/20/10/15/10, detail lines, Complete badges | pure unit tests |
| Exam windows Upcoming/Live/Closed/Revised + countdown | window-state unit + API tests |
| Waiting room, paper auto-unlock at start, locked before start | entry/waiting/paper API tests |
| Hall PIN check-in (hashed, wrong PIN rejected), declaration, Switch Candidate | entry API tests |
| Screen-lock proctoring: 5s warning, >5s or 2nd leave auto-submit, event log | proctor unit + API tests |
| Single attempt enforcement | re-entry after submit returns 409 (test) |
| Sequential MCQ/Written admit cards + print download | admit unit + guest API tests |
| Written portal MCQ-qualified gate + countdown | written-portal API test |
| Selection-Only Status hides marks; HR can show marks | selection unit + API tests |
| Viva Guest Panel scoring (locked) | panel API tests + smoke |
| External Examiner blind marking | blind-queue API test (identity absent) + smoke |
| Joining toggle code/token (`TN-ONB-…`), mobile verify, mismatch rejected | joining API tests |
| Appointment letter download (approved offers only) | letter gate test (403 before offer) |
| Offer accept/decline with timestamp, final decision | offer-decision tests (409 on re-decide) |
| Onboarding paperwork submit | joining submit test + smoke |
| Staff unified sign-in (email/username/User ID), show/hide password | username + unified login tests |
| Initial password = mobile, forced change on first login | staff-account test |
| Staff self-registration → Super Admin activation → login | activation flow test |
| Google sign-in button + config state | config/stub tests; **needs a real `GOOGLE_CLIENT_ID` + Google Cloud setup to go live — not claimed as working OAuth** |
| HR job CRUD, shortlist/bulk status, interview, offer, CSV, audit | admin API tests + smoke |
| Org chart + reporting lines | org-tree unit + API tests |
| Employee transfer with continuity + history/approver/effective date | transfer test (record id + attendance preserved) |
| Attendance, leave approve, payroll, payslip | employee-core tests + smoke |
| Public portals buttons + footer links | UI render check |

## Architecture
<p align="center"><img src="assets/architecture.svg" alt="Architecture" width="100%"></p>

Single-file backend (`app.py`) serving a JSON API + responsive single-page UI (`static/index.html`), persisted in SQLite. Passwords are PBKDF2-hashed; sessions are bearer tokens; every HR action is audit-logged.

## Quick start
```bash
git clone https://github.com/abusamet/true-north-central-hr.git
cd true-north-central-hr
python3 app.py
# open http://127.0.0.1:8801
```

### Sandbox demo accounts (fictional data — change before real use)
| Role | Email | Password |
|---|---|---|
| Super Admin | admin@truenorthdigital.tech | Admin@123 |
| HR | hr@truenorthdigital.tech | Hr@12345 |
| Dept Head | head@truenorthdigital.tech | Head@123 |
| Candidate | candidate@example.com | Candidate@123 |
| Guest Dashboard | Application Code `TN-2026-0001` | mobile `01700000000` |
| Viva Panelist | `PANEL-001` | Panel@123 |
| External Examiner | `EXAMINER-001` | Examiner@123 |
| Exam Hall PIN (all seeded windows) | — | `TN-HALL-2026` |
| Guest / Exam entry | Application Code `TN-2026-0001`, Roll `TN-EXAM-0001` | mobile `01700000000` |

Seeded exam windows: HR Executive (upcoming, waiting-room countdown), Digital Marketing Executive (live),
Sales Executive (window closed, revised schedule).

## Tests
```bash
python3 -m unittest discover -s tests -v
```

## Agentic prompts
Ready-to-use HR assistant prompts and the recruitment automation workflow live in [`prompts/`](prompts/).

## Limitations (honest)
- Sandbox/demo grade: demo credentials and fictional seed data; harden auth, add HTTPS, email/SMS and backups before production.
- Screen-lock proctoring is browser-level (visibility/blur/fullscreen + 5-second warning + auto-submit) — strong for online screening, not a substitute for supervised exams or dedicated proctoring software.
- Google sign-in is an OAuth adapter stub: the button/config state are real, but live Google authentication needs your own `GOOGLE_CLIENT_ID`/secret and Google Cloud redirect setup.
- Payroll is a summary demo, not a statutory payroll engine.
- Not on PyPI; install from git as above.

## Roadmap
- Email/SMS notifications, CV file upload + parsing, question bank import, Bengali UI toggle, Docker image, role-scoped department views.

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md). Please keep all sample data fictional.

## License
MIT — Copyright (c) 2026 Abu Samet Ibna Haque. See [LICENSE](LICENSE).
