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
| GET | /api/exam-windows, /api/exam-windows/{id} | public | windows + state/countdown/instructions |
| POST | /api/exam/entry | hall PIN + identity | check-in + waiting room (entry token) |
| GET | /api/exam/waiting-room?entry_token= | entry token | countdown / auto-unlock state |
| POST | /api/exam/paper | entry token | paper when live (403 while waiting) |
| POST | /api/exam/proctor-event | entry token | log leave/return, auto-submit decision |
| GET | /api/admin/exam-checkins, /api/admin/proctor-events | HR | check-ins + proctor log |
| POST | /api/admin/exams/{id}/hall-pin, /selection-mode | HR | set PIN (hashed) / marks visibility |
| GET | /api/my/admit-cards | candidate | sequential admit cards |
| POST | /api/guest/admit-cards, /api/guest/admit-card-print | code+mobile | cards / printable card |
| POST | /api/guest/written-portal, /api/guest/selection-status | code+mobile | qualified gate / selection-only status |
| GET | /api/auth/google/config · POST /api/auth/google | public | Google OAuth adapter state |
| POST | /api/auth/unified-login | identifier+password | staff / viva panelist / written examiner |
| POST | /api/auth/change-password | user | forced initial-password change |
| POST | /api/admin/staff-accounts | HR | create staff (initial password = mobile) |
| GET | /api/cv-sections | public | 6 Master CV sections + weights |
| GET/PUT | /api/my/master-cv | candidate | reusable Master CV |
| POST | /api/guest/master-cv, /api/guest/master-cv/save | code+mobile | guest Master CV |
| PUT | /api/my/applications/{id}/cv | candidate | always 403 — submitted snapshot locked |
| GET | /api/org-structure | public | reporting lines + org chart |
| POST | /api/admin/employees/{id}/transfer | HR | posting/transfer with continuity |
| GET | /api/employees/{id}/history | public | transfer history + record counts |
| POST | /api/joining/offer-decision | code/token+mobile | accept/decline (timestamped, final) |
| POST | /api/joining/appointment-letter | code/token+mobile | approved letter download (HTML) |

| GET | /api/staff/dashboard | staff | dashboard + month-end summary |
| GET/POST/PUT | /api/staff/employees[/{id}[/id-card]] | HR/self | employee mgmt + ID card |
| GET/POST | /api/staff/attendance[/qr,/qr-scan,/import,/register,/corrections,/auto-absent,/auto-checkout] | staff | auto attendance |
| GET/POST | /api/staff/shifts[/assign] | HR | roster/shifts |
| GET/POST | /api/staff/leaves[/{id}/approve|reject,/balance/{id}] | staff | leave |
| GET/POST | /api/staff/payroll[/run,/items/{id}/pay|payslip] | Finance/HR | payroll runs |
| GET/POST | /api/staff/pipeline[/move], /merit, /crm | HR | pipeline/merit/CRM |
| GET/POST | /api/staff/exams/{id}/hall-pin|publish-results|selection-only | HR | exam mgmt |
| GET/POST | /api/staff/viva, /examiners[/assign], /examiner-payments[/approve] | HR/Finance | viva/examiner |
| GET/POST | /api/staff/onboarding, /notices, /reports[/{kind}.csv] | staff | onboarding/reports |
| GET/POST | /api/staff/month-pack[/generate] ?format=print|csv | staff | month-end pack |
| GET/POST/PUT | /api/staff/settings, /users, /org/{companies,departments}, /audit | admin/HR | settings |
| GET/POST | /api/staff/hrms[/{id}/approve|reject|complete|return|close|print] | staff | HRMS records |
| GET | /api/staff/approvals | staff | approval inbox |
| GET/POST | /api/staff/automation[/jobs/{name}/run|toggle,/rules/{id}/toggle,/outbox/send] | HR | automation |
| POST | /api/cron/run-due (X-Cron-Secret) | cron | run due jobs |
| GET/POST | /api/staff/crud/{table}, /trash, /crud/{table}/{id}/restore | HR | universal CRUD |
| GET/POST | /api/staff/ai/chat, /ai/history, /ai/insights | Super/HR Admin | Admin AI |
| GET/POST | /api/staff/search, /backup, /api-keys, /webhooks, /sessions, /totp/*, /me | staff | improvements |
| GET | /job/{id}, /faq, /privacy, /terms, /notices-page, /status, /manifest.webmanifest | public | pages/PWA |

## Added or changed in v0.7.0
| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | /api/health | public | `sandbox` is true only while the demo accounts are active |
| GET | /api/staff/home, /calendar, /notifications, /analytics | staff | role home, calendar, notification centre, figures with their data source |
| GET/POST | /api/staff/me, /me/clock, /me/profile | staff | own record, clock in/out |
| POST | /api/staff/employees | HR | optional `onboarding_id` creates the record from a completed joining form, once, after status Hired |
| GET | /api/staff/onboarding | HR | adds `stage`, `can_create_employee`, `employee_id` and job details |
| GET | /api/staff/employees/{id}/id-card | HR or self | own card only for employees |
| POST | /api/staff/exams/{id}/publish-results | HR | `{"published": false}` withdraws published results |
| POST | /api/staff/examiner-payments/approve | HR/Finance | copies and total are counted by the server |
| GET/POST | /api/staff/payroll/preview, /pay, /disbursement?format=csv | Finance/HR | preview, mark paid, generic bank/wallet file |
| GET/POST | /api/staff/devices, /devices/{id}/approve or /disable | HR | attendance devices and unmatched PINs |
| GET/POST | /iclock/cdata?SN= | approved device | ZKTeco ADMS style attendance push |
| GET | /api/v1/{jobs,employees,attendance,leaves,applications}?limit=&offset= | API key | read-only; the key needs that scope |

**Sign-in.** Tokens go in the `Authorization` header only; a token in the URL is refused. Private endpoints that
were open in v0.6.0 now need sign-in. `/api/employees/{id}/history` is no longer public.
**API keys.** Send `X-API-Key`. Each read is written to the audit log.
**Webhooks.** `X-TNHR-Signature` is an HMAC-SHA256 of the body using the webhook's secret.
**Errors.** `{"error": "message"}` with a 4xx status. Too many failed sign-ins return 429.

## Added in v0.8.0
| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | /api/staff/growth/people | staff | names for the pickers |
| GET/POST/DELETE | /api/staff/growth/goals, /kudos, /policies, /tasks, /skills, /jobs | staff, by role | goals, thanks, policies, checklists, skills, internal jobs |
| GET/POST | /api/staff/growth/feedback, /pulse | staff | results appear after 3 and 5 answers |
| GET/POST | /api/staff/growth/rotations | HR | shift rotations and who follows them |
| POST | /api/staff/growth/offline-punch | staff | send a clock-in kept on the phone; HR approves it |
| POST | /mcp | API key | Model Context Protocol, read-only, limited to the key's scopes |
| GET | /brand | Super Admin | opens the live style guide |

**Interview booking** returns 409 with `clashes` when the time is taken. Send `"allow_clash": true` to book anyway.
