<p align="center"><img src="assets/banner.svg" alt="True North Central HR" width="100%"></p>

<h1 align="center">True North Central HR</h1>
<p align="center"><b>Careers · Exams · People — one central HR portal for every True North company.</b></p>
<p align="center">
<img src="https://img.shields.io/badge/license-MIT-c9a227" alt="MIT">
<img src="https://img.shields.io/badge/python-3.11%2B-0a1f44" alt="Python">
<img src="https://img.shields.io/badge/version-v0.2.0-c9a227" alt="Version">
<img src="https://img.shields.io/badge/PRs-welcome-137a4b" alt="PRs welcome">
</p>

## Why this exists
Growing groups end up recruiting through scattered forms, inboxes and spreadsheets. True North Central HR puts the whole journey in one place: public career portal → application → screening → online exam with admit card → interview → offer → employee records, attendance, leave and payroll — across multiple companies and departments, with an audit log over everything.

Built by **Abu Samet Ibna Haque** for **True North Digital**. Original code, design and copy; navy/gold True North branding.

## Key features
- **Career portal** — job search/filter (keyword, department, location, type), job detail, CV-builder application form, instant Application ID (`TN-2026-0001`)
- **Candidate dashboard** — status pipeline (Applied → Screening → Shortlisted → Exam → Interview → Offer → Hired), admit card with roll + instructions, HR notices, profile edit
- **Online exam engine** — MCQ + written sections, countdown timer with auto-submit, instant MCQ scoring, written marking queue, proctoring-lite tab-switch counter
- **HR admin** — stats dashboard, job CRUD (publish/close, vacancy, deadline, optional salary), applicant search/filter, CV view, bulk status moves, exam creation, admit-card issue, interview scheduling, printable offer letters, notice broadcast, multi-company/departments, roles (Super Admin / HR / Dept Head / Candidate), audit log, CSV export
- **Application Profile Strength /100** — category breakdown (Personal / Education / Work / Training / Social / Career) with boost prompts; guidance only, never blocks applying
- **Guest Dashboard** — candidates track status, admit card and notices with Application Code + mobile, no password
- **Exam Check-In** — code + mobile, timestamped irreversible check-in, timer cannot pause, auto-submit warning; Written Test & Status lookup shows marks/remarks after evaluation
- **Viva Guest Panel** — panelist ID + passcode sign-in, assigned viva sessions, locked score submission
- **External Examiner** — examiner ID + passcode, blind marking queue (candidate identity hidden), marks + remarks
- **Joining & Onboarding** — access by application code + mobile or HR onboarding token, appointment letter view, digital self-onboarding (bank / emergency / document checklist)
- **Staff self-registration** — employees request accounts (Super Admin / HR Admin / Dept Head / Finance / Employee); Super Admin activation required before first login
- **Homepage portals** — six portal cards, operating-company categories, people-lifecycle pillars
- **Employee core** — directory, attendance check-in/out, leave apply/approve, payroll summary, printable payslips
- **Zero-install** — Python 3.11+ standard library only (http.server + SQLite), one command to run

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

## Tests
```bash
python3 -m unittest discover -s tests -v
```

## Agentic prompts
Ready-to-use HR assistant prompts and the recruitment automation workflow live in [`prompts/`](prompts/).

## Limitations (honest)
- Sandbox/demo grade: demo credentials and fictional seed data; harden auth, add HTTPS, email/SMS and backups before production.
- Proctoring is "lite" (tab-switch counting + fullscreen guidance) — not a substitute for supervised exams.
- Payroll is a summary demo, not a statutory payroll engine.
- Not on PyPI; install from git as above.

## Roadmap
- Email/SMS notifications, CV file upload + parsing, question bank import, Bengali UI toggle, Docker image, role-scoped department views.

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md). Please keep all sample data fictional.

## License
MIT — Copyright (c) 2026 Abu Samet Ibna Haque. See [LICENSE](LICENSE).
