<p align="center"><img src="assets/banner.svg" alt="True North Central HR" width="100%"></p>

<h1 align="center">True North Central HR</h1>
<p align="center"><b>Careers · Exams · People — one central HR portal for every True North company.</b></p>
<p align="center">
<img src="https://img.shields.io/badge/license-MIT-c9a227" alt="MIT">
<img src="https://img.shields.io/badge/python-3.11%2B-0a1f44" alt="Python">
<img src="https://img.shields.io/badge/version-v0.9.0-36e6b4" alt="Version">
<img src="https://img.shields.io/badge/PRs-welcome-137a4b" alt="PRs welcome">
</p>

## What it looks like
| Home | Staff home |
|---|---|
| ![Home page with sample cards in 3D](docs/screenshots/home.jpg) | ![Staff home with first steps](docs/screenshots/staff-home.jpg) |
| ![Pipeline board](docs/screenshots/pipeline.jpg) | ![Analytics in dark mode, with the source of each figure](docs/screenshots/analytics-dark.jpg) |

<p><img src="docs/screenshots/employee-phone-bangla.jpg" width="240" alt="Employee home on a phone, in Bangla"> <img src="docs/screenshots/home-phone.jpg" width="240" alt="Home page on a phone"></p>

All screenshots show the fictional demo data.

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
- **Goals and feedback** — goals, recognition, 360° feedback and pulse surveys; results stay hidden until enough people have answered (3 for feedback, 5 for pulse)
- **Skills and internal jobs** — skills on employees and jobs, internal openings with a match that lists its reasons
- **Policies and checklists** — policies confirmed by typed name (a record of reading, not a certified e-signature); joining and leaving checklists
- **Shift rotation and offline clock-in** — rotating shifts; a clock-in without internet is kept on the phone and sent later for HR approval
- **Interview clash check** — warns when a time is already taken
- **AI tool access** — read-only MCP server at `/mcp`, limited to the scopes of an API key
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
| Google sign-in button + config state | config tests; **needs a real `GOOGLE_CLIENT_ID` + Google Cloud setup to go live — not claimed as working OAuth** |
| HR job CRUD, shortlist/bulk status, interview, offer, CSV, audit | admin API tests + smoke |
| Org chart + reporting lines | org-tree unit + API tests |
| Employee transfer with continuity + history/approver/effective date | transfer test (record id + attendance preserved) |
| Attendance, leave approve, payroll, payslip | employee-core tests + smoke |
| Public portals buttons + footer links | UI render check |
| Staff Workspace: role sidebar (Super Admin/HR Admin/Dept Head/Finance/Employee), dashboard + month-end summary | permission + dashboard API tests |
| Employee mgmt: search/filter, profile, add/edit, status, transfer, ID card print | CRUD + ID-card tests |
| Auto Attendance: rotating daily QR token, geofence check + override request, late/grace/overtime/early flags | QR expiry + geofence + flags unit/API tests |
| Auto rules: auto-absent, auto-checkout flagged, shifts/roster, weekly off, biometric CSV import dedupe | automation + import tests |
| Attendance dashboard/register grid/CSV/print, correction request→HR approve | correction flow test |
| Leave balances/accrual, dept-head scoped approval | balance + scope tests |
| Payroll run generate, loan EMI deduction, pay status, payslip print | payroll run test |
| Pipeline board + move stage, merit list weighted, profile ranking, match score, CRM notes/tags | pipeline/merit/match tests |
| Exam mgmt: Hall PIN rotate, check-in/proctor monitor, publish results, selection-only toggle | exam mgmt tests |
| Viva/examiner mgmt, examiner per-copy payment + settlement, 3rd-examiner divergence flag | payment/divergence tests |
| Onboarding mgmt, notices targeted, reports + CSV, settings/users/org CRUD, audit viewer | API tests |
| HRMS: appraisal, training+certificates, assets, documents+expiry alerts, expenses, loans/EMI, tickets, disciplinary, promotion, resignation/exit settlement, holidays, letters | per-kind create/approve tests |
| Approval inbox, employee self-service (profile/attendance/leave/payslips/password) | inbox + self tests |
| Automation Engine: 13 jobs registry, run-now/toggle, rules, outbox queue/retry, activity feed, cron endpoint + scheduler env | job/rule/outbox tests |
| Month-End Report Pack: generate/archive/deltas/print/CSV, dashboard default summary | pack aggregate/archive/delta tests |
| Professional print: A4 letterhead/ref/date/tables/signatures/footer for pack/payslip/letters/admit/ID/register | print marker tests |
| Admin AI Assistant: offline EN/BN/Banglish chat over system data, confirmed actions, insights/anomalies, history | intent/action/permission tests |
| Applicants per job: select + Shortlist selected, auto-shortlist threshold preview/apply, shortlisted CSV/Excel/print sheet, CV download + bulk CV pack | shortlist tests |
| Universal CRUD: edit/delete/select-all/bulk delete/approve/reject/export, soft-delete trash+restore, audit | CRUD tests |
| EN/BN toggle, dark mode, PWA manifest, accessibility (aria/focus), global search | UI + search tests |
| Backup/export JSON + restore, API keys, webhooks, TOTP 2FA, sessions revoke, login rate limit, health/status | unit + API tests |
| Deep-link job URLs, company/dept/location/type filters + sort, expired circular auto-close, duplicate detection | API tests |
| FAQ/privacy/terms/notices/status pages | page tests |
| Goals, recognition, 360° feedback, pulse, skills, internal jobs, policies, checklists, rotation, offline clock-in, clash check, MCP | `tests/test_v08.py` + browser run |
| Brand colours, fonts, print layout, admit card order | `tests/test_brand.py` + browser run |


## Architecture
<p align="center"><img src="assets/architecture.svg" alt="Architecture" width="100%"></p>

`app.py` starts a standard-library web server. The code is in [`tnhr/`](tnhr/):

| File | Job |
|---|---|
| `web.py` | Requests, compression, caching, security headers, friendly errors |
| `security.py` | Password hashing, sessions, two-step sign-in, sign-in limits |
| `routes_public.py`, `routes_staff.py` | Candidate, guest, exam and staff endpoints |
| `services.py`, `payroll.py`, `queries.py`, `insights.py` | Business rules, pay calculation, shared lookups, dashboards |
| `integrations.py` | Email, webhooks, Google sign-in |
| `mcp.py` | Read-only server for AI tools |
| `growth.py` | Goals, feedback, skills, policies, checklists, rotation, offline clock-in |
| `brand.py` | Brand colours for documents, email and the app manifest |
| `storage.py`, `validation.py`, `printing.py` | Database and migrations, input checks, A4 documents |

The interface is plain JavaScript modules in [`static/js/`](static/js/) and [`static/css/`](static/css/); there is no build
step. Data is in SQLite (WAL mode). Bangla text is in `static/js/bn.js`, and a test fails if any interface
text has no translation.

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
| HR Admin | hradmin@truenorthdigital.tech | HrAdmin@123 |
| Finance | finance@truenorthdigital.tech | Finance@123 |
| Employee | employee@truenorthdigital.tech | Employee@123 |
| Candidate | candidate@example.com | Candidate@123 |
| Guest Dashboard | Application Code `TN-2026-0001` | mobile `01700000000` |
| Viva Panelist | `PANEL-001` | Panel@123 |
| External Examiner | `EXAMINER-001` | Examiner@123 |
| Exam Hall PIN (all seeded windows) | — | `TN-HALL-2026` |
| Guest / Exam entry | Application Code `TN-2026-0001`, Roll `TN-EXAM-0001` | mobile `01700000000` |

Seeded exam windows: HR Executive (upcoming, waiting-room countdown), Digital Marketing Executive (live),
Sales Executive (window closed, revised schedule).

## GitHub Codespaces
Click **Code → Codespaces → Create codespace on main**, wait for setup, then run `python3 app.py`
(or `make run`) and open the forwarded port **8801**. Tests: `make test`.

## Automation deployment
In-process scheduler: `TNHR_AUTOMATION=1 python3 app.py`. Or cron:
```cron
*/15 * * * * curl -X POST -H "X-Cron-Secret: $TNHR_CRON_SECRET" http://127.0.0.1:8801/api/cron/run-due
```
Set `TNHR_CRON_SECRET` in the environment. Without `TNHR_SMTP_HOST`, emails stay in the outbox marked
"Not sent". There is no SMS provider yet.

## Settings
Settings are environment variables; the app does not read a `.env` file by itself. All are optional and
listed in [`.env.example`](.env.example). For a public server set at least:

```bash
export TNHR_PUBLIC_URL=https://hr.example.com TNHR_TRUST_PROXY=1 TNHR_AUTOMATION=1
```
Run it behind a reverse proxy that provides HTTPS. Set `TNHR_TRUST_PROXY=1` only behind such a proxy.

## Before real use
1. On a new server set `TNHR_DEMO=0`: it starts empty, with one administrator and no demo passwords. [`deploy/`](deploy/README.md) does
   this for an OVHcloud server. On an installation that already has the demo data, deactivate every demo account and change the Hall PIN. A "Demo workspace" label stays on pages and prints
   until the demo candidate and employee are deactivated.
2. Turn on two-step sign-in for administrators, and set the office location for attendance.
3. Have your lawyer or accountant confirm the rules marked **CONFIRM** in [`RESEARCH.md`](RESEARCH.md). Tax
   estimate, provident fund and festival bonus are off until you turn them on.
4. Match the generic bank/wallet CSV to your bank's own template.

## Going back to the previous version
1. In the app, open **Settings → Backup** and download a backup. Also copy `data.sqlite3` with the app stopped.
2. `git checkout v0.8.1` returns the code to v0.8.1 (also on branch `backup/pre-v0.9-2026-12-25`); `git checkout v0.8.0` returns it to v0.8.0; `git checkout brand/backup-pre-v2` returns it to v0.7.0; `git checkout backup/pre-improvement-2026-12-23`
   returns it to v0.6.0.
3. Start it with the database copy you made **before** upgrading. New versions only add tables and columns,
   but the older versions have not been tested against an upgraded database.

## Tests
```bash
python3 -m unittest discover -s tests -v
```

## Agentic prompts
Ready-to-use HR assistant prompts and the recruitment automation workflow live in [`prompts/`](prompts/).

## Brand and design system
Colours, type and motion come from one generated file, `static/css/tokens.css`. Super Admins can see every part live at
`/brand`. Rules: [`docs/brand/DESIGN-SYSTEM.md`](docs/brand/DESIGN-SYSTEM.md). Names and voice: [`docs/brand/BRAND.md`](docs/brand/BRAND.md).
In Bangla, the menu offers Bangla or English digits.

## Limitations (honest)
- Sandbox/demo grade: demo credentials and fictional seed data; harden auth, add HTTPS, email/SMS and backups before production.
- Screen-lock proctoring is browser-level (visibility/blur/fullscreen + 5-second warning + auto-submit) — strong for online screening, not a substitute for supervised exams or dedicated proctoring software.
- Google sign-in follows Google's documented flow but has not been tried with a real Google client. Without
  `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` the button says it is not configured.
- Payroll shows how each line was calculated, but it is not a certified statutory payroll. See "Before real use".
- The Admin AI Assistant is a fixed set of offline rules, not a language model. It never acts without confirmation.
- Device push follows the ZKTeco ADMS message format and is tested with simulated messages, not a real device.
- The owner's star-needle logo file is not in this repository, so the name appears as text and no substitute is drawn.
- Pulse and 360° results are hidden for small groups, but a database administrator can still read the tables.
- Automatic emails carry the brand but their text is English only.
- Not on PyPI; install from git as above.

## Roadmap
The full list, with reasons and acceptance tests, is in [`RESEARCH.md`](RESEARCH.md#7-roadmap).

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md). Please keep all sample data fictional.

## License
MIT — Copyright (c) 2026 Abu Samet Ibna Haque. See [LICENSE](LICENSE).
