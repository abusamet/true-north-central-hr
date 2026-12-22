# Inventory before the brand build (Gate 0)

Taken from commit `40af979`, before any visual change. Backup branch: `brand/backup-pre-v2`.

## Pages and the surface each belongs to

| Surface | Where it is drawn |
|---|---|
| Career portal: home, jobs, job detail, apply | `static/js/public.js` |
| Sign-in, register, password reset, joining | `static/js/auth.js`, `static/js/portals.js` |
| Candidate and guest dashboards, Master CV, profile | `static/js/public.js` |
| Exam list, waiting room, exam screen, lock overlay | `static/js/exam.js` |
| Viva panel, external examiner | `static/js/portals.js` |
| Staff home, my records, leave, calendar, notices, command palette | `static/js/staff.js` |
| Goals, feedback, pulse, skills, policies, checklists | `static/js/staff-growth.js` |
| Employees, attendance, requests, approvals, onboarding | `static/js/staff-people.js` |
| Jobs admin, pipeline, merit, exams, vivas | `static/js/staff-hiring.js` |
| Payroll, month pack, analytics, reports | `static/js/staff-pay.js`, `static/js/charts.js` |
| Assistant, automation, settings, security, audit, trash | `static/js/staff-system.js` |
| Shell: header, menu, bottom bar, footer, toasts, dialogs | `static/index.html`, `static/js/app.js`, `static/js/core.js` |

There is no template engine and no partials: every screen is a function in the files above.

## Stylesheets

`static/css/app.css` for the app, and one `<style>` block inside `tnhr/printing.py` for all printed documents.

## Fonts

| Font | File | Self-hosted | Loaded by |
|---|---|---|---|
| Manrope (variable) | `static/fonts/manrope.woff2` | yes | `app.css`, preloaded in `index.html`, cached by `sw.js` |
| Hind Siliguri 400, 700 | `static/fonts/hind-siliguri-*.woff2` | yes | `app.css`, cached by `sw.js` |
| Georgia, Arial | system | no file | print documents |

## Logo and icon references

There is **no compass logo file in the repository**. What stands in its place:

| Place | What is shown |
|---|---|
| Header and footer | Text: "TRUE NORTH CENTRAL HR" |
| Print letterhead | Text: "TRUE NORTH" |
| Browser tab, home-screen icon | `static/icons/icon.svg`, `icon-180/192/512.png`: a plain "TN" lettermark |
| README | `assets/banner.svg` (text) |

## Print paths (all through `print_doc` in `tnhr/printing.py`)

Admit card, payslip, appointment letter, employee ID card, attendance register, month-end pack, HR record letters,
shortlist, candidate CV, bulk CV pack, job circular, and the four information pages (questions, privacy, terms, status).

Email is sent as plain text only (`tnhr/integrations.py`), with no brand on it.

## Every hard-coded colour

171 values on 79 lines.

| File and line | Count | Values |
|---|---|---|
| `static/css/app.css:1` | 2 | `#0a1f44` `#c9a227` |
| `static/css/app.css:9` | 5 | `#0a1f44` `#16305f` `#071a3d` `#c9a227` `#765a00` |
| `static/css/app.css:10` | 7 | `#f5f7fb` `#fff` `#fff` `#14213d` `#52617c` `#dfe5ef` `#eaeff7` |
| `static/css/app.css:11` | 5 | `#0a1f44` `#fff` `#1d4f9c` `#2a5caa` `#d5e1f3` |
| `static/css/app.css:12` | 7 | `#0f6b41` `#e3f3ea` `#a8231b` `#fbe8e6` `#765a00` `#fbf3d9` `#e6cf8b` |
| `static/css/app.css:13` | 4 | `rgb(10 31 68/.05)` `rgb(10 31 68/.06)` `rgb(10 31 68/.08)` `rgb(10 31 68/.16)` |
| `static/css/app.css:16` | 7 | `#0a1120` `#111c31` `#16233d` `#e8eef8` `#a7b5d0` `#26375a` `#1a2a49` |
| `static/css/app.css:17` | 6 | `#c9a227` `#1d1500` `#9dbdf5` `#e6c65c` `#5b8def` `#22365f` |
| `static/css/app.css:18` | 7 | `#7fdcab` `#0f2e20` `#ff9f96` `#3a1815` `#ecd078` `#2e260e` `#665620` |
| `static/css/app.css:19` | 4 | `rgb(0 0 0/.3)` `rgb(0 0 0/.25)` `rgb(0 0 0/.4)` `rgb(0 0 0/.45)` |
| `static/css/app.css:36` | 1 | `#c9a22755` |
| `static/css/app.css:38` | 1 | `#fff` |
| `static/css/app.css:47` | 1 | `#1d1500` |
| `static/css/app.css:50` | 3 | `#a8231b` `#a8231b` `#fff` |
| `static/css/app.css:99` | 2 | `#fff` `#1d1500` |
| `static/css/app.css:118` | 1 | `#fff` |
| `static/css/app.css:119` | 2 | `#fff` `#ffffff44` |
| `static/css/app.css:123` | 1 | `rgb(4 12 30/.6)` |
| `static/css/app.css:129` | 1 | `#fff` |
| `static/css/app.css:131` | 3 | `#0c1c3a` `#fff` `#ffffff24` |
| `static/css/app.css:132` | 1 | `#ff8379` |
| `static/css/app.css:133` | 1 | `#f0d06a` |
| `static/css/app.css:145` | 2 | `#0c1c3a` `#fff` |
| `static/css/app.css:154` | 2 | `#fff` `#ffffff17` |
| `static/css/app.css:155` | 1 | `#fff` |
| `static/css/app.css:158` | 1 | `#dbe6f7` |
| `static/css/app.css:159` | 1 | `#fff` |
| `static/css/app.css:160` | 1 | `#fff` |
| `static/css/app.css:161` | 1 | `#1d1500` |
| `static/css/app.css:170` | 1 | `#b9cbe8` |
| `static/css/app.css:173` | 1 | `#dbe6f7` |
| `static/css/app.css:178` | 1 | `#fff` |
| `static/css/app.css:183` | 1 | `#c7d6ef` |
| `static/css/app.css:184` | 2 | `#ffffff66` `#fff` |
| `static/css/app.css:185` | 1 | `#b9cbe8` |
| `static/css/app.css:186` | 1 | `#fff` |
| `static/css/app.css:189` | 1 | `rgb(201 162 39/.55)` |
| `static/css/app.css:190` | 1 | `rgb(157 189 245/.4)` |
| `static/css/app.css:191` | 2 | `rgb(201 162 39/.24)` `rgb(201 162 39/.8)` |
| `static/css/app.css:192` | 1 | `#f0d06a` |
| `static/css/app.css:193` | 2 | `#e6c65c` `#9dbdf5` |
| `static/css/app.css:214` | 2 | `#fff` `#c7d6ef` |
| `static/css/app.css:220` | 2 | `#fff` `#b9cbe8` |
| `static/css/app.css:226` | 1 | `#fff` |
| `static/css/app.css:228` | 1 | `#fff` |
| `static/css/app.css:229` | 1 | `#ffb0a8` |
| `static/css/app.css:232` | 1 | `#fff` |
| `static/css/app.css:234` | 2 | `#071a3dfa` `#fff` |
| `static/css/app.css:241` | 1 | `#fff` |
| `static/css/app.css:243` | 1 | `#fff` |
| `static/css/app.css:244` | 1 | `#c7d6ef` |
| `static/css/app.css:256` | 1 | `#1d1500` |
| `static/css/app.css:258` | 1 | `#7b4fc4` |
| `static/css/app.css:259` | 1 | `#fff` |
| `static/css/app.css:262` | 1 | `#fff` |
| `static/css/app.css:266` | 1 | `#fff` |
| `static/css/app.css:295` | 2 | `#fff` `#000` |
| `static/index.html:6` | 1 | `#071a3d` |
| `static/manifest.webmanifest:8` | 1 | `#0a1f44` |
| `static/manifest.webmanifest:9` | 1 | `#0a1f44` |
| `static/icons/icon.svg:1` | 3 | `#0a1f44` `#fff` `#c9a227` |
| `assets/banner.svg:1` | 7 | `#0a1f44` `#1b3a75` `#c9a227` `#ffffff` `#c9a227` `#c9d6ef` `#c9a227` |
| `assets/architecture.svg:1` | 15 | `#0a1f44` `#ffffff` `#122c5c` `#c9a227` `#c9d6ef` `#122c5c` `#c9a227` `#c9d6ef` `#122c5c` `#c9a227` `#c9d6ef` `#c9a227` `#0a1f44` `#0a1f44` `#c9a227` |
| `static/js/qr.js:46` | 2 | `#fff` `#000` |
| `tnhr/printing.py:13` | 1 | `#111` |
| `tnhr/printing.py:14` | 1 | `#c9a227` |
| `tnhr/printing.py:15` | 2 | `#0a1f44` `#c9a227` |
| `tnhr/printing.py:16` | 1 | `#333` |
| `tnhr/printing.py:17` | 1 | `#0a1f44` |
| `tnhr/printing.py:18` | 1 | `#ccc` |
| `tnhr/printing.py:20` | 3 | `#999` `#0a1f44` `#fff` |
| `tnhr/printing.py:21` | 3 | `#f3ecd4` `#0a1f44` `#555` |
| `tnhr/printing.py:22` | 2 | `#666` `#555` |
| `tnhr/printing.py:24` | 1 | `#111` |
| `tnhr/printing.py:25` | 2 | `#ccc` `#555` |
| `tnhr/printing.py:26` | 2 | `#0a1f44` `#fff` |
| `tnhr/printing.py:27` | 3 | `#000` `#fff` `#000` |
| `tnhr/printing.py:105` | 1 | `#0a1f44` |
| `tnhr/printing.py:110` | 1 | `#0a1f44` |