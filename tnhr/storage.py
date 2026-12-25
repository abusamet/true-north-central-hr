"""SQLite schema, in-place migrations, demo seed and small query helpers."""
from __future__ import annotations
import json, os, secrets, sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from .core import hash_password, make_application_id, make_roll, valid_email
from .payroll import PAYROLL_SETTINGS

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("TNHR_DB", ROOT / "data.sqlite3"))

# ---------- storage ----------
def db() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, timeout=10); c.row_factory = sqlite3.Row
    c.execute("PRAGMA synchronous=NORMAL")
    return c

TABLES = {
 "users": "id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, pw TEXT, role TEXT, profile TEXT DEFAULT '{}'",
 "sessions": "token TEXT PRIMARY KEY, user_id INTEGER, created REAL",
 "companies": "id INTEGER PRIMARY KEY, name TEXT, code TEXT",
 "departments": "id INTEGER PRIMARY KEY, name TEXT, company TEXT",
 "jobs": "id INTEGER PRIMARY KEY, title TEXT, company TEXT, department TEXT, location TEXT, type TEXT, vacancy INTEGER, deadline TEXT, salary_min REAL, salary_max REAL, description TEXT, requirements TEXT, status TEXT DEFAULT 'Draft'",
 "applications": "id INTEGER PRIMARY KEY, app_id TEXT UNIQUE, job_id INTEGER, user_id INTEGER, status TEXT DEFAULT 'Applied', cv TEXT DEFAULT '{}', roll TEXT, exam_at TEXT, created TEXT",
 "exams": "id INTEGER PRIMARY KEY, title TEXT, job_id INTEGER, duration_min INTEGER, set_name TEXT, questions TEXT DEFAULT '[]', status TEXT DEFAULT 'Draft'",
 "attempts": "id INTEGER PRIMARY KEY, exam_id INTEGER, user_id INTEGER, answers TEXT DEFAULT '{}', mcq_score REAL, mcq_total REAL, written_marks REAL, tab_switches INTEGER DEFAULT 0, started REAL, submitted TEXT, status TEXT DEFAULT 'In Progress'",
 "notices": "id INTEGER PRIMARY KEY, title TEXT, body TEXT, audience TEXT DEFAULT 'All', created TEXT",
 "interviews": "id INTEGER PRIMARY KEY, application_id INTEGER, at TEXT, venue TEXT, panel TEXT, status TEXT DEFAULT 'Scheduled'",
 "offers": "id INTEGER PRIMARY KEY, application_id INTEGER, salary REAL, joining TEXT, body TEXT, created TEXT",
 "employees": "id INTEGER PRIMARY KEY, name TEXT, email TEXT, department TEXT, designation TEXT, company TEXT, basic REAL DEFAULT 0, allowances REAL DEFAULT 0, joined TEXT",
 "attendance": "id INTEGER PRIMARY KEY, employee_id INTEGER, day TEXT, check_in TEXT, check_out TEXT",
 "leaves": "id INTEGER PRIMARY KEY, employee_id INTEGER, kind TEXT, start TEXT, end TEXT, days INTEGER, reason TEXT, status TEXT DEFAULT 'Pending'",
 "audit": "id INTEGER PRIMARY KEY, actor TEXT, action TEXT, detail TEXT, created TEXT",
 "guest_sessions": "token TEXT PRIMARY KEY, application_id INTEGER, created REAL",
 "checkins": "id INTEGER PRIMARY KEY, application_id INTEGER UNIQUE, exam_id INTEGER, checked_at TEXT",
 "panelists": "id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT, passcode TEXT",
 "panel_sessions": "token TEXT PRIMARY KEY, panelist_id INTEGER, created REAL",
 "viva_sessions": "id INTEGER PRIMARY KEY, application_id INTEGER, panelist_id INTEGER, at TEXT, venue TEXT, status TEXT DEFAULT 'Scheduled', score REAL, remarks TEXT, submitted_at TEXT",
 "examiners": "id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT, passcode TEXT",
 "examiner_sessions": "token TEXT PRIMARY KEY, examiner_id INTEGER, created REAL",
 "examiner_marks": "id INTEGER PRIMARY KEY, attempt_id INTEGER, examiner_id INTEGER, marks REAL, remarks TEXT, created TEXT, UNIQUE(attempt_id, examiner_id)",
 "onboardings": "id INTEGER PRIMARY KEY, application_id INTEGER UNIQUE, token TEXT UNIQUE, status TEXT DEFAULT 'Invited', form TEXT DEFAULT '{}', submitted_at TEXT",
 "proctor_events": "id INTEGER PRIMARY KEY, attempt_id INTEGER, application_id INTEGER, exam_id INTEGER, kind TEXT, detail TEXT, away_seconds REAL DEFAULT 0, leave_count INTEGER DEFAULT 0, created TEXT",
 "exam_entry_sessions": "token TEXT PRIMARY KEY, checkin_id INTEGER, application_id INTEGER, exam_id INTEGER, attempt_id INTEGER, created REAL",
 "settings": "k TEXT PRIMARY KEY, v TEXT",
 "shifts": "id INTEGER PRIMARY KEY, name TEXT, start TEXT, end TEXT, grace_min INTEGER DEFAULT 15, weekly_off TEXT DEFAULT 'Friday'",
 "payroll_runs": "id INTEGER PRIMARY KEY, month TEXT UNIQUE, status TEXT DEFAULT 'Generated', total REAL DEFAULT 0, created TEXT, created_by TEXT",
 "payroll_items": "id INTEGER PRIMARY KEY, run_id INTEGER, employee_id INTEGER, basic REAL, allowances REAL, deductions REAL, net REAL, status TEXT DEFAULT 'Unpaid', UNIQUE(run_id,employee_id)",
 "attendance_corrections": "id INTEGER PRIMARY KEY, employee_id INTEGER, day TEXT, requested_in TEXT, requested_out TEXT, reason TEXT, status TEXT DEFAULT 'Pending', created TEXT, decided_by TEXT",
 "hr_records": "id INTEGER PRIMARY KEY, kind TEXT, employee_id INTEGER, title TEXT, data TEXT DEFAULT '{}', status TEXT DEFAULT 'Open', created TEXT, updated TEXT",
 "examiner_assignments": "id INTEGER PRIMARY KEY, attempt_id INTEGER, examiner_id INTEGER, status TEXT DEFAULT 'Assigned', created TEXT, UNIQUE(attempt_id,examiner_id)",
 "automation_jobs": "id INTEGER PRIMARY KEY, name TEXT UNIQUE, description TEXT, interval_min INTEGER DEFAULT 1440, enabled INTEGER DEFAULT 1, last_run REAL, last_status TEXT, last_detail TEXT",
 "automation_logs": "id INTEGER PRIMARY KEY, job TEXT, action TEXT, detail TEXT, created TEXT",
 "outbox": "id INTEGER PRIMARY KEY, channel TEXT, recipient TEXT, subject TEXT, body TEXT, status TEXT DEFAULT 'Queued', attempts INTEGER DEFAULT 0, created TEXT, sent_at TEXT",
 "automation_rules": "id INTEGER PRIMARY KEY, trigger_name TEXT, action TEXT, enabled INTEGER DEFAULT 1, created TEXT",
 "ai_chats": "id INTEGER PRIMARY KEY, user_id INTEGER, question TEXT, answer TEXT, intent TEXT, created TEXT",
 "month_packs": "id INTEGER PRIMARY KEY, month TEXT UNIQUE, data TEXT, created TEXT, created_by TEXT",
 "application_events": "id INTEGER PRIMARY KEY, application_id INTEGER, from_status TEXT, to_status TEXT, actor TEXT, reason TEXT, created TEXT",
 "loan_payments": "id INTEGER PRIMARY KEY, loan_id INTEGER, month TEXT, amount REAL, created TEXT, UNIQUE(loan_id, month)",
 "devices": "id INTEGER PRIMARY KEY, sn TEXT UNIQUE, name TEXT, company TEXT, status TEXT DEFAULT 'Pending', last_seen TEXT, last_ip TEXT, created TEXT",
 "punches": "id INTEGER PRIMARY KEY, sn TEXT, pin TEXT, at TEXT, state TEXT, employee_id INTEGER, created TEXT, UNIQUE(sn, pin, at)",
 "goals": "id INTEGER PRIMARY KEY, employee_id INTEGER, title TEXT, target REAL, current REAL DEFAULT 0, unit TEXT, due TEXT, note TEXT, status TEXT DEFAULT 'Open', created_by TEXT, created TEXT, updated TEXT, deleted_at TEXT",
 "kudos": "id INTEGER PRIMARY KEY, from_id INTEGER, to_id INTEGER, message TEXT, created TEXT, deleted_at TEXT",
 "feedback": "id INTEGER PRIMARY KEY, employee_id INTEGER, reviewer_id INTEGER, due TEXT, rating INTEGER, strengths TEXT, improve TEXT, status TEXT DEFAULT 'Asked', created TEXT, given TEXT",
 "pulse_surveys": "id INTEGER PRIMARY KEY, question TEXT, status TEXT DEFAULT 'Open', created_by TEXT, created TEXT",
 "pulse_voters": "survey_id INTEGER, employee_id INTEGER, PRIMARY KEY(survey_id, employee_id)",
 "pulse_answers": "id INTEGER PRIMARY KEY, survey_id INTEGER, score INTEGER, comment TEXT",
 "skills": "id INTEGER PRIMARY KEY, name TEXT COLLATE NOCASE UNIQUE, aliases TEXT",
 "employee_skills": "employee_id INTEGER, skill TEXT, level INTEGER, PRIMARY KEY(employee_id, skill)",
 "job_interest": "job_id INTEGER, employee_id INTEGER, note TEXT, created TEXT, PRIMARY KEY(job_id, employee_id)",
 "policies": "id INTEGER PRIMARY KEY, title TEXT, body TEXT, sha256 TEXT, created_by TEXT, created TEXT, deleted_at TEXT",
 "policy_acks": "policy_id INTEGER, employee_id INTEGER, sha256 TEXT, at TEXT, PRIMARY KEY(policy_id, employee_id)",
 "people_tasks": "id INTEGER PRIMARY KEY, employee_id INTEGER, phase TEXT, owner TEXT, title TEXT, created TEXT, done_at TEXT, done_by TEXT",
 "shift_rotations": "id INTEGER PRIMARY KEY, name TEXT, start_date TEXT, days_each INTEGER, shift_ids TEXT",
 "employee_transfers": "id INTEGER PRIMARY KEY, employee_id INTEGER, from_company TEXT, from_department TEXT, from_designation TEXT, to_company TEXT, to_department TEXT, to_designation TEXT, effective_date TEXT, reason TEXT, approver TEXT, created TEXT",
}
# columns added after v0.1.0 — migrated in place for existing databases
EXTRA_COLUMNS = {"users": {"status": "TEXT DEFAULT 'Active'", "requested_role": "TEXT", "department": "TEXT",
                          "username": "TEXT", "must_change_password": "INTEGER DEFAULT 0", "master_cv": "TEXT DEFAULT '{}'",
                          "mobile": "TEXT", "deleted_at": "TEXT", "notifications_seen": "TEXT"},
                 "attempts": {"remarks": "TEXT", "application_id": "INTEGER",
                              "state": "TEXT DEFAULT 'live'", "leave_count": "INTEGER DEFAULT 0",
                              "auto_reason": "TEXT"},
                 "exams": {"starts_at": "TEXT", "venue": "TEXT", "hall_pin": "TEXT",
                           "revised": "INTEGER DEFAULT 0", "company": "TEXT",
                           "selection_only": "INTEGER DEFAULT 1", "pass_marks": "REAL", "results_published": "INTEGER DEFAULT 0", "deleted_at": "TEXT"},
                 "onboardings": {"offer_decision": "TEXT", "offer_decided_at": "TEXT", "employee_id": "INTEGER"},
                 "applications": {"cv_snapshot": "TEXT", "cv_locked": "INTEGER DEFAULT 1", "deleted_at": "TEXT"},
                 "checkins": {"roll_id": "TEXT", "full_name": "TEXT", "email": "TEXT",
                              "declaration": "INTEGER DEFAULT 0", "hall_pin_verified": "INTEGER DEFAULT 0",
                              "state": "TEXT DEFAULT 'waiting'"},
                 "companies": {"category": "TEXT", "deleted_at": "TEXT"},
                 "automation_rules": {"deleted_at": "TEXT"},
                 "hr_records": {"deleted_at": "TEXT"},
                 "examiners": {"deleted_at": "TEXT"},
                 "outbox": {"last_error": "TEXT"},
                 "leaves": {"decided_by": "TEXT", "decided_at": "TEXT", "created": "TEXT"},
                 "payroll_items": {"lines": "TEXT", "warnings": "TEXT", "paid_at": "TEXT", "paid_by": "TEXT"},
                 "panelists": {"deleted_at": "TEXT"},
                 "departments": {"deleted_at": "TEXT"},
                 "jobs": {"deleted_at": "TEXT"},
                 "attendance_corrections": {"client_id": "TEXT"},
                 "employees": {"user_id":"INTEGER","rotation_id":"INTEGER","status":"TEXT DEFAULT 'Active'","phone":"TEXT","bank":"TEXT","emergency":"TEXT","deductions":"REAL DEFAULT 0","shift_id":"INTEGER","weekly_off":"TEXT DEFAULT 'Friday'","dob":"TEXT","probation_end":"TEXT","contract_end":"TEXT","deleted_at":"TEXT","bank_name":"TEXT","bank_account":"TEXT","bank_branch":"TEXT","bank_routing":"TEXT","wallet_provider":"TEXT","wallet_number":"TEXT","tax_category":"TEXT DEFAULT 'general'","device_pin":"TEXT"},
                 "attendance": {"status":"TEXT DEFAULT 'Present'","source":"TEXT DEFAULT 'manual'","late_min":"INTEGER DEFAULT 0","overtime_min":"INTEGER DEFAULT 0","early_leave_min":"INTEGER DEFAULT 0","flags":"TEXT","lat":"REAL","lng":"REAL","geofence_ok":"INTEGER"},
                 "notices": {"target_company":"TEXT","target_department":"TEXT","deleted_at":"TEXT"}}

DEFAULT_SETTINGS = {"shift_start":"09:00","shift_end":"18:00","grace_min":"15","weekly_off":"Friday",
 "exam_pass_percent":"40","selection_only":"1","office_lat":"23.8103","office_lng":"90.4125",
 "geofence_radius_m":"200","qr_secret":"tn-qr-demo-secret-change-me","absent_cutoff":"11:00",
 "auto_checkout_buffer_min":"60","leave_accrual_per_month":"1","geo_clock_in":"1",
 "examiner_rate_per_copy":"50","examiner_divergence_threshold":"20","device_allowed_ips":"","leave_accrual_extra":"0","leave_accrual_last":"",
 "notify_hr_email":"hr@truenorthdigital.tech","notify_finance_email":"finance@truenorthdigital.tech", **PAYROLL_SETTINGS}

# indexes for every column the app filters or joins on
INDEXES = {
 "ix_app_job": "applications(job_id)", "ix_app_user": "applications(user_id)", "ix_app_status": "applications(status)",
 "ix_app_roll": "applications(roll)", "ix_att_day": "attendance(day, employee_id)", "ix_att_emp": "attendance(employee_id, day)",
 "ix_attempt_app": "attempts(application_id, exam_id)", "ix_attempt_user": "attempts(user_id)",
 "ix_leave_emp": "leaves(employee_id, status)", "ix_leave_status": "leaves(status)", "ix_hr_kind": "hr_records(kind, status)",
 "ix_hr_emp": "hr_records(employee_id)", "ix_marks_attempt": "examiner_marks(attempt_id)", "ix_viva_app": "viva_sessions(application_id)",
 "ix_proctor": "proctor_events(attempt_id)", "ix_outbox": "outbox(status)", "ix_events_app": "application_events(application_id)",
 "ix_session_user": "sessions(user_id)", "ix_emp_user": "employees(user_id)", "ix_emp_pin": "employees(device_pin)",
 "ix_offer_app": "offers(application_id)", "ix_auto_log": "automation_logs(created)",
}
AUTOMATION_JOBS = [
 ("auto-absent","Mark absent for no check-in after cutoff",1440),
 ("auto-checkout","Auto checkout at shift end + buffer (flagged)",60),
 ("leave-accrual","Monthly leave balance accrual",43200),
 ("document-expiry-alerts","Document expiry alerts at 30/7/1 days",1440),
 ("birthday-anniversary","Birthday & work-anniversary notices",1440),
 ("exam-window-monitor","Exam window auto-open/close + result publish reminder",60),
 ("admit-card-auto-issue","Admit card auto-issue on shortlist",60),
 ("onboarding-token-auto-issue","Onboarding token auto-issue on offer accept",60),
 ("payroll-reminder","Payroll reminder + auto payslip generation on run",1440),
 ("late-summary","Attendance late summary to dept heads",1440),
 ("probation-alerts","Probation-end alerts",1440),
 ("contract-expiry-alerts","Contract expiry alerts",1440),
 ("month-end-pack","Generate month-end report pack on month close",1440),
]
def get_setting(c,k,default=None):
    r=c.execute("SELECT v FROM settings WHERE k=?",(k,)).fetchone()
    return r[0] if r else DEFAULT_SETTINGS.get(k,default)
def ensure_defaults(c):
    for k,v in DEFAULT_SETTINGS.items():
        c.execute("INSERT OR IGNORE INTO settings(k,v) VALUES(?,?)",(k,v))
    if c.execute("SELECT COUNT(*) FROM shifts").fetchone()[0]==0:
        c.execute("INSERT INTO shifts(name,start,end,grace_min,weekly_off) VALUES('General','09:00','18:00',15,'Friday')")
    for n,d,i in AUTOMATION_JOBS:
        c.execute("INSERT OR IGNORE INTO automation_jobs(name,description,interval_min) VALUES(?,?,?)",(n,d,i))
    for trig,act in [("application.shortlisted","issue_admit_card"),("offer.accepted","issue_onboarding_token"),
                     ("payroll.run_generated","generate_payslips"),("attendance.late","notify_dept_head")]:
        if not c.execute("SELECT 1 FROM automation_rules WHERE trigger_name=? AND action=?",(trig,act)).fetchone():
            c.execute("INSERT INTO automation_rules(trigger_name,action,created) VALUES(?,?,?)",(trig,act,datetime.now().isoformat(timespec="seconds")))
    c.commit()
def queue_outbox(c,channel,recipient,subject,body):
    cur=c.execute("INSERT INTO outbox(channel,recipient,subject,body,created) VALUES(?,?,?,?,?)",
                  (channel,recipient,subject,body,datetime.now().isoformat(timespec="seconds")))
    return cur.lastrowid
def auto_log(c,job,action,detail=""):
    c.execute("INSERT INTO automation_logs(job,action,detail,created) VALUES(?,?,?,?)",
              (job,action,detail,datetime.now().isoformat(timespec="seconds")))
def rule_enabled(c,trigger,action):
    r=c.execute("SELECT enabled FROM automation_rules WHERE trigger_name=? AND action=?",(trigger,action)).fetchone()
    return bool(r and r[0])

_READY: set[str] = set()

def ensure_db() -> None:
    """Create or migrate the database once per process (again only if the file disappears)."""
    key = str(DB_PATH)
    if key not in _READY or not DB_PATH.exists():
        init_db()

def init_db(seed: bool = True):
    c = db()
    c.execute("PRAGMA journal_mode=WAL")
    for t, cols in TABLES.items():
        c.execute(f"CREATE TABLE IF NOT EXISTS {t} ({cols})")
    for t, cols in EXTRA_COLUMNS.items():
        have = {r[1] for r in c.execute(f"PRAGMA table_info({t})")}
        for col, decl in cols.items():
            if col not in have:
                c.execute(f"ALTER TABLE {t} ADD COLUMN {col} {decl}")
    for name, target in INDEXES.items():
        c.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {target}")
    # per-installation QR secret: the old shipped default was public, so replace it
    if (c.execute("SELECT v FROM settings WHERE k='qr_secret'").fetchone() or ["tn-qr-demo-secret-change-me"])[0] == "tn-qr-demo-secret-change-me":
        c.execute("INSERT INTO settings(k,v) VALUES('qr_secret',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (secrets.token_hex(24),))
    c.commit(); ensure_defaults(c)
    if seed and c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        if os.environ.get("TNHR_DEMO", "1") == "0":
            try:
                first_admin(c)
            except SystemExit:
                c.close(); raise
        else:
            seed_data(c)
    c.close(); _READY.add(str(DB_PATH))

def first_admin(c):
    """A real installation starts empty, with one Super Admin named by the owner and none of the published demo passwords."""
    email, pw = os.environ.get("TNHR_ADMIN_EMAIL", "").strip().lower(), os.environ.get("TNHR_ADMIN_PASSWORD", "")
    if not valid_email(email) or len(pw) < 12:
        raise SystemExit("TNHR_DEMO=0 needs TNHR_ADMIN_EMAIL and TNHR_ADMIN_PASSWORD (12 characters or more) for the first start.")
    c.execute("INSERT INTO users(name,email,pw,role,profile,username,must_change_password) VALUES('Administrator',?,?,'Super Admin','{}',?,1)",
              (email, hash_password(pw), email.split("@")[0]))
    c.execute("INSERT INTO audit(actor,action,detail,created) VALUES('system','setup','First administrator created',?)", (datetime.now().isoformat(timespec="seconds"),))
    c.commit()

def seed_data(c):
    now = datetime.now().isoformat(timespec="seconds")
    users = [
        ("Abu Samet Ibna Haque", "admin@truenorthdigital.tech", "Admin@123", "Super Admin"),
        ("HR Manager (Demo)", "hr@truenorthdigital.tech", "Hr@12345", "HR"),
        ("Dept Head (Demo)", "head@truenorthdigital.tech", "Head@123", "Dept Head"),
        ("Demo Candidate", "candidate@example.com", "Candidate@123", "Candidate"),
    ]
    for n, e, p, r in users:
        c.execute("INSERT INTO users(name,email,pw,role,profile,username) VALUES(?,?,?,?,?,?)",
                  (n, e, hash_password(p), r, json.dumps({"phone": "01700000000", "skills": "Communication, Excel"}),
                   e.split("@")[0]))
    for n, code, cat in [("True North Digital", "TND", "Digital Agency"), ("True North Media", "TNM", "Media & Content"),
                         ("NorthPay", "NP", "Fintech & Operations")]:
        c.execute("INSERT INTO companies(name,code,category) VALUES(?,?,?)", (n, code, cat))
    for n, co in [("Human Resources", "True North Digital"), ("Marketing", "True North Digital"),
                  ("Technology", "True North Digital"), ("Sales", "True North Media"), ("Operations", "NorthPay"),
                  ("Administration", "True North Digital"), ("Central Security", "True North Digital"),
                  ("PR & IT Operations", "True North Digital"), ("Group Branding", "True North Media"),
                  ("Central IT & Digital Infrastructure", "True North Digital")]:
        c.execute("INSERT INTO departments(name,company) VALUES(?,?)", (n, co))
    deadline = (date.today() + timedelta(days=21)).isoformat()
    jobs = [
        ("HR Executive", "True North Digital", "Human Resources", "Dhaka", "Full-time", 2, 35000, 50000,
         "Run recruitment, onboarding and employee records for a growing digital agency.",
         "BBA in HRM or related; 1-2 years experience; strong Bangla & English communication."),
        ("Digital Marketing Executive", "True North Digital", "Marketing", "Dhaka", "Full-time", 3, 30000, 45000,
         "Plan and run Facebook/Google campaigns for client brands.", "Meta Ads, analytics, copywriting."),
        ("Frontend Developer", "True North Digital", "Technology", "Remote", "Full-time", 1, 50000, 80000,
         "Build fast, beautiful web experiences.", "HTML/CSS/JS, React basics, Git."),
        ("Sales Executive", "True North Media", "Sales", "Chattogram", "Full-time", 4, None, None,
         "Grow B2B client relationships in the Chattogram region.", "Field sales experience preferred."),
        ("Operations Intern", "NorthPay", "Operations", "Dhaka", "Internship", 2, 10000, 15000,
         "Support merchant onboarding operations.", "Final-year student or fresh graduate."),
    ]
    for t, co, d, loc, ty, v, smin, smax, desc, req in jobs:
        c.execute("INSERT INTO jobs(title,company,department,location,type,vacancy,deadline,salary_min,salary_max,description,requirements,status)"
                  " VALUES(?,?,?,?,?,?,?,?,?,?,?,'Published')", (t, co, d, loc, ty, v, deadline, smin, smax, desc, req))
    qs = [
        {"type": "mcq", "q": "Which document is issued after shortlisting for an exam?", "options": ["Offer letter", "Admit card", "Payslip", "Joining letter"], "answer": "Admit card", "marks": 5},
        {"type": "mcq", "q": "What does KPI stand for?", "options": ["Key Performance Indicator", "Known Process Index", "Key Personnel Info", "KPI is not an acronym"], "answer": "Key Performance Indicator", "marks": 5},
        {"type": "mcq", "q": "Best first step when a candidate misses an interview?", "options": ["Reject silently", "Contact and reschedule once", "Publish their name", "Ignore"], "answer": "Contact and reschedule once", "marks": 5},
        {"type": "written", "q": "Write a short paragraph: how would you improve candidate experience at True North Digital?", "marks": 10},
    ]
    # exam windows: upcoming (waiting room), live, and a closed/revised one.
    # Hall PINs are HR-issued per exam and stored hashed; demo PIN is in the README (sandbox only).
    c.execute("INSERT INTO exams(title,job_id,duration_min,set_name,questions,status,starts_at,venue,hall_pin,revised,company)"
              " VALUES(?,?,?,?,?,'Published',?,?,?,?,?)",
              ("HR Executive — Recruitment Examination", 1, 60, "Set-A", json.dumps(qs),
               (datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes"),
               "True North Online Assessment Portal", hash_password("TN-HALL-2026"), 0, "True North Digital"))
    c.execute("INSERT INTO exams(title,job_id,duration_min,set_name,questions,status,starts_at,venue,hall_pin,revised,company)"
              " VALUES(?,?,?,?,?,'Published',?,?,?,?,?)",
              ("Digital Marketing Executive — Recruitment Examination", 2, 60, "Set-B", json.dumps(qs),
               (datetime.now() - timedelta(minutes=10)).isoformat(timespec="minutes"),
               "True North Online Assessment Portal", hash_password("TN-HALL-2026"), 0, "True North Digital"))
    c.execute("INSERT INTO exams(title,job_id,duration_min,set_name,questions,status,starts_at,venue,hall_pin,revised,company)"
              " VALUES(?,?,?,?,?,'Published',?,?,?,?,?)",
              ("Sales Executive — Recruitment Examination", 4, 30, "Set-A", json.dumps(qs[:3]),
               (datetime.now() - timedelta(days=3)).isoformat(timespec="minutes"),
               "True North Corporate Exam Hall, Dhaka", hash_password("TN-HALL-2026"), 1, "True North Media"))
    cand = c.execute("SELECT id FROM users WHERE email='candidate@example.com'").fetchone()[0]
    cv = {"name": "Demo Candidate", "phone": "01700000000", "email": "candidate@example.com",
          "address": "Dhaka", "education": "BBA, Example University", "cgpa": "3.50", "passing_year": "2024",
          "experience": "1 year, Example Ltd", "current_company": "Example Ltd", "designation": "Executive",
          "training": "HR Analytics (online)", "skills": "Communication, Excel",
          "linkedin": "https://linkedin.example/demo", "expected_salary": 40000, "joining": "Immediate",
          "career_objective": "Grow into a central HR specialist."}
    c.execute("UPDATE users SET master_cv=? WHERE id=?", (json.dumps(cv), cand))
    c.execute("INSERT INTO applications(app_id,job_id,user_id,status,cv,cv_snapshot,cv_locked,roll,exam_at,created)"
              " VALUES(?,?,?,?,?,?,?,?,?,?)",
              (make_application_id(1), 1, cand, "Exam", json.dumps(cv), json.dumps(cv), 1, make_roll(1),
               (datetime.now() + timedelta(hours=2)).isoformat(timespec="minutes"), now))
    c.execute("INSERT INTO applications(app_id,job_id,user_id,status,cv,cv_snapshot,cv_locked,roll,exam_at,created)"
              " VALUES(?,?,?,?,?,?,?,?,?,?)",
              (make_application_id(2), 2, cand, "Exam", json.dumps(cv), json.dumps(cv), 1, make_roll(2),
               (datetime.now() - timedelta(minutes=10)).isoformat(timespec="minutes"), now))
    c.execute("INSERT INTO notices(title,body,audience,created) VALUES(?,?,?,?)",
              ("Welcome to True North Central HR", "All recruitment for True North companies now runs through this portal. Check your dashboard for admit cards and notices.", "All", now))
    emps = [("Demo Employee One", "emp1@example.com", "Marketing", "Executive", "True North Digital", 40000, 8000),
            ("Demo Employee Two", "emp2@example.com", "Technology", "Developer", "True North Digital", 65000, 12000),
            ("Demo Employee Three", "emp3@example.com", "Human Resources", "HR Executive", "True North Digital", 45000, 9000)]
    for n, e, d, des, co, b, a in emps:
        c.execute("INSERT INTO employees(name,email,department,designation,company,basic,allowances,joined) VALUES(?,?,?,?,?,?,?,?)",
                  (n, e, d, des, co, b, a, "2026-01-01"))
    # fictional guest-portal demo identities (sandbox only, see README)
    c.execute("INSERT INTO panelists(code,name,passcode) VALUES(?,?,?)",
              ("PANEL-001", "Demo Viva Panelist", hash_password("Panel@123")))
    c.execute("INSERT INTO examiners(code,name,passcode) VALUES(?,?,?)",
              ("EXAMINER-001", "Demo External Examiner", hash_password("Examiner@123")))
    app_row = c.execute("SELECT id FROM applications WHERE app_id=?", (make_application_id(1),)).fetchone()
    panel = c.execute("SELECT id FROM panelists WHERE code='PANEL-001'").fetchone()
    if app_row and panel:
        c.execute("INSERT INTO viva_sessions(application_id,panelist_id,at,venue) VALUES(?,?,?,?)",
                  (app_row[0], panel[0], (datetime.now() + timedelta(days=5)).isoformat(timespec="minutes"),
                   "True North Digital Office, Dhaka"))

    for n,e,pw,r,dept in [("Finance (Demo)","finance@truenorthdigital.tech","Finance@123","Finance",""),
                          ("HR Admin (Demo)","hradmin@truenorthdigital.tech","HrAdmin@123","HR Admin","Human Resources"),
                          ("Demo Employee One","employee@truenorthdigital.tech","Employee@123","Employee","Marketing")]:
        c.execute("INSERT OR IGNORE INTO users(name,email,pw,role,profile,username,department) VALUES(?,?,?,?,?,?,?)",
                  (n,e,hash_password(pw),r,"{}",e.split("@")[0],dept))
    c.execute("UPDATE users SET department='Marketing' WHERE email='head@truenorthdigital.tech'")
    eu=c.execute("SELECT id FROM users WHERE email='employee@truenorthdigital.tech'").fetchone()
    if eu: c.execute("UPDATE employees SET user_id=?,dob='1998-12-20',probation_end=?,contract_end=? WHERE email='emp1@example.com'",
                     (eu[0],(date.today()+timedelta(days=20)).isoformat(),(date.today()+timedelta(days=25)).isoformat()))
    c.execute("UPDATE employees SET dob='1995-06-15' WHERE email='emp2@example.com'")
    for title,day in [("Weekly Holiday (Friday)","2026-12-25"),("Victory Day","2026-12-16"),("New Year","2027-01-01")]:
        c.execute("INSERT INTO hr_records(kind,title,data,status,created) VALUES('holiday',?,?,'Open',?)",
                  (title,json.dumps({"date":day}),now))
    c.execute("INSERT INTO audit(actor,action,detail,created) VALUES('system','seed','Demo data seeded',?)", (now,))
    c.commit()

def rows(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args).fetchall()]
def one(c, sql, args=()):
    r=c.execute(sql,args).fetchone(); return dict(r) if r else None

def audit(c, actor, action, detail=""):
    c.execute("INSERT INTO audit(actor,action,detail,created) VALUES(?,?,?,?)",
              (actor, action, detail, datetime.now().isoformat(timespec="seconds")))
