# API Reference
Base: http://127.0.0.1:8801 · Auth: `Authorization: Bearer <token>`

| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | /api/health | public | health |
| GET | /api/jobs?q=&department=&location=&type= | public | published jobs |
| GET | /api/jobs/{id} | public | job detail |
| POST | /api/auth/register | public | candidate account |
| POST | /api/auth/login | public | login -> token |
| GET/PUT | /api/auth/me, /api/auth/profile | user | profile |
| POST | /api/apply | candidate | apply with CV JSON |
| GET | /api/my/applications | candidate | pipeline + admit card |
| GET/POST | /api/exams | public/HR | list/create exams |
| POST | /api/exams/{id}/start, /submit | candidate | attempt + scoring |
| GET | /api/admin/stats, /applications, /attempts, /audit, /users | HR | admin data |
| POST | /api/admin/applications/status | HR | bulk pipeline move |
| POST | /api/admin/interviews, /offers | HR | schedule / offer letter |
| GET | /api/admin/export.csv | HR | applicants CSV |
| GET/POST | /api/notices | public/HR | notices |
| GET | /api/org | public | companies + departments |
| GET/POST | /api/employees, /attendance, /leaves | mixed | employee core |
| GET | /api/payroll, /api/payroll/{id}/payslip | HR | payroll + payslip |
| GET | /api/portals | public | 6 portals, company categories, lifecycle pillars |
| GET/POST | /api/profile-strength | user/public-compute | strength /100 + boosts |
| POST | /api/guest/login | code+mobile | guest session + dashboard |
| GET | /api/guest/dashboard | guest token | status, admit card, strength, notices |
| POST | /api/exam/checkin | code+mobile | irreversible timestamped check-in |
| POST | /api/guest/written-status | code+mobile | MCQ/written marks + remarks |
| POST | /api/panel/login | panelist ID+passcode | viva panel session |
| GET | /api/panel/sessions | panel token | assigned viva sessions |
| POST | /api/panel/sessions/{id}/score | panel token | locked 0-100 score |
| POST | /api/admin/panelists, /api/admin/viva | HR | create panelist / assign viva |
| POST | /api/examiner/login | examiner ID+passcode | examiner session |
| GET | /api/examiner/queue | examiner token | blind written scripts |
| POST | /api/examiner/attempts/{id}/mark | examiner token | marks + remarks |
| POST | /api/admin/examiners | HR | create examiner |
| POST | /api/admin/onboarding/invite | HR | issue onboarding token |
| POST | /api/joining/access | code+mobile or token | appointment letter + form |
| POST | /api/joining/submit | code+mobile or token | self-onboarding submit |
| POST | /api/auth/staff-register | public | staff account request (pending) |
| GET | /api/admin/staff-pending | Super Admin | activation queue |
| POST | /api/admin/staff/{id}/approve, /reject | Super Admin | activate / reject staff |
