#!/usr/bin/env python3
# Copyright (c) 2026 Abu Samet Ibna Haque. All rights reserved.
"""True North Central HR — original central HR & career portal (sandbox).

Zero-install Python 3.11+ stdlib full-stack: http.server + SQLite.
Run: python3 app.py  ->  http://127.0.0.1:8801
"""
from __future__ import annotations
import csv, hashlib, hmac, io, json, os, re, secrets, sqlite3, time
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("TNHR_DB", ROOT / "data.sqlite3"))
PORT = int(os.environ.get("TNHR_PORT", "8801"))
PIPELINE = ["Applied", "Screening", "Shortlisted", "Exam", "Interview", "Offer", "Hired", "Rejected"]
ROLES = ["Super Admin", "HR Admin", "HR", "Dept Head", "Finance", "Employee", "Candidate"]
STAFF_ROLES = ["Super Admin", "HR Admin", "Dept Head", "Finance", "Employee"]
PORTALS = [
    {"key": "career", "name": "Career Portal", "tagline": "Discover open roles across True North companies and apply in minutes.", "view": "jobs"},
    {"key": "guest", "name": "Guest Dashboard", "tagline": "No password needed — track your application with your Application Code and mobile number.", "view": "guest"},
    {"key": "checkin", "name": "Exam Check-In", "tagline": "Check in for your written test and see your result status afterwards.", "view": "checkin"},
    {"key": "viva", "name": "Viva Guest Panel", "tagline": "Invited panelists sign in to see assigned viva sessions and submit scores.", "view": "viva"},
    {"key": "examiner", "name": "External Examiner", "tagline": "Blind marking queue — scripts are scored without candidate identity.", "view": "examiner"},
    {"key": "joining", "name": "Joining & Onboarding", "tagline": "View your appointment letter and complete digital self-onboarding.", "view": "joining"},
]
COMPANY_CATEGORIES = [
    {"category": "Digital Agency", "blurb": "Marketing, creative and client growth teams."},
    {"category": "Media & Content", "blurb": "Publishing, production and audience teams."},
    {"category": "Fintech & Operations", "blurb": "Payments, merchant success and operations teams."},
    {"category": "Technology", "blurb": "Product, engineering and platform teams."},
]
LIFECYCLE_PILLARS = [
    {"name": "Attract", "blurb": "Clear roles, honest requirements, one application door."},
    {"name": "Assess", "blurb": "Structured exams and blind marking for fair shortlisting."},
    {"name": "Select", "blurb": "Panel viva with scored, recorded decisions."},
    {"name": "Onboard", "blurb": "Digital joining paperwork before day one."},
    {"name": "Grow", "blurb": "Leave, attendance and development in one record."},
    {"name": "Reward", "blurb": "Transparent payroll summaries and payslips."},
]

# ---------- pure helpers (unit-tested) ----------
def hash_password(pw: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 120_000)
    return f"{salt}${dk.hex()}"

def verify_password(pw: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
        return hmac.compare_digest(hash_password(pw, salt), stored)
    except Exception:
        return False

def valid_email(e: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", e or ""))

def next_status(cur: str) -> str | None:
    if cur in ("Hired", "Rejected"):
        return None
    i = PIPELINE.index(cur)
    return PIPELINE[i + 1] if i + 1 < len(PIPELINE) - 1 else "Hired"

def can_transition(cur: str, nxt: str) -> bool:
    if nxt not in PIPELINE or cur not in PIPELINE:
        return False
    if nxt == "Rejected":
        return cur not in ("Hired", "Rejected")
    return PIPELINE.index(nxt) > PIPELINE.index(cur) and cur != "Rejected"

def score_mcq(questions: list, answers: dict) -> tuple[float, float]:
    got = total = 0.0
    for i, q in enumerate(questions):
        if q.get("type", "mcq") != "mcq":
            continue
        total += float(q.get("marks", 1))
        if str(answers.get(str(i), "")) == str(q.get("answer", "")):
            got += float(q.get("marks", 1))
    return got, total

def exam_expired(started_at: float, duration_min: int, now: float | None = None) -> bool:
    return (now or time.time()) >= started_at + duration_min * 60

def leave_days(start: str, end: str) -> int:
    d1, d2 = date.fromisoformat(start), date.fromisoformat(end)
    if d2 < d1:
        raise ValueError("end before start")
    return (d2 - d1).days + 1

def payroll_calc(basic: float, allowances: float = 0, deductions: float = 0,
                 absent_days: int = 0, month_days: int = 30) -> dict:
    per_day = basic / month_days if month_days else 0
    absence = round(per_day * absent_days, 2)
    gross = round(basic + allowances, 2)
    net = round(gross - deductions - absence, 2)
    return {"basic": basic, "allowances": allowances, "gross": gross,
            "deductions": deductions, "absence_deduction": absence, "net": net}

def make_application_id(seq: int, year: int | None = None) -> str:
    return f"TN-{year or date.today().year}-{seq:04d}"

def make_roll(seq: int) -> str:
    return f"TN-EXAM-{seq:04d}"

def filter_jobs(jobs: list, q="", dept="", loc="", typ="") -> list:
    out = []
    for j in jobs:
        if j.get("status") != "Published":
            continue
        hay = f"{j['title']} {j['department']} {j['location']} {j.get('description','')}".lower()
        if q and q.lower() not in hay: continue
        if dept and j["department"] != dept: continue
        if loc and j["location"] != loc: continue
        if typ and j["type"] != typ: continue
        out.append(j)
    return out

def normalize_mobile(m: str) -> str:
    d = re.sub(r"\D", "", m or "")
    if d.startswith("880"): d = d[3:]
    if d and not d.startswith("0"): d = "0" + d
    return d

# Profile strength: category -> (max points, [(field aliases, points, boost prompt)])
STRENGTH_RULES = {
    "Personal": (20, [(("name", "full_name"), 6, "Add your full name as on your NID/passport"),
                      (("phone", "mobile"), 6, "Add a mobile number HR can reach you on"),
                      (("email",), 4, "Add your email address"),
                      (("address", "district", "location"), 4, "Add your current address or district")]),
    "Education": (20, [(("education", "degree"), 10, "Add your highest degree and institution"),
                       (("result", "cgpa", "gpa"), 5, "Add your CGPA/result"),
                       (("passing_year", "graduation_year"), 5, "Add your passing year")]),
    "Work": (20, [(("experience", "work_experience"), 10, "Describe your work experience"),
                  (("current_company", "employer"), 5, "Add your current/most recent employer"),
                  (("designation", "current_role"), 5, "Add your current designation")]),
    "Training": (15, [(("training", "certifications", "courses"), 9, "Add training or certifications"),
                      (("skills",), 6, "List your key skills")]),
    "Social": (10, [(("linkedin",), 5, "Add your LinkedIn profile link"),
                    (("portfolio", "github", "website", "facebook"), 5, "Add a portfolio or social profile link")]),
    "Career": (15, [(("expected_salary",), 5, "Add your expected salary"),
                    (("joining", "availability", "notice_period"), 5, "Add your joining availability / notice period"),
                    (("career_objective", "objective", "summary"), 5, "Add a short career objective")]),
}

def profile_strength(profile: dict) -> dict:
    """Application Profile Strength /100. Guidance only — never blocks applying."""
    p = {str(k).lower(): v for k, v in (profile or {}).items()}
    categories, boosts, total = {}, [], 0
    for cat, (mx, rules) in STRENGTH_RULES.items():
        got = 0
        for aliases, pts, boost in rules:
            if any(str(p.get(a, "")).strip() not in ("", "None", "0") for a in aliases):
                got += pts
            else:
                boosts.append({"category": cat, "points": pts, "prompt": boost})
        categories[cat] = {"score": got, "max": mx}
        total += got
    boosts.sort(key=lambda b: -b["points"])
    label = "Excellent" if total >= 85 else "Strong" if total >= 65 else "Growing" if total >= 40 else "Getting started"
    return {"score": total, "max": 100, "label": label, "categories": categories,
            "boosts": boosts, "blocks_applying": False}

def appointment_letter(name, job, company, salary, joining):
    return (f"{company.upper()}\nAppointment Letter\n\nDear {name},\n\n"
            f"Welcome aboard. You are appointed as {job} at {company}.\n"
            f"Monthly salary: BDT {salary:,.0f}\nJoining date: {joining or 'To be confirmed'}\n\n"
            "Please complete your digital self-onboarding (bank details, emergency contact and "
            "document checklist) before your joining date and bring originals for verification.\n\n"
            "This is a sandbox-generated demo letter.\n\nWarm regards,\nCentral HR\nTrue North Digital")

def onboarding_complete(form: dict) -> tuple[bool, list]:
    missing = []
    for f in ("bank_name", "bank_account", "emergency_name", "emergency_phone"):
        if not str((form or {}).get(f, "")).strip(): missing.append(f)
    docs = (form or {}).get("documents", {})
    for d in ("nid", "photo", "education_certificate"):
        if not docs.get(d): missing.append("document:" + d)
    return (not missing), missing

def to_csv(rows: list[dict], fields: list[str]) -> str:
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for r in rows: w.writerow(r)
    return buf.getvalue()

# ---------- storage ----------
def db() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row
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
}
# columns added after v0.1.0 — migrated in place for existing databases
EXTRA_COLUMNS = {"users": {"status": "TEXT DEFAULT 'Active'", "requested_role": "TEXT", "department": "TEXT"},
                 "attempts": {"remarks": "TEXT"},
                 "companies": {"category": "TEXT"}}

def init_db(seed: bool = True):
    c = db()
    for t, cols in TABLES.items():
        c.execute(f"CREATE TABLE IF NOT EXISTS {t} ({cols})")
    for t, cols in EXTRA_COLUMNS.items():
        have = {r[1] for r in c.execute(f"PRAGMA table_info({t})")}
        for col, decl in cols.items():
            if col not in have:
                c.execute(f"ALTER TABLE {t} ADD COLUMN {col} {decl}")
    c.commit()
    if seed and c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        seed_data(c)
    c.close()

def seed_data(c):
    now = datetime.now().isoformat(timespec="seconds")
    users = [
        ("Abu Samet Ibna Haque", "admin@truenorthdigital.tech", "Admin@123", "Super Admin"),
        ("HR Manager (Demo)", "hr@truenorthdigital.tech", "Hr@12345", "HR"),
        ("Dept Head (Demo)", "head@truenorthdigital.tech", "Head@123", "Dept Head"),
        ("Demo Candidate", "candidate@example.com", "Candidate@123", "Candidate"),
    ]
    for n, e, p, r in users:
        c.execute("INSERT INTO users(name,email,pw,role,profile) VALUES(?,?,?,?,?)",
                  (n, e, hash_password(p), r, json.dumps({"phone": "01700000000", "skills": "Communication, Excel"})))
    for n, code, cat in [("True North Digital", "TND", "Digital Agency"), ("True North Media", "TNM", "Media & Content"),
                         ("NorthPay", "NP", "Fintech & Operations")]:
        c.execute("INSERT INTO companies(name,code,category) VALUES(?,?,?)", (n, code, cat))
    for n, co in [("Human Resources", "True North Digital"), ("Marketing", "True North Digital"),
                  ("Technology", "True North Digital"), ("Sales", "True North Media"), ("Operations", "NorthPay")]:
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
    c.execute("INSERT INTO exams(title,job_id,duration_min,set_name,questions,status) VALUES(?,?,?,?,?,'Published')",
              ("HR Executive — Written + MCQ", 1, 30, "Set-A", json.dumps(qs)))
    cand = c.execute("SELECT id FROM users WHERE email='candidate@example.com'").fetchone()[0]
    cv = {"name": "Demo Candidate", "phone": "01700000000", "email": "candidate@example.com",
          "address": "Dhaka", "education": "BBA, Example University", "cgpa": "3.50", "passing_year": "2024",
          "experience": "1 year, Example Ltd", "current_company": "Example Ltd", "designation": "Executive",
          "training": "HR Analytics (online)", "skills": "Communication, Excel",
          "linkedin": "https://linkedin.example/demo", "expected_salary": 40000, "joining": "Immediate",
          "career_objective": "Grow into a central HR specialist."}
    c.execute("INSERT INTO applications(app_id,job_id,user_id,status,cv,roll,exam_at,created) VALUES(?,?,?,?,?,?,?,?)",
              (make_application_id(1), 1, cand, "Exam", json.dumps(cv), make_roll(1),
               (datetime.now() + timedelta(days=3)).isoformat(timespec="minutes"), now))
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
    c.execute("INSERT INTO audit(actor,action,detail,created) VALUES('system','seed','Demo data seeded',?)", (now,))
    c.commit()

def rows(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args).fetchall()]

def audit(c, actor, action, detail=""):
    c.execute("INSERT INTO audit(actor,action,detail,created) VALUES(?,?,?,?)",
              (actor, action, detail, datetime.now().isoformat(timespec="seconds")))

def find_application_by_code_mobile(c, code, mobile):
    """Guest identity = Application Code + the mobile on the application/profile."""
    r = c.execute("SELECT a.*, j.title job_title, j.company, j.department, u.name candidate, u.email, u.profile"
                  " FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id"
                  " WHERE UPPER(a.app_id)=UPPER(?)", ((code or "").strip(),)).fetchone()
    if not r: return None
    a = dict(r); cv = json.loads(a.get("cv") or "{}"); prof = json.loads(a.get("profile") or "{}")
    known = {normalize_mobile(cv.get("phone", "")), normalize_mobile(prof.get("phone", ""))}
    return a if normalize_mobile(mobile) and normalize_mobile(mobile) in known else None

def guest_payload(c, a):
    cv = json.loads(a.get("cv") or "{}")
    chk = c.execute("SELECT * FROM checkins WHERE application_id=?", (a["id"],)).fetchone()
    return {"app_id": a["app_id"], "candidate": a["candidate"], "job_title": a["job_title"],
            "company": a["company"], "department": a["department"], "status": a["status"],
            "roll": a.get("roll"), "exam_at": a.get("exam_at"), "created": a.get("created"),
            "pipeline": PIPELINE, "profile_strength": profile_strength({**cv, "email": a["email"]}),
            "checkin": dict(chk) if chk else None,
            "notices": rows(c, "SELECT * FROM notices ORDER BY id DESC LIMIT 10")}

def written_status(c, a):
    out = []
    for t in rows(c, "SELECT t.*, e.title exam FROM attempts t JOIN exams e ON e.id=t.exam_id"
                     " WHERE t.user_id=? ORDER BY t.id DESC", (a["user_id"],)):
        marks, remarks = t.get("written_marks"), t.get("remarks")
        if marks is None:
            em = c.execute("SELECT marks, remarks FROM examiner_marks WHERE attempt_id=? ORDER BY id DESC",
                           (t["id"],)).fetchone()
            if em: marks, remarks = em["marks"], em["remarks"]
        out.append({"exam": t["exam"], "status": "Evaluated" if marks is not None else
                    ("Submitted — awaiting evaluation" if t["status"] == "Submitted" else t["status"]),
                    "mcq_score": t.get("mcq_score"), "mcq_total": t.get("mcq_total"),
                    "written_marks": marks, "remarks": remarks, "submitted": t.get("submitted")})
    return out

def public_user(u):
    return {"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"],
            "profile": json.loads(u.get("profile") or "{}")}

# ---------- HTTP API ----------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def send_text(self, text, ctype="text/html; charset=utf-8", code=200):
        body = text.encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def body_json(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) if n else b"{}"
        try: return json.loads(raw or b"{}")
        except Exception: return {}
    def current_user(self, c):
        tok = (self.headers.get("Authorization", "").replace("Bearer ", "") or
               parse_qs(urlparse(self.path).query).get("token", [""])[0])
        if not tok: return None
        r = c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?", (tok,)).fetchone()
        return dict(r) if r else None
    def require(self, c, roles=None):
        u = self.current_user(c)
        if not u: self.send_json({"error": "Login required"}, 401); return None
        if roles and u["role"] not in roles:
            self.send_json({"error": "Forbidden for role " + u["role"]}, 403); return None
        return u

    def do_GET(self): self.route("GET")
    def do_POST(self): self.route("POST")
    def do_PUT(self): self.route("PUT")
    def do_DELETE(self): self.route("DELETE")

    def route(self, method):
        init_db()
        parsed = urlparse(self.path); path = parsed.path.rstrip("/") or "/"
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        c = db()
        try:
            self.dispatch(method, path, qs, c)
        except Exception as e:
            self.send_json({"error": str(e)}, 400)
        finally:
            c.close()

    def dispatch(self, method, path, qs, c):
        data = self.body_json() if method in ("POST", "PUT") else {}
        HR = ["Super Admin", "HR Admin", "HR", "Dept Head"]
        # static / health
        if path == "/" and method == "GET":
            return self.send_text((ROOT / "static" / "index.html").read_text())
        if path == "/api/health":
            return self.send_json({"status": "ok", "app": "True North Central HR", "sandbox": True})
        # auth
        if path == "/api/auth/register" and method == "POST":
            if not valid_email(data.get("email", "")) or len(data.get("password", "")) < 8 or not data.get("name"):
                return self.send_json({"error": "Name, valid email and 8+ char password required"}, 400)
            try:
                cur = c.execute("INSERT INTO users(name,email,pw,role,profile) VALUES(?,?,?,'Candidate',?)",
                                (data["name"], data["email"].lower(), hash_password(data["password"]),
                                 json.dumps(data.get("profile", {}))))
                c.commit()
            except sqlite3.IntegrityError:
                return self.send_json({"error": "Email already registered"}, 409)
            return self._login(c, cur.lastrowid)
        if path == "/api/auth/login" and method == "POST":
            r = c.execute("SELECT * FROM users WHERE email=?", (data.get("email", "").lower(),)).fetchone()
            if not r or not verify_password(data.get("password", ""), r["pw"]):
                return self.send_json({"error": "Invalid email or password"}, 401)
            if (r["status"] or "Active") != "Active":
                return self.send_json({"error": "Account awaiting Super Admin activation"}, 403)
            return self._login(c, r["id"])
        if path == "/api/auth/me":
            u = self.require(c)
            if u: return self.send_json(public_user(u))
            return
        if path == "/api/auth/profile" and method == "PUT":
            u = self.require(c)
            if not u: return
            prof = {**json.loads(u["profile"] or "{}"), **data.get("profile", {})}
            c.execute("UPDATE users SET name=?, profile=? WHERE id=?",
                      (data.get("name", u["name"]), json.dumps(prof), u["id"])); c.commit()
            return self.send_json({"ok": True})
        # public jobs
        if path == "/api/jobs" and method == "GET":
            jobs = rows(c, "SELECT * FROM jobs ORDER BY id DESC")
            if qs.get("all") == "1":
                u = self.require(c, HR)
                if not u: return
                return self.send_json(jobs)
            return self.send_json(filter_jobs(jobs, qs.get("q", ""), qs.get("department", ""),
                                              qs.get("location", ""), qs.get("type", "")))
        m = re.match(r"^/api/jobs/(\d+)$", path)
        if m and method == "GET":
            r = c.execute("SELECT * FROM jobs WHERE id=?", (m.group(1),)).fetchone()
            return self.send_json(dict(r) if r else {"error": "Not found"}, 200 if r else 404)
        if path == "/api/jobs" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            cur = c.execute("INSERT INTO jobs(title,company,department,location,type,vacancy,deadline,salary_min,salary_max,description,requirements,status)"
                            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                            (data["title"], data.get("company", "True North Digital"), data.get("department", ""),
                             data.get("location", "Dhaka"), data.get("type", "Full-time"), int(data.get("vacancy", 1)),
                             data.get("deadline", ""), data.get("salary_min"), data.get("salary_max"),
                             data.get("description", ""), data.get("requirements", ""), data.get("status", "Draft")))
            audit(c, u["email"], "job.create", data["title"]); c.commit()
            return self.send_json({"id": cur.lastrowid})
        if m and method in ("PUT", "DELETE"):
            u = self.require(c, HR)
            if not u: return
            if method == "DELETE":
                c.execute("DELETE FROM jobs WHERE id=?", (m.group(1),))
            else:
                for k in ["title","company","department","location","type","vacancy","deadline","salary_min","salary_max","description","requirements","status"]:
                    if k in data:
                        c.execute(f"UPDATE jobs SET {k}=? WHERE id=?", (data[k], m.group(1)))
            audit(c, u["email"], "job." + method.lower(), m.group(1)); c.commit()
            return self.send_json({"ok": True})
        # applications
        if path == "/api/apply" and method == "POST":
            u = self.require(c)
            if not u: return
            job = c.execute("SELECT * FROM jobs WHERE id=? AND status='Published'", (data.get("job_id"),)).fetchone()
            if not job: return self.send_json({"error": "Job not open"}, 404)
            if c.execute("SELECT id FROM applications WHERE job_id=? AND user_id=?", (job["id"], u["id"])).fetchone():
                return self.send_json({"error": "Already applied to this job"}, 409)
            seq = c.execute("SELECT COUNT(*) FROM applications").fetchone()[0] + 1
            app_id = make_application_id(seq)
            c.execute("INSERT INTO applications(app_id,job_id,user_id,status,cv,created) VALUES(?,?,?,'Applied',?,?)",
                      (app_id, job["id"], u["id"], json.dumps(data.get("cv", {})),
                       datetime.now().isoformat(timespec="seconds")))
            audit(c, u["email"], "application.create", app_id); c.commit()
            # strength is guidance only — a low score never blocks applying
            return self.send_json({"app_id": app_id, "status": "Applied",
                                   "profile_strength": profile_strength(data.get("cv", {}))})
        if path == "/api/my/applications":
            u = self.require(c)
            if not u: return
            return self.send_json(rows(c, "SELECT a.*, j.title job_title, j.company, j.department FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.user_id=? ORDER BY a.id DESC", (u["id"],)))
        if path == "/api/admin/applications":
            u = self.require(c, HR)
            if not u: return
            apps = rows(c, "SELECT a.*, j.title job_title, u.name candidate, u.email FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id ORDER BY a.id DESC")
            if qs.get("status"): apps = [a for a in apps if a["status"] == qs["status"]]
            if qs.get("q"):
                q = qs["q"].lower()
                apps = [a for a in apps if q in f"{a['candidate']} {a['email']} {a['app_id']} {a['job_title']}".lower()]
            return self.send_json(apps)
        if path == "/api/admin/applications/status" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            ids = data.get("ids", []); nxt = data.get("status", "")
            changed = 0
            for aid in ids:
                r = c.execute("SELECT status FROM applications WHERE id=?", (aid,)).fetchone()
                if r and can_transition(r["status"], nxt):
                    extra = ""
                    if nxt == "Exam":
                        roll = make_roll(aid)
                        exam_at = data.get("exam_at") or (datetime.now() + timedelta(days=3)).isoformat(timespec="minutes")
                        c.execute("UPDATE applications SET status=?, roll=?, exam_at=? WHERE id=?", (nxt, roll, exam_at, aid))
                    else:
                        c.execute("UPDATE applications SET status=? WHERE id=?", (nxt, aid))
                    changed += 1
            audit(c, u["email"], "application.bulk_status", f"{nxt} x{changed}"); c.commit()
            return self.send_json({"changed": changed})
        if path == "/api/admin/export.csv":
            u = self.require(c, HR)
            if not u: return
            apps = rows(c, "SELECT a.app_id, u.name candidate, u.email, j.title job, a.status, a.roll, a.created FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id")
            return self.send_text(to_csv(apps, ["app_id","candidate","email","job","status","roll","created"]), "text/csv")
        # exams
        if path == "/api/exams" and method == "GET":
            exams = rows(c, "SELECT id,title,job_id,duration_min,set_name,status FROM exams ORDER BY id DESC")
            return self.send_json(exams)
        if path == "/api/exams" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            cur = c.execute("INSERT INTO exams(title,job_id,duration_min,set_name,questions,status) VALUES(?,?,?,?,?,?)",
                            (data["title"], data.get("job_id"), int(data.get("duration_min", 30)),
                             data.get("set_name", "Set-A"), json.dumps(data.get("questions", [])),
                             data.get("status", "Published")))
            audit(c, u["email"], "exam.create", data["title"]); c.commit()
            return self.send_json({"id": cur.lastrowid})
        m = re.match(r"^/api/exams/(\d+)/(start|submit)$", path)
        if m and method == "POST":
            u = self.require(c)
            if not u: return
            exam = c.execute("SELECT * FROM exams WHERE id=?", (m.group(1),)).fetchone()
            if not exam: return self.send_json({"error": "Exam not found"}, 404)
            questions = json.loads(exam["questions"])
            if m.group(2) == "start":
                cur = c.execute("INSERT INTO attempts(exam_id,user_id,started) VALUES(?,?,?)",
                                (exam["id"], u["id"], time.time())); c.commit()
                safe = [{k: v for k, v in q.items() if k != "answer"} for q in questions]
                return self.send_json({"attempt_id": cur.lastrowid, "duration_min": exam["duration_min"],
                                       "questions": safe, "note": "Proctoring-lite: tab switches are counted; stay in fullscreen."})
            att = c.execute("SELECT * FROM attempts WHERE id=? AND user_id=?", (data.get("attempt_id"), u["id"])).fetchone()
            if not att: return self.send_json({"error": "Attempt not found"}, 404)
            if att["status"] == "Submitted": return self.send_json({"error": "Already submitted"}, 409)
            late = exam_expired(att["started"], exam["duration_min"])
            answers = data.get("answers", {})
            got, total = score_mcq(questions, answers)
            c.execute("UPDATE attempts SET answers=?, mcq_score=?, mcq_total=?, tab_switches=?, submitted=?, status='Submitted' WHERE id=?",
                      (json.dumps(answers), got, total, int(data.get("tab_switches", 0)),
                       datetime.now().isoformat(timespec="seconds"), att["id"])); c.commit()
            return self.send_json({"mcq_score": got, "mcq_total": total, "auto_submitted": late,
                                   "written": "Pending HR marking"})
        if path == "/api/admin/attempts":
            u = self.require(c, HR)
            if not u: return
            return self.send_json(rows(c, "SELECT t.*, u.name candidate, e.title exam FROM attempts t JOIN users u ON u.id=t.user_id JOIN exams e ON e.id=t.exam_id ORDER BY t.id DESC"))
        m = re.match(r"^/api/admin/attempts/(\d+)/mark$", path)
        if m and method == "POST":
            u = self.require(c, HR)
            if not u: return
            c.execute("UPDATE attempts SET written_marks=?, remarks=? WHERE id=?",
                      (float(data.get("written_marks", 0)), data.get("remarks", ""), m.group(1)))
            audit(c, u["email"], "exam.mark_written", m.group(1)); c.commit()
            return self.send_json({"ok": True})
        # interviews / offers / notices
        if path == "/api/admin/interviews" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            cur = c.execute("INSERT INTO interviews(application_id,at,venue,panel) VALUES(?,?,?,?)",
                            (data["application_id"], data.get("at", ""), data.get("venue", "True North Digital Office"),
                             data.get("panel", "")))
            c.execute("UPDATE applications SET status='Interview' WHERE id=? AND status NOT IN ('Hired','Rejected')", (data["application_id"],))
            audit(c, u["email"], "interview.schedule", str(data["application_id"])); c.commit()
            return self.send_json({"id": cur.lastrowid})
        if path == "/api/admin/offers" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            app = c.execute("SELECT a.*, u.name candidate, j.title job FROM applications a JOIN users u ON u.id=a.user_id JOIN jobs j ON j.id=a.job_id WHERE a.id=?",
                            (data["application_id"],)).fetchone()
            if not app: return self.send_json({"error": "Application not found"}, 404)
            body = offer_letter(app["candidate"], app["job"], float(data.get("salary", 0)), data.get("joining", ""))
            cur = c.execute("INSERT INTO offers(application_id,salary,joining,body,created) VALUES(?,?,?,?,?)",
                            (app["id"], float(data.get("salary", 0)), data.get("joining", ""), body,
                             datetime.now().isoformat(timespec="seconds")))
            c.execute("UPDATE applications SET status='Offer' WHERE id=?", (app["id"],))
            audit(c, u["email"], "offer.create", app["app_id"]); c.commit()
            return self.send_json({"id": cur.lastrowid, "letter": body})
        if path == "/api/notices" and method == "GET":
            return self.send_json(rows(c, "SELECT * FROM notices ORDER BY id DESC"))
        if path == "/api/notices" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            cur = c.execute("INSERT INTO notices(title,body,audience,created) VALUES(?,?,?,?)",
                            (data["title"], data.get("body", ""), data.get("audience", "All"),
                             datetime.now().isoformat(timespec="seconds")))
            audit(c, u["email"], "notice.broadcast", data["title"]); c.commit()
            return self.send_json({"id": cur.lastrowid})
        # org / users / stats / audit
        if path == "/api/org":
            return self.send_json({"companies": rows(c, "SELECT * FROM companies"),
                                   "departments": rows(c, "SELECT * FROM departments")})
        if path in ("/api/companies", "/api/departments") and method == "POST":
            u = self.require(c, HR)
            if not u: return
            if path == "/api/companies":
                cur = c.execute("INSERT INTO companies(name,code) VALUES(?,?)", (data["name"], data.get("code", "")))
            else:
                cur = c.execute("INSERT INTO departments(name,company) VALUES(?,?)", (data["name"], data.get("company", "")))
            c.commit(); return self.send_json({"id": cur.lastrowid})
        if path == "/api/admin/users":
            u = self.require(c, ["Super Admin", "HR"])
            if not u: return
            return self.send_json(rows(c, "SELECT id,name,email,role FROM users ORDER BY id"))
        if path == "/api/admin/users/role" and method == "POST":
            u = self.require(c, ["Super Admin"])
            if not u: return
            if data.get("role") not in ROLES: return self.send_json({"error": "Bad role"}, 400)
            c.execute("UPDATE users SET role=? WHERE id=?", (data["role"], data["user_id"]))
            audit(c, u["email"], "user.role", f"{data['user_id']}->{data['role']}"); c.commit()
            return self.send_json({"ok": True})
        if path == "/api/admin/stats":
            u = self.require(c, HR)
            if not u: return
            by_status = {r["status"]: r["n"] for r in rows(c, "SELECT status, COUNT(*) n FROM applications GROUP BY status")}
            return self.send_json({
                "jobs": c.execute("SELECT COUNT(*) FROM jobs WHERE status='Published'").fetchone()[0],
                "applications": c.execute("SELECT COUNT(*) FROM applications").fetchone()[0],
                "candidates": c.execute("SELECT COUNT(*) FROM users WHERE role='Candidate'").fetchone()[0],
                "employees": c.execute("SELECT COUNT(*) FROM employees").fetchone()[0],
                "by_status": by_status})
        if path == "/api/admin/audit":
            u = self.require(c, HR)
            if not u: return
            return self.send_json(rows(c, "SELECT * FROM audit ORDER BY id DESC LIMIT 200"))
        # employee core
        if path == "/api/employees" and method == "GET":
            return self.send_json(rows(c, "SELECT * FROM employees ORDER BY name"))
        if path == "/api/employees" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            cur = c.execute("INSERT INTO employees(name,email,department,designation,company,basic,allowances,joined) VALUES(?,?,?,?,?,?,?,?)",
                            (data["name"], data.get("email", ""), data.get("department", ""), data.get("designation", ""),
                             data.get("company", "True North Digital"), float(data.get("basic", 0)),
                             float(data.get("allowances", 0)), data.get("joined", date.today().isoformat())))
            c.commit(); return self.send_json({"id": cur.lastrowid})
        if path == "/api/attendance" and method == "POST":
            emp, today, now = data["employee_id"], date.today().isoformat(), datetime.now().strftime("%H:%M:%S")
            r = c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp, today)).fetchone()
            if data.get("action") == "out" and r:
                c.execute("UPDATE attendance SET check_out=? WHERE id=?", (now, r["id"]))
            elif not r:
                c.execute("INSERT INTO attendance(employee_id,day,check_in) VALUES(?,?,?)", (emp, today, now))
            c.commit()
            return self.send_json(rows(c, "SELECT * FROM attendance WHERE day=?", (today,)))
        if path == "/api/attendance":
            return self.send_json(rows(c, "SELECT a.*, e.name FROM attendance a JOIN employees e ON e.id=a.employee_id ORDER BY a.id DESC LIMIT 100"))
        if path == "/api/leaves" and method == "GET":
            return self.send_json(rows(c, "SELECT l.*, e.name FROM leaves l JOIN employees e ON e.id=l.employee_id ORDER BY l.id DESC"))
        if path == "/api/leaves" and method == "POST":
            days = leave_days(data["start"], data["end"])
            cur = c.execute("INSERT INTO leaves(employee_id,kind,start,end,days,reason) VALUES(?,?,?,?,?,?)",
                            (data["employee_id"], data.get("kind", "Casual"), data["start"], data["end"], days, data.get("reason", "")))
            c.commit(); return self.send_json({"id": cur.lastrowid, "days": days})
        m = re.match(r"^/api/leaves/(\d+)/(approve|reject)$", path)
        if m and method == "POST":
            u = self.require(c, HR)
            if not u: return
            c.execute("UPDATE leaves SET status=? WHERE id=?",
                      ("Approved" if m.group(2) == "approve" else "Rejected", m.group(1))); c.commit()
            return self.send_json({"ok": True})
        if path == "/api/payroll":
            u = self.require(c, HR + ["Finance"])
            if not u: return
            out = []
            for e in rows(c, "SELECT * FROM employees"):
                out.append({**e, "pay": payroll_calc(e["basic"], e["allowances"],
                            float(qs.get("deductions", 0)), int(qs.get("absent_days", 0)))})
            return self.send_json(out)
        m = re.match(r"^/api/payroll/(\d+)/payslip$", path)
        if m:
            e = c.execute("SELECT * FROM employees WHERE id=?", (m.group(1),)).fetchone()
            if not e: return self.send_json({"error": "Not found"}, 404)
            return self.send_text(payslip_html(dict(e), payroll_calc(e["basic"], e["allowances"])))
        # ----- homepage portals / profile strength -----
        if path == "/api/portals":
            return self.send_json({"portals": PORTALS, "company_categories": COMPANY_CATEGORIES,
                                   "companies": rows(c, "SELECT name,code,category FROM companies"),
                                   "lifecycle_pillars": LIFECYCLE_PILLARS})
        if path == "/api/profile-strength" and method == "POST":
            return self.send_json(profile_strength(data.get("profile", data)))
        if path == "/api/profile-strength":
            u = self.require(c)
            if not u: return
            prof = {**json.loads(u["profile"] or "{}"), "name": u["name"], "email": u["email"]}
            app_row = c.execute("SELECT cv FROM applications WHERE user_id=? ORDER BY id DESC", (u["id"],)).fetchone()
            if app_row: prof = {**prof, **json.loads(app_row["cv"] or "{}")}
            return self.send_json(profile_strength(prof))
        # ----- guest dashboard (Application Code + mobile) -----
        if path == "/api/guest/login" and method == "POST":
            a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            tok = secrets.token_urlsafe(32)
            c.execute("INSERT INTO guest_sessions(token,application_id,created) VALUES(?,?,?)", (tok, a["id"], time.time()))
            c.commit()
            return self.send_json({"token": tok, "dashboard": guest_payload(c, a)})
        if path == "/api/guest/dashboard":
            tok = self.headers.get("Authorization", "").replace("Bearer ", "")
            r = c.execute("SELECT application_id FROM guest_sessions WHERE token=?", (tok,)).fetchone()
            if not r: return self.send_json({"error": "Guest login required"}, 401)
            a = dict(c.execute("SELECT a.*, j.title job_title, j.company, j.department, u.name candidate, u.email, u.profile"
                               " FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE a.id=?",
                               (r["application_id"],)).fetchone())
            return self.send_json(guest_payload(c, a))
        # ----- exam check-in + written status -----
        if path == "/api/exam/checkin" and method == "POST":
            a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            existing = c.execute("SELECT * FROM checkins WHERE application_id=?", (a["id"],)).fetchone()
            if existing:  # irreversible: the first timestamp stands
                return self.send_json({"checked_in": True, "already_checked_in": True,
                                       "checked_at": existing["checked_at"], "app_id": a["app_id"],
                                       "warning": "Check-in is final. The exam timer cannot be paused and answers auto-submit at time-up."})
            now = datetime.now().isoformat(timespec="seconds")
            c.execute("INSERT INTO checkins(application_id,exam_id,checked_at) VALUES(?,?,?)",
                      (a["id"], data.get("exam_id"), now))
            audit(c, a["app_id"], "exam.checkin", now); c.commit()
            return self.send_json({"checked_in": True, "already_checked_in": False, "checked_at": now,
                                   "app_id": a["app_id"], "roll": a.get("roll"), "exam_at": a.get("exam_at"),
                                   "warning": "Check-in is final and cannot be undone. The exam timer cannot be paused; answers auto-submit at time-up."})
        if path == "/api/guest/written-status" and method == "POST":
            a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            return self.send_json({"app_id": a["app_id"], "status": a["status"], "results": written_status(c, a)})
        # ----- viva guest panel -----
        if path == "/api/admin/panelists" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            code = data.get("code") or f"PANEL-{secrets.randbelow(900)+100}"
            try:
                cur = c.execute("INSERT INTO panelists(code,name,passcode) VALUES(?,?,?)",
                                (code, data.get("name", "Panelist"), hash_password(data.get("passcode", "Panel@123"))))
                c.commit()
            except sqlite3.IntegrityError:
                return self.send_json({"error": "Panelist code already exists"}, 409)
            return self.send_json({"id": cur.lastrowid, "code": code})
        if path == "/api/admin/viva" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            panel = c.execute("SELECT id FROM panelists WHERE code=? OR id=?",
                              (data.get("panelist_code", ""), data.get("panelist_id", -1))).fetchone()
            if not panel: return self.send_json({"error": "Panelist not found"}, 404)
            cur = c.execute("INSERT INTO viva_sessions(application_id,panelist_id,at,venue) VALUES(?,?,?,?)",
                            (data["application_id"], panel["id"], data.get("at", ""),
                             data.get("venue", "True North Digital Office, Dhaka")))
            audit(c, u["email"], "viva.assign", str(data["application_id"])); c.commit()
            return self.send_json({"id": cur.lastrowid})
        if path == "/api/panel/login" and method == "POST":
            r = c.execute("SELECT * FROM panelists WHERE UPPER(code)=UPPER(?)", ((data.get("code") or "").strip(),)).fetchone()
            if not r or not verify_password(data.get("passcode", ""), r["passcode"]):
                return self.send_json({"error": "Invalid panelist ID or passcode"}, 401)
            tok = secrets.token_urlsafe(32)
            c.execute("INSERT INTO panel_sessions(token,panelist_id,created) VALUES(?,?,?)", (tok, r["id"], time.time()))
            c.commit()
            return self.send_json({"token": tok, "panelist": {"code": r["code"], "name": r["name"]}})
        if path.startswith("/api/panel/"):
            tok = self.headers.get("Authorization", "").replace("Bearer ", "")
            sess = c.execute("SELECT panelist_id FROM panel_sessions WHERE token=?", (tok,)).fetchone()
            if not sess: return self.send_json({"error": "Panelist login required"}, 401)
            if path == "/api/panel/sessions":
                return self.send_json(rows(c, "SELECT v.*, a.app_id, u.name candidate, j.title job_title"
                                              " FROM viva_sessions v JOIN applications a ON a.id=v.application_id"
                                              " JOIN users u ON u.id=a.user_id JOIN jobs j ON j.id=a.job_id"
                                              " WHERE v.panelist_id=? ORDER BY v.at", (sess["panelist_id"],)))
            m = re.match(r"^/api/panel/sessions/(\d+)/score$", path)
            if m and method == "POST":
                score = float(data.get("score", -1))
                if not 0 <= score <= 100: return self.send_json({"error": "Score must be 0-100"}, 400)
                v = c.execute("SELECT * FROM viva_sessions WHERE id=? AND panelist_id=?",
                              (m.group(1), sess["panelist_id"])).fetchone()
                if not v: return self.send_json({"error": "Session not assigned to you"}, 404)
                if v["status"] == "Scored": return self.send_json({"error": "Score already submitted"}, 409)
                c.execute("UPDATE viva_sessions SET score=?, remarks=?, status='Scored', submitted_at=? WHERE id=?",
                          (score, data.get("remarks", ""), datetime.now().isoformat(timespec="seconds"), v["id"]))
                c.commit()
                return self.send_json({"ok": True, "score": score})
        # ----- external examiner (blind marking) -----
        if path == "/api/admin/examiners" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            code = data.get("code") or f"EXAMINER-{secrets.randbelow(900)+100}"
            try:
                cur = c.execute("INSERT INTO examiners(code,name,passcode) VALUES(?,?,?)",
                                (code, data.get("name", "Examiner"), hash_password(data.get("passcode", "Examiner@123"))))
                c.commit()
            except sqlite3.IntegrityError:
                return self.send_json({"error": "Examiner code already exists"}, 409)
            return self.send_json({"id": cur.lastrowid, "code": code})
        if path == "/api/examiner/login" and method == "POST":
            r = c.execute("SELECT * FROM examiners WHERE UPPER(code)=UPPER(?)", ((data.get("code") or "").strip(),)).fetchone()
            if not r or not verify_password(data.get("passcode", ""), r["passcode"]):
                return self.send_json({"error": "Invalid examiner ID or passcode"}, 401)
            tok = secrets.token_urlsafe(32)
            c.execute("INSERT INTO examiner_sessions(token,examiner_id,created) VALUES(?,?,?)", (tok, r["id"], time.time()))
            c.commit()
            return self.send_json({"token": tok, "examiner": {"code": r["code"], "name": r["name"]}})
        if path.startswith("/api/examiner/"):
            tok = self.headers.get("Authorization", "").replace("Bearer ", "")
            sess = c.execute("SELECT examiner_id FROM examiner_sessions WHERE token=?", (tok,)).fetchone()
            if not sess: return self.send_json({"error": "Examiner login required"}, 401)
            if path == "/api/examiner/queue":
                queue = []
                for t in rows(c, "SELECT t.id, t.answers, e.title exam, e.questions FROM attempts t"
                                 " JOIN exams e ON e.id=t.exam_id WHERE t.status='Submitted'"
                                 " AND t.id NOT IN (SELECT attempt_id FROM examiner_marks WHERE examiner_id=?)"
                                 " ORDER BY t.id", (sess["examiner_id"],)):
                    qs_, ans = json.loads(t["questions"]), json.loads(t["answers"] or "{}")
                    written = [{"question": q["q"], "answer": ans.get(str(i), ""), "marks": q.get("marks", 0)}
                               for i, q in enumerate(qs_) if q.get("type") == "written"]
                    if written:  # blind: no candidate name/email/application code leaves this endpoint
                        queue.append({"attempt_id": t["id"], "exam": t["exam"], "written": written,
                                      "written_total": sum(w["marks"] for w in written)})
                return self.send_json(queue)
            m = re.match(r"^/api/examiner/attempts/(\d+)/mark$", path)
            if m and method == "POST":
                t = c.execute("SELECT t.*, e.questions FROM attempts t JOIN exams e ON e.id=t.exam_id WHERE t.id=?",
                              (m.group(1),)).fetchone()
                if not t: return self.send_json({"error": "Attempt not found"}, 404)
                total = sum(float(q.get("marks", 0)) for q in json.loads(t["questions"]) if q.get("type") == "written")
                marks = float(data.get("marks", -1))
                if not 0 <= marks <= total:
                    return self.send_json({"error": f"Marks must be 0-{total:g}"}, 400)
                try:
                    c.execute("INSERT INTO examiner_marks(attempt_id,examiner_id,marks,remarks,created) VALUES(?,?,?,?,?)",
                              (t["id"], sess["examiner_id"], marks, data.get("remarks", ""),
                               datetime.now().isoformat(timespec="seconds")))
                    c.commit()
                except sqlite3.IntegrityError:
                    return self.send_json({"error": "Already marked by you"}, 409)
                return self.send_json({"ok": True, "marks": marks, "written_total": total})
        # ----- joining & onboarding -----
        if path == "/api/admin/onboarding/invite" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            tok = secrets.token_urlsafe(24)
            c.execute("INSERT INTO onboardings(application_id,token) VALUES(?,?)"
                      " ON CONFLICT(application_id) DO UPDATE SET token=excluded.token",
                      (data["application_id"], tok))
            audit(c, u["email"], "onboarding.invite", str(data["application_id"])); c.commit()
            return self.send_json({"token": tok, "note": "Share this onboarding token with the appointee only."})
        if path in ("/api/joining/access", "/api/joining/submit") and method == "POST":
            a, ob = None, None
            if data.get("token"):
                ob = c.execute("SELECT * FROM onboardings WHERE token=?", (data["token"],)).fetchone()
                if ob:
                    a = dict(c.execute("SELECT a.*, j.title job_title, j.company, j.department, u.name candidate, u.email, u.profile"
                                       " FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE a.id=?",
                                       (ob["application_id"],)).fetchone())
            else:
                a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
                if a:
                    ob = c.execute("SELECT * FROM onboardings WHERE application_id=?", (a["id"],)).fetchone()
                    if not ob:
                        c.execute("INSERT INTO onboardings(application_id,token) VALUES(?,?)",
                                  (a["id"], secrets.token_urlsafe(24))); c.commit()
                        ob = c.execute("SELECT * FROM onboardings WHERE application_id=?", (a["id"],)).fetchone()
            if not a: return self.send_json({"error": "Application Code/mobile or onboarding token does not match"}, 401)
            offer = c.execute("SELECT * FROM offers WHERE application_id=? ORDER BY id DESC", (a["id"],)).fetchone()
            letter = appointment_letter(a["candidate"], a["job_title"], a["company"],
                                        float(offer["salary"]) if offer else 0,
                                        offer["joining"] if offer else "")
            if path == "/api/joining/access":
                return self.send_json({"app_id": a["app_id"], "candidate": a["candidate"],
                                       "job_title": a["job_title"], "company": a["company"],
                                       "status": a["status"], "appointment_letter": letter,
                                       "onboarding_status": ob["status"],
                                       "form": json.loads(ob["form"] or "{}"),
                                       "checklist": ["nid", "photo", "education_certificate"]})
            form = data.get("form", {})
            complete, missing = onboarding_complete(form)
            status = "Submitted" if complete else "In Progress"
            c.execute("UPDATE onboardings SET form=?, status=?, submitted_at=? WHERE id=?",
                      (json.dumps(form), status,
                       datetime.now().isoformat(timespec="seconds") if complete else ob["submitted_at"], ob["id"]))
            audit(c, a["app_id"], "onboarding.submit", status); c.commit()
            return self.send_json({"ok": True, "onboarding_status": status, "missing": missing})
        # ----- staff self-registration + activation -----
        if path == "/api/auth/staff-register" and method == "POST":
            role = data.get("role", "Employee")
            if role not in STAFF_ROLES: return self.send_json({"error": "Bad staff role"}, 400)
            if not valid_email(data.get("email", "")) or len(data.get("password", "")) < 8 or not data.get("name"):
                return self.send_json({"error": "Name, valid email and 8+ char password required"}, 400)
            try:
                c.execute("INSERT INTO users(name,email,pw,role,profile,status,requested_role,department)"
                          " VALUES(?,?,?,?,?,'Pending Activation',?,?)",
                          (data["name"], data["email"].lower(), hash_password(data["password"]), role,
                           json.dumps(data.get("profile", {})), role, data.get("department", "")))
                c.commit()
            except sqlite3.IntegrityError:
                return self.send_json({"error": "Email already registered"}, 409)
            return self.send_json({"ok": True, "status": "Pending Activation",
                                   "note": "A Super Admin must activate your staff account before first login."})
        if path == "/api/admin/staff-pending":
            u = self.require(c, ["Super Admin"])
            if not u: return
            return self.send_json(rows(c, "SELECT id,name,email,requested_role,department,status FROM users"
                                          " WHERE status='Pending Activation' ORDER BY id"))
        m = re.match(r"^/api/admin/staff/(\d+)/(approve|reject)$", path)
        if m and method == "POST":
            u = self.require(c, ["Super Admin"])
            if not u: return
            target = c.execute("SELECT * FROM users WHERE id=?", (m.group(1),)).fetchone()
            if not target: return self.send_json({"error": "User not found"}, 404)
            if m.group(2) == "approve":
                role = data.get("role") or target["requested_role"] or "Employee"
                if role not in STAFF_ROLES: return self.send_json({"error": "Bad staff role"}, 400)
                c.execute("UPDATE users SET status='Active', role=? WHERE id=?", (role, target["id"]))
            else:
                c.execute("UPDATE users SET status='Rejected' WHERE id=?", (target["id"],))
            audit(c, u["email"], "staff." + m.group(2), target["email"]); c.commit()
            return self.send_json({"ok": True, "status": "Active" if m.group(2) == "approve" else "Rejected"})
        return self.send_json({"error": "Not found: " + path}, 404)

    def _login(self, c, user_id):
        tok = secrets.token_urlsafe(32)
        c.execute("INSERT INTO sessions(token,user_id,created) VALUES(?,?,?)", (tok, user_id, time.time()))
        c.commit()
        u = dict(c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())
        return self.send_json({"token": tok, "user": public_user(u)})

def offer_letter(name, job, salary, joining):
    return (f"TRUE NORTH DIGITAL\nOffer of Employment\n\nDear {name},\n\n"
            f"We are pleased to offer you the position of {job} at True North Digital.\n"
            f"Monthly salary: BDT {salary:,.0f}\nJoining date: {joining or 'To be confirmed'}\n\n"
            "This is a sandbox-generated demo letter. Please confirm acceptance with HR.\n\n"
            "Warm regards,\nHuman Resources\nTrue North Digital")

def payslip_html(e, pay):
    return f"""<!doctype html><html><head><title>Payslip — {e['name']}</title>
<style>body{{font-family:system-ui;margin:40px;color:#0a1f44}}h1{{color:#0a1f44;border-bottom:3px solid #c9a227;padding-bottom:8px}}
table{{border-collapse:collapse;min-width:340px}}td{{border:1px solid #ccc;padding:8px 14px}}@media print{{button{{display:none}}}}</style></head>
<body><h1>True North Digital — Payslip</h1><p><b>{e['name']}</b> · {e['designation']} · {e['department']}</p>
<table><tr><td>Basic</td><td>BDT {pay['basic']:,.0f}</td></tr><tr><td>Allowances</td><td>BDT {pay['allowances']:,.0f}</td></tr>
<tr><td>Gross</td><td>BDT {pay['gross']:,.0f}</td></tr><tr><td>Deductions</td><td>BDT {pay['deductions']:,.0f}</td></tr>
<tr><td><b>Net Pay</b></td><td><b>BDT {pay['net']:,.0f}</b></td></tr></table>
<p>Sandbox demo payslip.</p><button onclick="print()">Print</button></body></html>"""

def main():
    init_db()
    print(f"True North Central HR -> http://127.0.0.1:{PORT}  (sandbox demo)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()

if __name__ == "__main__":
    main()
