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
