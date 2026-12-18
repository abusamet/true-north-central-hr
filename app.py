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

# Organization structure: reporting lines for True North companies (original copy).
ORG_STRUCTURE = {
    "root": "True North Central Admin & HR",
    "note": ("Units marked Direct Under Chairman send strategic reports to the Chairman, while "
             "attendance, hiring, evaluations and compliance run through Central Admin & HR."),
    "groups": [
        {"name": "Direct Under Central Admin & HR", "reporting": "central_hr",
         "units": ["Administration", "Human Resources", "Central Security", "PR & IT Operations"]},
        {"name": "Direct Under Chairman — monitored via Central Admin & HR", "reporting": "chairman",
         "units": ["Group Branding", "Central IT & Digital Infrastructure"]},
    ],
}

def org_tree(companies: list, departments: list) -> dict:
    """Org chart payload: reporting-line groups + companies with their departments."""
    by_company = {}
    for d in departments:
        by_company.setdefault(d.get("company") or "—", []).append(d["name"])
    return {**ORG_STRUCTURE,
            "companies": [{"name": c["name"], "code": c.get("code"), "category": c.get("category"),
                           "departments": by_company.get(c["name"], [])} for c in companies]}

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

# ----- exam portal: windows, countdown, admit cards, proctoring (v0.3) -----
EXAM_INSTRUCTIONS = [
    "Sign in with your Exam Hall PIN, full name, mobile, email and your unique Exam Roll ID (or Application Code).",
    "One attempt only. Check-in is final and the shared timer cannot be paused.",
    "Section A (MCQ) is answered on screen. Section B (Written) uses the plain-text box (autocorrect disabled).",
    "Strict screen-lock proctoring: leaving the exam screen hides the paper with a 5-second final warning. "
    "Returning within 5 seconds resumes; staying away longer, or leaving a second time, auto-submits your attempt.",
    "Do not switch tabs, minimise the window, or exit fullscreen during the test. Submit before the timer ends "
    "or answers auto-submit.",
]

def parse_dt(value) -> float | None:
    """ISO datetime/date -> epoch seconds (local time), or None."""
    if value in (None, ""): return None
    if isinstance(value, (int, float)): return float(value)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).timestamp()
    except ValueError:
        return None

def countdown_parts(seconds: float) -> dict:
    total = max(0, int(seconds))
    return {"days": total // 86400, "hours": (total % 86400) // 3600,
            "minutes": (total % 3600) // 60, "seconds": total % 60, "total_seconds": total}

def exam_window_state(starts_at, duration_min: int, now: float | None = None,
                      revised: bool = False) -> dict:
    """Window state for an exam: Upcoming / Live / Window Closed (+ Revised Schedule flag)."""
    now = time.time() if now is None else now
    start = parse_dt(starts_at)
    if start is None:  # legacy exam without a schedule is open now
        return {"state": "Live", "revised_schedule": bool(revised), "starts_at": None,
                "seconds_to_start": 0, "seconds_left": int(duration_min) * 60,
                "countdown": countdown_parts(0)}
    end = start + int(duration_min) * 60
    if now < start:
        state, to_start, left = "Upcoming", start - now, int(duration_min) * 60
    elif now < end:
        state, to_start, left = "Live", 0, end - now
    else:
        state, to_start, left = "Window Closed", 0, 0
    return {"state": state, "revised_schedule": bool(revised),
            "starts_at": datetime.fromtimestamp(start).isoformat(timespec="minutes"),
            "ends_at": datetime.fromtimestamp(end).isoformat(timespec="minutes"),
            "seconds_to_start": int(to_start), "seconds_left": int(left),
            "countdown": countdown_parts(to_start)}

def exam_sections(questions: list) -> dict:
    mcq = [q for q in questions if q.get("type", "mcq") == "mcq"]
    written = [q for q in questions if q.get("type") == "written"]
    return {"mcq_count": len(mcq), "written_count": len(written),
            "mcq_marks": sum(float(q.get("marks", 1)) for q in mcq),
            "written_marks": sum(float(q.get("marks", 0)) for q in written),
            "total_marks": sum(float(q.get("marks", 1 if q.get("type", "mcq") == "mcq" else 0)) for q in questions)}

def sequential_admit_cards(status: str, roll: str | None, exam_at: str | None,
                           mcq_done: bool = False, venue: str = "True North Online Assessment Portal") -> list:
    """Admit cards unlock sequentially: MCQ at Exam stage, Written after the MCQ paper is submitted
    (or once the candidate has moved past the Exam stage)."""
    idx = PIPELINE.index(status) if status in PIPELINE else 0
    mcq_unlocked = idx >= PIPELINE.index("Exam") and status != "Rejected"
    written_unlocked = mcq_unlocked and (mcq_done or idx > PIPELINE.index("Exam"))
    base = (roll or "TN-EXAM-0000").replace("TN-EXAM-", "")
    return [
        {"stage": "MCQ", "card_id": f"TN-ADM-MCQ-{base}", "unlocked": mcq_unlocked,
         "state": "Ready to Download" if mcq_unlocked else "Locked — unlocks at Exam stage",
         "roll": roll, "exam_at": exam_at, "venue": venue},
        {"stage": "Written", "card_id": f"TN-ADM-WRT-{base}", "unlocked": written_unlocked,
         "state": "Ready to Download" if written_unlocked else "Locked — unlocks after MCQ submission",
         "roll": roll, "exam_at": exam_at, "venue": venue},
    ]

ATTEMPT_STATES = ["waiting", "live", "submitted", "auto-submitted"]
def attempt_transition(current: str, event: str) -> str | None:
    """Attempt state machine: waiting -> live -> submitted | auto-submitted."""
    table = {("waiting", "unlock"): "live", ("waiting", "start"): "live",
             ("live", "submit"): "submitted", ("live", "auto_submit"): "auto-submitted",
             ("waiting", "auto_submit"): "auto-submitted"}
    return table.get((current, event))

def proctor_decision(leave_count: int, away_seconds: float = 0) -> dict:
    """Screen-lock rule: first leave gets a 5-second warning; returning within 5s resumes,
    staying away longer or leaving a second time auto-submits the single attempt."""
    if leave_count >= 2:
        return {"action": "auto_submit", "reason": "left exam screen a second time", "warning_seconds": 0}
    if leave_count == 1 and away_seconds > 5:
        return {"action": "auto_submit", "reason": "away from exam screen over 5 seconds", "warning_seconds": 0}
    if leave_count == 1:
        return {"action": "warn", "reason": "first leave — 5-second final warning", "warning_seconds": 5}
    return {"action": "none", "reason": "", "warning_seconds": 0}

def mcq_qualified(mcq_score, mcq_total, pass_marks=None) -> bool:
    """Written portal unlocks only for MCQ-qualified candidates (default pass = 40% of MCQ total)."""
    if mcq_score is None or not mcq_total: return False
    threshold = float(pass_marks) if pass_marks is not None else 0.4 * float(mcq_total)
    return float(mcq_score) >= threshold

def selection_status(status: str, selection_only: bool = True, marks: dict | None = None) -> dict:
    """Selection-Only Status: candidate sees selected / not selected / next stage.
    Marks stay strictly confidential unless HR turns selection-only mode off."""
    if status in ("Interview", "Offer", "Hired"):
        out = {"selected": True, "result": "Selected", "next_stage": status}
    elif status == "Rejected":
        out = {"selected": False, "result": "Not Selected", "next_stage": None}
    else:
        out = {"selected": None, "result": "Under Review", "next_stage": next_status(status)}
    out["selection_only"] = bool(selection_only)
    if not selection_only and marks:
        out["marks"] = marks
    return out

def google_oauth_config() -> dict:
    cid = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
    return {"configured": bool(cid), "provider": "google",
            "note": ("Google sign-in is configured; credential verification runs through the OAuth adapter."
                     if cid else
                     "Google sign-in is not configured on this deployment. Set GOOGLE_CLIENT_ID "
                     "(and GOOGLE_CLIENT_SECRET) in the environment and register the redirect URI in "
                     "Google Cloud Console to enable it. Manual sign-in below works without it.")}

def verify_hall_pin(pin: str, stored_hash: str | None) -> bool:
    if not stored_hash: return False
    return verify_password((pin or "").strip(), stored_hash)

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

# Profile strength exact weights: Personal 25 / Educational 20 / Work 20 / Training 10 / Social 15 / Career 10 = 100
STRENGTH_RULES = {
    "Personal": (25, [(("name", "full_name"), 7, "Add your full name as on your NID/passport", "Full name"),
                      (("phone", "mobile"), 6, "Add a mobile number HR can reach you on", "Mobile number"),
                      (("email",), 5, "Add your email address", "Email address"),
                      (("address", "district", "location"), 4, "Add your current address or district", "Address / district"),
                      (("photo", "photo_url"), 3, "Add a passport-size photo", "Passport photo")]),
    "Educational": (20, [(("education", "degree"), 10, "Add your highest degree and institution", "Highest degree"),
                         (("result", "cgpa", "gpa"), 5, "Add your CGPA/result", "Result / CGPA"),
                         (("passing_year", "graduation_year"), 5, "Add your passing year", "Passing year")]),
    "Work": (20, [(("experience", "work_experience"), 10, "Describe your work experience", "Work experience"),
                  (("current_company", "employer"), 5, "Add your current/most recent employer", "Current employer"),
                  (("designation", "current_role"), 5, "Add your current designation", "Designation")]),
    "Training": (10, [(("training", "certifications", "courses"), 6, "Add training or certifications", "Training / certifications"),
                      (("skills",), 4, "List your key skills", "Key skills")]),
    "Social": (15, [(("linkedin",), 8, "Add your LinkedIn profile link", "LinkedIn profile"),
                    (("portfolio", "github", "website", "facebook"), 7, "Add a portfolio or social profile link", "Portfolio / social link")]),
    "Career": (10, [(("expected_salary",), 4, "Add your expected salary", "Expected salary"),
                    (("joining", "availability", "notice_period"), 3, "Add your joining availability / notice period", "Joining availability"),
                    (("career_objective", "objective", "summary"), 3, "Add a short career objective", "Career objective")]),
}

def profile_strength(profile: dict) -> dict:
    """Application Profile Strength /100 with per-category detail lines and Complete badges.
    Guidance only — never blocks applying."""
    p = {str(k).lower(): v for k, v in (profile or {}).items()}
    categories, boosts, total = {}, [], 0
    for cat, (mx, rules) in STRENGTH_RULES.items():
        got, details = 0, []
        for aliases, pts, boost, label in rules:
            earned = any(str(p.get(a, "")).strip() not in ("", "None", "0") for a in aliases)
            if earned: got += pts
            else: boosts.append({"category": cat, "points": pts, "prompt": boost})
            details.append({"label": label, "points": pts, "earned": earned,
                            "detail": f"{label}: {pts if earned else 0}/{pts} pts"})
        categories[cat] = {"score": got, "max": mx, "complete": got == mx, "details": details}
        total += got
    boosts.sort(key=lambda b: -b["points"])
    label = "Excellent" if total >= 85 else "Strong" if total >= 65 else "Growing" if total >= 40 else "Getting started"
    return {"score": total, "max": 100, "label": label, "categories": categories,
            "boosts": boosts, "blocks_applying": False}

# Six numbered Master CV sections (pts badges match Profile Strength weights)
CV_SECTIONS = [
    {"n": 1, "key": "personal", "title": "Personal Information & Passport Photo", "points": 25, "mandatory": True,
     "fields": ["name", "phone", "email", "address", "photo"]},
    {"n": 2, "key": "educational", "title": "Educational Qualification", "points": 20, "mandatory": True,
     "fields": ["education", "cgpa", "passing_year"]},
    {"n": 3, "key": "work", "title": "Work Experiences", "points": 20, "mandatory": False,
     "fields": ["experience", "current_company", "designation"]},
    {"n": 4, "key": "training", "title": "Training & Certifications", "points": 10, "mandatory": False,
     "fields": ["training", "skills"]},
    {"n": 5, "key": "social", "title": "Social Media & Professional Profiles", "points": 15, "mandatory": False,
     "fields": ["linkedin", "portfolio"]},
    {"n": 6, "key": "career", "title": "Additional Details, Declaration & Signature", "points": 10, "mandatory": True,
     "fields": ["expected_salary", "joining", "career_objective", "signature"]},
]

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
 "proctor_events": "id INTEGER PRIMARY KEY, attempt_id INTEGER, application_id INTEGER, exam_id INTEGER, kind TEXT, detail TEXT, away_seconds REAL DEFAULT 0, leave_count INTEGER DEFAULT 0, created TEXT",
 "exam_entry_sessions": "token TEXT PRIMARY KEY, checkin_id INTEGER, application_id INTEGER, exam_id INTEGER, attempt_id INTEGER, created REAL",
 "employee_transfers": "id INTEGER PRIMARY KEY, employee_id INTEGER, from_company TEXT, from_department TEXT, from_designation TEXT, to_company TEXT, to_department TEXT, to_designation TEXT, effective_date TEXT, reason TEXT, approver TEXT, created TEXT",
}
# columns added after v0.1.0 — migrated in place for existing databases
EXTRA_COLUMNS = {"users": {"status": "TEXT DEFAULT 'Active'", "requested_role": "TEXT", "department": "TEXT",
                          "username": "TEXT", "must_change_password": "INTEGER DEFAULT 0", "master_cv": "TEXT DEFAULT '{}'",
                          "mobile": "TEXT"},
                 "attempts": {"remarks": "TEXT", "application_id": "INTEGER",
                              "state": "TEXT DEFAULT 'live'", "leave_count": "INTEGER DEFAULT 0",
                              "auto_reason": "TEXT"},
                 "exams": {"starts_at": "TEXT", "venue": "TEXT", "hall_pin": "TEXT",
                           "revised": "INTEGER DEFAULT 0", "company": "TEXT",
                           "selection_only": "INTEGER DEFAULT 1", "pass_marks": "REAL"},
                 "onboardings": {"offer_decision": "TEXT", "offer_decided_at": "TEXT"},
                 "applications": {"cv_snapshot": "TEXT", "cv_locked": "INTEGER DEFAULT 1"},
                 "checkins": {"roll_id": "TEXT", "full_name": "TEXT", "email": "TEXT",
                              "declaration": "INTEGER DEFAULT 0", "hall_pin_verified": "INTEGER DEFAULT 0",
                              "state": "TEXT DEFAULT 'waiting'"},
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
    cv = json.loads(a.get("cv_snapshot") or a.get("cv") or "{}")
    chk = c.execute("SELECT * FROM checkins WHERE application_id=?", (a["id"],)).fetchone()
    user = c.execute("SELECT master_cv FROM users WHERE id=?", (a["user_id"],)).fetchone()
    master_cv = json.loads((user["master_cv"] if user else None) or "{}") or cv
    my_apps = rows(c, "SELECT a.app_id, a.status, a.roll, a.exam_at, a.created, a.cv_locked,"
                      " j.title job_title, j.company FROM applications a JOIN jobs j ON j.id=a.job_id"
                      " WHERE a.user_id=? ORDER BY a.id DESC", (a["user_id"],))
    circulars = filter_jobs(rows(c, "SELECT * FROM jobs ORDER BY id DESC"))
    return {"app_id": a["app_id"], "candidate": a["candidate"], "job_title": a["job_title"],
            "company": a["company"], "department": a["department"], "status": a["status"],
            "roll": a.get("roll"), "exam_at": a.get("exam_at"), "created": a.get("created"),
            "pipeline": PIPELINE,
            "profile_strength": profile_strength({**master_cv, "email": a["email"]}),
            "checkin": dict(chk) if chk else None, "admit_cards": admit_cards_for(c, a),
            "notices": rows(c, "SELECT * FROM notices ORDER BY id DESC LIMIT 10"),
            "profile_header": {"name": a["candidate"], "photo": master_cv.get("photo", ""),
                               "account_type": "Guest Candidate Account", "login_email": a["email"],
                               "conversion_note": "On employment confirmation your Guest credentials "
                               "automatically convert to a Regular Employee Hub login, with a password "
                               "change option."},
            "tabs": {"applications": {"label": "My Applications & Shortlisting", "count": len(my_apps),
                                      "items": my_apps},
                     "circulars": {"label": "Upcoming & Open Circulars", "count": len(circulars),
                                   "items": circulars},
                     "master_cv": {"label": "My Master CV (For Future Posts)", "cv": master_cv,
                                   "sections": CV_SECTIONS}},
            "cv_snapshot": cv, "cv_locked": True,
            "cv_lock_note": "Submitted post CV is permanently locked (snapshot per application) and "
                            "cannot be edited after submission. Master CV edits apply to future posts only.",
            "live_updates": "Live updates: shortlisting, exam and viva notices are dispatched to your "
                            "email + SMS and appear here on Refresh Status."}

def written_status(c, a):
    out = []
    for t in rows(c, "SELECT t.*, e.title exam FROM attempts t JOIN exams e ON e.id=t.exam_id"
                     " WHERE t.user_id=? ORDER BY t.id DESC", (a["user_id"],)):
        marks, remarks = t.get("written_marks"), t.get("remarks")
        if marks is None:
            em = c.execute("SELECT marks, remarks FROM examiner_marks WHERE attempt_id=? ORDER BY id DESC",
                           (t["id"],)).fetchone()
            if em: marks, remarks = em["marks"], em["remarks"]
        exam_row = c.execute("SELECT selection_only FROM exams WHERE id=?", (t["exam_id"],)).fetchone()
        sel_only = bool(exam_row["selection_only"]) if exam_row and exam_row["selection_only"] is not None else True
        entry = {"exam": t["exam"], "status": "Evaluated" if marks is not None else
                 ("Submitted — awaiting evaluation" if t["status"] == "Submitted" else t["status"]),
                 "submitted": t.get("submitted"), "selection_only": sel_only,
                 "selection": selection_status(a["status"], sel_only)}
        if not sel_only:  # marks are confidential in selection-only mode
            entry.update({"mcq_score": t.get("mcq_score"), "mcq_total": t.get("mcq_total"),
                          "written_marks": marks, "remarks": remarks})
        out.append(entry)
    return out

def exam_window_payload(c, e):
    questions = json.loads(e.get("questions") or "[]")
    win = exam_window_state(e.get("starts_at"), e["duration_min"], revised=bool(e.get("revised")))
    job = c.execute("SELECT title, company FROM jobs WHERE id=?", (e["job_id"],)).fetchone() if e.get("job_id") else None
    return {"id": e["id"], "title": e["title"], "job_id": e.get("job_id"),
            "job_title": job["title"] if job else None,
            "company": e.get("company") or (job["company"] if job else None),
            "duration_min": e["duration_min"], "set_name": e.get("set_name"), "status": e["status"],
            "venue": e.get("venue") or "True North Online Assessment Portal",
            "sections": exam_sections(questions), **win,
            "instructions": EXAM_INSTRUCTIONS}

def admit_cards_for(c, a):
    done = c.execute("SELECT COUNT(*) FROM attempts WHERE user_id=? AND status='Submitted'",
                     (a["user_id"],)).fetchone()[0] > 0
    return sequential_admit_cards(a["status"], a.get("roll"), a.get("exam_at"), mcq_done=done)

def admit_card_html(a, card):
    return f"""<!doctype html><html><head><title>{card['stage']} Admit Card — {card['card_id']}</title>
<style>body{{font-family:system-ui;margin:40px;color:#0a1f44}}.card{{border:2px dashed #c9a227;border-radius:14px;padding:24px;max-width:560px}}
h1{{font-size:20px}}@media print{{button{{display:none}}}}</style></head><body><div class="card">
<h1>True North Central HR — {card['stage']} Admit Card</h1>
<p>Card ID: <b>{card['card_id']}</b><br>Candidate: <b>{a['candidate']}</b><br>
Application: {a['app_id']} · Roll: {a.get('roll') or '—'}<br>Post: {a['job_title']} · {a['company']}<br>
Exam: {a.get('exam_at') or 'To be announced'}<br>Venue: {card['venue']}</p>
<p>Instructions: check in with your Exam Hall PIN before the start, one attempt only,
strict screen-lock proctoring applies, submit before the shared timer ends.</p>
<p>Sandbox demo admit card — fictional data.</p></div><button onclick="print()">Print / Save PDF</button></body></html>"""

def find_application_by_roll_mobile(c, roll, mobile):
    r = c.execute("SELECT a.*, j.title job_title, j.company, j.department, u.name candidate, u.email, u.profile"
                  " FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id"
                  " WHERE UPPER(a.roll)=UPPER(?)", ((roll or "").strip(),)).fetchone()
    if not r: return None
    a = dict(r); cv = json.loads(a.get("cv") or "{}"); prof = json.loads(a.get("profile") or "{}")
    known = {normalize_mobile(cv.get("phone", "")), normalize_mobile(prof.get("phone", ""))}
    return a if normalize_mobile(mobile) and normalize_mobile(mobile) in known else None

def entry_session(c, token):
    if not token: return None
    r = c.execute("SELECT * FROM exam_entry_sessions WHERE token=?", (token,)).fetchone()
    return dict(r) if r else None

def waiting_payload(c, sess):
    exam = dict(c.execute("SELECT * FROM exams WHERE id=?", (sess["exam_id"],)).fetchone())
    att = dict(c.execute("SELECT * FROM attempts WHERE id=?", (sess["attempt_id"],)).fetchone())
    win = exam_window_state(exam.get("starts_at"), exam["duration_min"], revised=bool(exam.get("revised")))
    state = att.get("state") or "live"
    if state == "waiting" and win["state"] == "Live":
        state = attempt_transition(state, "unlock") or state
        c.execute("UPDATE attempts SET state=?, started=? WHERE id=?",
                  (state, parse_dt(exam.get("starts_at")) or time.time(), att["id"]))
        c.execute("UPDATE checkins SET state='live' WHERE id=?", (sess["checkin_id"],)); c.commit()
    return {"attempt_id": att["id"], "attempt_state": state, "window": exam_window_payload(c, exam),
            "paper_unlocked": state == "live", "leave_count": att.get("leave_count") or 0,
            "instructions": EXAM_INSTRUCTIONS}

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
            ident = (data.get("email") or data.get("username") or data.get("identifier") or "").strip().lower()
            r = c.execute("SELECT * FROM users WHERE lower(email)=? OR lower(username)=?"
                          " OR lower(substr(email,1,instr(email,'@')-1))=?",
                          (ident, ident, ident)).fetchone()
            if not r or not verify_password(data.get("password", ""), r["pw"]):
                return self.send_json({"error": "Invalid email/username or password"}, 401)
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
            master = json.loads(u.get("master_cv") or "{}")
            snapshot = {**master, **(data.get("cv") or {})}  # submitted post CV snapshot — permanently locked
            c.execute("INSERT INTO applications(app_id,job_id,user_id,status,cv,cv_snapshot,cv_locked,created)"
                      " VALUES(?,?,?,'Applied',?,?,1,?)",
                      (app_id, job["id"], u["id"], json.dumps(snapshot), json.dumps(snapshot),
                       datetime.now().isoformat(timespec="seconds")))
            audit(c, u["email"], "application.create", app_id); c.commit()
            # strength is guidance only — a low score never blocks applying
            return self.send_json({"app_id": app_id, "status": "Applied",
                                   "profile_strength": profile_strength(snapshot), "cv_locked": True})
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
            return self.send_json([exam_window_payload(c, e) for e in
                                   rows(c, "SELECT * FROM exams WHERE status='Published' ORDER BY id DESC")])
        if path == "/api/exam-windows" and method == "GET":
            return self.send_json([exam_window_payload(c, e) for e in
                                   rows(c, "SELECT * FROM exams WHERE status='Published' ORDER BY starts_at")])
        m = re.match(r"^/api/exam-windows/(\d+)$", path)
        if m and method == "GET":
            e = c.execute("SELECT * FROM exams WHERE id=?", (m.group(1),)).fetchone()
            if not e: return self.send_json({"error": "Exam window not found"}, 404)
            return self.send_json(exam_window_payload(c, dict(e)))
        if path == "/api/exams" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            cur = c.execute("INSERT INTO exams(title,job_id,duration_min,set_name,questions,status,starts_at,venue,hall_pin,revised,company,selection_only,pass_marks)"
                            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (data["title"], data.get("job_id"), int(data.get("duration_min", 30)),
                             data.get("set_name", "Set-A"), json.dumps(data.get("questions", [])),
                             data.get("status", "Published"), data.get("starts_at"),
                             data.get("venue", "True North Online Assessment Portal"),
                             hash_password(data["hall_pin"]) if data.get("hall_pin") else None,
                             1 if data.get("revised") else 0, data.get("company"),
                             0 if data.get("selection_only") is False else 1,
                             data.get("pass_marks")))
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
            if not att and data.get("entry_token"):
                sess = entry_session(c, data["entry_token"])
                if sess:
                    att = c.execute("SELECT * FROM attempts WHERE id=?", (sess["attempt_id"],)).fetchone()
            if not att: return self.send_json({"error": "Attempt not found"}, 404)
            att = dict(att)
            if att["status"] == "Submitted": return self.send_json({"error": "Already submitted"}, 409)
            late = exam_expired(att["started"], exam["duration_min"])
            answers = data.get("answers", {})
            got, total = score_mcq(questions, answers)
            auto = bool(data.get("auto")) or late
            new_state = attempt_transition(att.get("state") or "live",
                                           "auto_submit" if auto else "submit") or "submitted"
            c.execute("UPDATE attempts SET answers=?, mcq_score=?, mcq_total=?, tab_switches=?, submitted=?,"
                      " status='Submitted', state=?, auto_reason=? WHERE id=?",
                      (json.dumps(answers), got, total, int(data.get("tab_switches", 0)),
                       datetime.now().isoformat(timespec="seconds"), new_state,
                       data.get("auto_reason") or ("timer expired" if late else None), att["id"])); c.commit()
            return self.send_json({"mcq_score": got, "mcq_total": total, "auto_submitted": auto,
                                   "attempt_state": new_state, "written": "Pending HR marking"})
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
            tok = "TN-ONB-" + secrets.token_hex(4).upper()
            c.execute("INSERT INTO onboardings(application_id,token) VALUES(?,?)"
                      " ON CONFLICT(application_id) DO UPDATE SET token=excluded.token",
                      (data["application_id"], tok))
            audit(c, u["email"], "onboarding.invite", str(data["application_id"])); c.commit()
            return self.send_json({"token": tok, "note": "Share this onboarding token with the appointee only."})
        if path in ("/api/joining/access", "/api/joining/submit", "/api/joining/offer-decision",
                    "/api/joining/appointment-letter") and method == "POST":
            a, ob = None, None
            if data.get("token"):
                ob = c.execute("SELECT * FROM onboardings WHERE UPPER(token)=UPPER(?)",
                               (str(data["token"]).strip(),)).fetchone()
                if ob:
                    a = dict(c.execute("SELECT a.*, j.title job_title, j.company, j.department, u.name candidate, u.email, u.profile"
                                       " FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE a.id=?",
                                       (ob["application_id"],)).fetchone())
                    # token + registered mobile must both match
                    if not find_application_by_code_mobile(c, a["app_id"], data.get("mobile")):
                        return self.send_json({"error": "Onboarding token or registered mobile does not match"}, 401)
            else:
                a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
                if a:
                    ob = c.execute("SELECT * FROM onboardings WHERE application_id=?", (a["id"],)).fetchone()
                    if not ob:
                        c.execute("INSERT INTO onboardings(application_id,token) VALUES(?,?)",
                                  (a["id"], "TN-ONB-" + secrets.token_hex(4).upper())); c.commit()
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
                                       "letter_approved": bool(offer),
                                       "offer_decision": ob["offer_decision"],
                                       "offer_decided_at": ob["offer_decided_at"],
                                       "onboarding_status": ob["status"],
                                       "form": json.loads(ob["form"] or "{}"),
                                       "checklist": ["nid", "photo", "education_certificate"]})
            if path == "/api/joining/appointment-letter":
                if not offer:
                    return self.send_json({"error": "Appointment letter is available after HR approves your offer"}, 403)
                return self.send_text(f"""<!doctype html><html><head><title>Appointment Letter — {a['app_id']}</title>
<style>body{{font-family:Georgia,serif;margin:40px;color:#0a1f44}}pre{{white-space:pre-wrap;font-size:16px}}
@media print{{button{{display:none}}}}</style></head><body><pre>{letter}</pre>
<button onclick="print()">Download / Print</button></body></html>""")
            if path == "/api/joining/offer-decision":
                decision = str(data.get("decision", "")).lower()
                if decision not in ("accept", "decline"):
                    return self.send_json({"error": "Decision must be accept or decline"}, 400)
                if ob["offer_decision"]:
                    return self.send_json({"error": "Offer decision already recorded",
                                           "offer_decision": ob["offer_decision"],
                                           "offer_decided_at": ob["offer_decided_at"]}, 409)
                decided_at = datetime.now().isoformat(timespec="seconds")
                c.execute("UPDATE onboardings SET offer_decision=?, offer_decided_at=?, status=? WHERE id=?",
                          (decision, decided_at,
                           "Offer Accepted" if decision == "accept" else "Offer Declined", ob["id"]))
                if decision == "accept" and a["status"] in ("Offer", "Interview", "Exam"):
                    c.execute("UPDATE applications SET status='Hired' WHERE id=?", (a["id"],))
                if decision == "decline" and a["status"] != "Hired":
                    c.execute("UPDATE applications SET status='Rejected' WHERE id=?", (a["id"],))
                audit(c, a["app_id"], "offer." + decision, decided_at); c.commit()
                return self.send_json({"ok": True, "offer_decision": decision,
                                       "offer_decided_at": decided_at,
                                       "onboarding_status": "Offer Accepted" if decision == "accept" else "Offer Declined"})
            form = data.get("form", {})
            complete, missing = onboarding_complete(form)
            status = "Submitted" if complete else "In Progress"
            c.execute("UPDATE onboardings SET form=?, status=?, submitted_at=? WHERE id=?",
                      (json.dumps(form), status,
                       datetime.now().isoformat(timespec="seconds") if complete else ob["submitted_at"], ob["id"]))
            audit(c, a["app_id"], "onboarding.submit", status); c.commit()
            return self.send_json({"ok": True, "onboarding_status": status, "missing": missing})
        # ----- exam portal: waiting room, hall-PIN entry, proctoring (v0.3) -----
        if path == "/api/exam/entry" and method == "POST":
            exam = c.execute("SELECT * FROM exams WHERE id=?", (data.get("exam_id"),)).fetchone()
            if not exam: return self.send_json({"error": "Exam not found"}, 404)
            exam = dict(exam)
            if not data.get("declaration"):
                return self.send_json({"error": "Please accept the one-attempt declaration to check in"}, 400)
            if not verify_hall_pin(data.get("hall_pin", ""), exam.get("hall_pin")):
                audit(c, "exam-entry", "exam.pin_rejected", f"exam {exam['id']}"); c.commit()
                return self.send_json({"error": "Incorrect Exam Hall PIN. Use the PIN issued by HR for this exam."}, 401)
            a = None
            if data.get("roll_id") or data.get("roll"):
                a = find_application_by_roll_mobile(c, data.get("roll_id") or data.get("roll"), data.get("mobile"))
            if not a:
                a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
            if not a:
                return self.send_json({"error": "Roll ID/Application Code or mobile does not match our records"}, 401)
            if data.get("email") and data["email"].strip().lower() != (a["email"] or "").lower():
                return self.send_json({"error": "Email does not match the application record"}, 401)
            if not str(data.get("full_name", "")).strip():
                return self.send_json({"error": "Full name is required"}, 400)
            win = exam_window_state(exam.get("starts_at"), exam["duration_min"], revised=bool(exam.get("revised")))
            if win["state"] == "Window Closed":
                return self.send_json({"error": "This exam window is closed", "window": exam_window_payload(c, exam)}, 403)
            existing_att = c.execute("SELECT * FROM attempts WHERE application_id=? AND exam_id=? ORDER BY id DESC",
                                     (a["id"], exam["id"])).fetchone()
            if existing_att and existing_att["status"] == "Submitted":
                return self.send_json({"error": "Single attempt already used — this exam allows one attempt only",
                                       "attempt_state": dict(existing_att).get("state")}, 409)
            now_iso = datetime.now().isoformat(timespec="seconds")
            chk = c.execute("SELECT * FROM checkins WHERE application_id=?", (a["id"],)).fetchone()
            if chk:
                c.execute("UPDATE checkins SET exam_id=?, roll_id=?, full_name=?, email=?, declaration=1,"
                          " hall_pin_verified=1, state=? WHERE id=?",
                          (exam["id"], a.get("roll"), data["full_name"], data.get("email", a["email"]),
                           "live" if win["state"] == "Live" else "waiting", chk["id"]))
                checkin_id, checked_at = chk["id"], chk["checked_at"]
            else:
                cur = c.execute("INSERT INTO checkins(application_id,exam_id,checked_at,roll_id,full_name,email,"
                                "declaration,hall_pin_verified,state) VALUES(?,?,?,?,?,?,1,1,?)",
                                (a["id"], exam["id"], now_iso, a.get("roll"), data["full_name"],
                                 data.get("email", a["email"]), "live" if win["state"] == "Live" else "waiting"))
                checkin_id, checked_at = cur.lastrowid, now_iso
            if existing_att:
                attempt_id = existing_att["id"]
            else:
                state0 = "live" if win["state"] == "Live" else "waiting"
                cur = c.execute("INSERT INTO attempts(exam_id,user_id,application_id,started,state) VALUES(?,?,?,?,?)",
                                (exam["id"], a["user_id"], a["id"],
                                 parse_dt(exam.get("starts_at")) or time.time(), state0))
                attempt_id = cur.lastrowid
            tok = secrets.token_urlsafe(32)
            c.execute("INSERT INTO exam_entry_sessions(token,checkin_id,application_id,exam_id,attempt_id,created)"
                      " VALUES(?,?,?,?,?,?)", (tok, checkin_id, a["id"], exam["id"], attempt_id, time.time()))
            audit(c, a["app_id"], "exam.entry", f"exam {exam['id']} pin verified"); c.commit()
            sess = entry_session(c, tok)
            return self.send_json({"entry_token": tok, "checked_at": checked_at, "app_id": a["app_id"],
                                   "roll": a.get("roll"), **waiting_payload(c, sess)})
        if path == "/api/exam/waiting-room":
            sess = entry_session(c, qs.get("entry_token") or
                                 self.headers.get("Authorization", "").replace("Bearer ", ""))
            if not sess: return self.send_json({"error": "Exam entry session required"}, 401)
            return self.send_json(waiting_payload(c, sess))
        if path == "/api/exam/paper" and method == "POST":
            sess = entry_session(c, data.get("entry_token"))
            if not sess: return self.send_json({"error": "Exam entry session required"}, 401)
            payload = waiting_payload(c, sess)
            if payload["attempt_state"] in ("submitted", "auto-submitted"):
                return self.send_json({"error": "Single attempt already submitted", **payload}, 409)
            if not payload["paper_unlocked"]:
                return self.send_json({"error": "Paper unlocks automatically at the scheduled start",
                                       **payload}, 403)
            exam = dict(c.execute("SELECT * FROM exams WHERE id=?", (sess["exam_id"],)).fetchone())
            questions = json.loads(exam["questions"])
            safe = [{k: v for k, v in q.items() if k != "answer"} for q in questions]
            return self.send_json({**payload, "questions": safe,
                                   "seconds_left": payload["window"]["seconds_left"],
                                   "shared_timer": True,
                                   "note": "One shared timer covers Section A (MCQ) + Section B (Written). "
                                           "Strict screen-lock proctoring is active."})
        if path == "/api/exam/proctor-event" and method == "POST":
            sess = entry_session(c, data.get("entry_token"))
            if not sess: return self.send_json({"error": "Exam entry session required"}, 401)
            att = dict(c.execute("SELECT * FROM attempts WHERE id=?", (sess["attempt_id"],)).fetchone())
            kind = str(data.get("kind", "event"))[:40]
            away = float(data.get("away_seconds", 0) or 0)
            leave_count = att.get("leave_count") or 0
            if kind in ("leave", "visibility_hidden", "blur", "fullscreen_exit"):
                leave_count += 1
            decision = proctor_decision(leave_count, away)
            c.execute("INSERT INTO proctor_events(attempt_id,application_id,exam_id,kind,detail,away_seconds,"
                      "leave_count,created) VALUES(?,?,?,?,?,?,?,?)",
                      (att["id"], sess["application_id"], sess["exam_id"], kind,
                       str(data.get("detail", ""))[:200], away, leave_count,
                       datetime.now().isoformat(timespec="seconds")))
            c.execute("UPDATE attempts SET leave_count=?, tab_switches=? WHERE id=?",
                      (leave_count, leave_count, att["id"]))
            result = {"logged": True, "leave_count": leave_count, **decision}
            if decision["action"] == "auto_submit" and att["status"] != "Submitted":
                exam = dict(c.execute("SELECT * FROM exams WHERE id=?", (sess["exam_id"],)).fetchone())
                answers = data.get("answers", {})
                got, total = score_mcq(json.loads(exam["questions"]), answers)
                c.execute("UPDATE attempts SET answers=?, mcq_score=?, mcq_total=?, submitted=?,"
                          " status='Submitted', state='auto-submitted', auto_reason=? WHERE id=?",
                          (json.dumps(answers), got, total,
                           datetime.now().isoformat(timespec="seconds"), decision["reason"], att["id"]))
                audit(c, str(sess["application_id"]), "exam.auto_submit", decision["reason"])
                result.update({"auto_submitted": True, "mcq_score": got, "mcq_total": total,
                               "attempt_state": "auto-submitted"})
            c.commit()
            return self.send_json(result)
        if path == "/api/admin/exam-checkins":
            u = self.require(c, HR)
            if not u: return
            return self.send_json(rows(c, "SELECT ch.*, a.app_id, u.name candidate, e.title exam FROM checkins ch"
                                          " JOIN applications a ON a.id=ch.application_id"
                                          " JOIN users u ON u.id=a.user_id"
                                          " LEFT JOIN exams e ON e.id=ch.exam_id ORDER BY ch.id DESC"))
        if path == "/api/admin/proctor-events":
            u = self.require(c, HR)
            if not u: return
            return self.send_json(rows(c, "SELECT p.*, a.app_id, u.name candidate, e.title exam"
                                          " FROM proctor_events p"
                                          " LEFT JOIN applications a ON a.id=p.application_id"
                                          " LEFT JOIN users u ON u.id=a.user_id"
                                          " LEFT JOIN exams e ON e.id=p.exam_id ORDER BY p.id DESC LIMIT 300"))
        m = re.match(r"^/api/admin/exams/(\d+)/(hall-pin|selection-mode)$", path)
        if m and method == "POST":
            u = self.require(c, HR)
            if not u: return
            if m.group(2) == "hall-pin":
                if len(str(data.get("hall_pin", ""))) < 4:
                    return self.send_json({"error": "Hall PIN must be at least 4 characters"}, 400)
                c.execute("UPDATE exams SET hall_pin=? WHERE id=?",
                          (hash_password(str(data["hall_pin"]).strip()), m.group(1)))
                audit(c, u["email"], "exam.hall_pin_set", m.group(1))
            else:
                c.execute("UPDATE exams SET selection_only=?, pass_marks=COALESCE(?,pass_marks) WHERE id=?",
                          (1 if data.get("selection_only", True) else 0, data.get("pass_marks"), m.group(1)))
                audit(c, u["email"], "exam.selection_mode", m.group(1))
            c.commit()
            return self.send_json({"ok": True})
        # ----- sequential admit cards -----
        if path == "/api/my/admit-cards":
            u = self.require(c)
            if not u: return
            out = []
            for a in rows(c, "SELECT a.*, j.title job_title, j.company FROM applications a"
                             " JOIN jobs j ON j.id=a.job_id WHERE a.user_id=? ORDER BY a.id DESC", (u["id"],)):
                out.append({"app_id": a["app_id"], "job_title": a["job_title"], "status": a["status"],
                            "admit_cards": admit_cards_for(c, {**a, "user_id": u["id"]})})
            return self.send_json(out)
        if path == "/api/guest/admit-cards" and method == "POST":
            a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            return self.send_json({"app_id": a["app_id"], "status": a["status"],
                                   "admit_cards": admit_cards_for(c, a),
                                   "note": "Admit cards unlock sequentially as you qualify each stage."})
        if path == "/api/guest/admit-card-print" and method == "POST":
            a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            stage = str(data.get("stage", "MCQ")).title()
            card = next((x for x in admit_cards_for(c, a) if x["stage"].lower() == stage.lower()), None)
            if not card: return self.send_json({"error": "Unknown admit card stage"}, 400)
            if not card["unlocked"]:
                return self.send_json({"error": card["state"], "admit_card": card}, 403)
            return self.send_text(admit_card_html(a, card))
        # ----- written portal gate + selection-only status -----
        if path in ("/api/guest/written-portal", "/api/guest/selection-status") and method == "POST":
            a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            att = c.execute("SELECT t.*, e.selection_only, e.pass_marks, e.starts_at, e.duration_min, e.title exam"
                            " FROM attempts t JOIN exams e ON e.id=t.exam_id"
                            " WHERE t.user_id=? AND t.status='Submitted' ORDER BY t.id DESC",
                            (a["user_id"],)).fetchone()
            sel_only = bool(att["selection_only"]) if att and att["selection_only"] is not None else True
            marks = ({"mcq_score": att["mcq_score"], "mcq_total": att["mcq_total"],
                      "written_marks": att["written_marks"]} if att else None)
            sel = selection_status(a["status"], sel_only, marks)
            if path == "/api/guest/selection-status":
                return self.send_json({"app_id": a["app_id"], "status": a["status"], "selection": sel})
            qualified = bool(att) and mcq_qualified(att["mcq_score"], att["mcq_total"], att["pass_marks"])
            win = (exam_window_state(att["starts_at"], att["duration_min"]) if att else None)
            return self.send_json({"app_id": a["app_id"], "written_portal_unlocked": qualified,
                                   "gate": ("MCQ qualified — written portal unlocked" if qualified else
                                            "Written portal unlocks only for MCQ-qualified candidates"),
                                   "countdown": win["countdown"] if win else None,
                                   "window_state": win["state"] if win else None,
                                   "selection": sel})
        # ----- staff authentication: unified + Google adapter + initial password -----
        if path == "/api/auth/google/config":
            return self.send_json(google_oauth_config())
        if path == "/api/auth/google" and method == "POST":
            cfg = google_oauth_config()
            if not cfg["configured"]:
                return self.send_json({"error": "Google sign-in is not configured on this deployment",
                                       **cfg}, 501)
            return self.send_json({"error": "Google credential verification adapter is configured via "
                                            "GOOGLE_CLIENT_ID but token verification must be wired to your "
                                            "Google Cloud project before production use", **cfg}, 501)
        if path == "/api/auth/unified-login" and method == "POST":
            ident = (data.get("identifier") or data.get("email") or data.get("username") or "").strip()
            pw = data.get("password", "")
            r = c.execute("SELECT * FROM users WHERE lower(email)=? OR lower(username)=?"
                          " OR lower(substr(email,1,instr(email,'@')-1))=?",
                          (ident.lower(), ident.lower(), ident.lower())).fetchone()
            if r and verify_password(pw, r["pw"]):
                if (r["status"] or "Active") != "Active":
                    return self.send_json({"error": "Account awaiting Super Admin activation"}, 403)
                tok = secrets.token_urlsafe(32)
                c.execute("INSERT INTO sessions(token,user_id,created) VALUES(?,?,?)", (tok, r["id"], time.time()))
                c.commit()
                return self.send_json({"kind": "staff", "token": tok, "user": public_user(dict(r)),
                                       "must_change_password": bool(r["must_change_password"])})
            for table, sess_table, col, kind in (("panelists", "panel_sessions", "panelist_id", "viva_panelist"),
                                                 ("examiners", "examiner_sessions", "examiner_id", "written_examiner")):
                g = c.execute(f"SELECT * FROM {table} WHERE UPPER(code)=UPPER(?)", (ident,)).fetchone()
                if g and verify_password(pw, g["passcode"]):
                    tok = secrets.token_urlsafe(32)
                    c.execute(f"INSERT INTO {sess_table}(token,{col},created) VALUES(?,?,?)",
                              (tok, g["id"], time.time())); c.commit()
                    return self.send_json({"kind": kind, "token": tok,
                                           "user": {"code": g["code"], "name": g["name"]}})
            return self.send_json({"error": "Invalid User ID/email or password"}, 401)
        if path == "/api/auth/change-password" and method == "POST":
            u = self.require(c)
            if not u: return
            if not verify_password(data.get("current_password", ""), u["pw"]):
                return self.send_json({"error": "Current password does not match"}, 401)
            if len(data.get("new_password", "")) < 8:
                return self.send_json({"error": "New password must be 8+ characters"}, 400)
            c.execute("UPDATE users SET pw=?, must_change_password=0 WHERE id=?",
                      (hash_password(data["new_password"]), u["id"]))
            audit(c, u["email"], "auth.change_password", ""); c.commit()
            return self.send_json({"ok": True, "must_change_password": False})
        if path == "/api/admin/staff-accounts" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            mobile = normalize_mobile(data.get("mobile", ""))
            if not valid_email(data.get("email", "")) or len(mobile) < 11 or not data.get("name"):
                return self.send_json({"error": "Name, valid email and registered mobile required"}, 400)
            role = data.get("role", "Employee")
            if role not in STAFF_ROLES: return self.send_json({"error": "Bad staff role"}, 400)
            username = (data.get("username") or data["email"].split("@")[0]).strip().lower()
            try:
                # newly hired staff: initial password = registered mobile, forced change on first login
                cur = c.execute("INSERT INTO users(name,email,pw,role,profile,username,mobile,must_change_password,department)"
                                " VALUES(?,?,?,?,?,?,?,?,?)",
                                (data["name"], data["email"].lower(), hash_password(mobile), role,
                                 json.dumps({"phone": mobile}), username, mobile, 1, data.get("department", "")))
                c.commit()
            except sqlite3.IntegrityError:
                return self.send_json({"error": "Email already registered"}, 409)
            audit(c, u["email"], "staff.account_create", data["email"]); c.commit()
            return self.send_json({"id": cur.lastrowid, "username": username,
                                   "note": "Initial password is the registered mobile number; "
                                           "the staff member must change it on first login."})
        # ----- organization structure + employee posting/transfer -----
        if path == "/api/org-structure":
            return self.send_json(org_tree(rows(c, "SELECT * FROM companies"),
                                           rows(c, "SELECT * FROM departments")))
        m = re.match(r"^/api/admin/employees/(\d+)/transfer$", path)
        if m and method == "POST":
            u = self.require(c, HR)
            if not u: return
            emp = c.execute("SELECT * FROM employees WHERE id=?", (m.group(1),)).fetchone()
            if not emp: return self.send_json({"error": "Employee not found"}, 404)
            emp = dict(emp)
            to_company = data.get("to_company") or emp["company"]
            to_dept = data.get("to_department") or emp["department"]
            to_desig = data.get("to_designation") or emp["designation"]
            eff = data.get("effective_date") or date.today().isoformat()
            # continuity: same employee record id — attendance, leave and payroll history stay attached
            cur = c.execute("INSERT INTO employee_transfers(employee_id,from_company,from_department,from_designation,"
                            "to_company,to_department,to_designation,effective_date,reason,approver,created)"
                            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                            (emp["id"], emp["company"], emp["department"], emp["designation"],
                             to_company, to_dept, to_desig, eff, data.get("reason", ""), u["email"],
                             datetime.now().isoformat(timespec="seconds")))
            c.execute("UPDATE employees SET company=?, department=?, designation=? WHERE id=?",
                      (to_company, to_dept, to_desig, emp["id"]))
            audit(c, u["email"], "employee.transfer",
                  f"{emp['name']}: {emp['company']}/{emp['department']} -> {to_company}/{to_dept} eff {eff}")
            c.commit()
            return self.send_json({"transfer_id": cur.lastrowid, "employee_id": emp["id"],
                                   "from": {"company": emp["company"], "department": emp["department"],
                                            "designation": emp["designation"]},
                                   "to": {"company": to_company, "department": to_dept,
                                          "designation": to_desig},
                                   "effective_date": eff, "approver": u["email"],
                                   "continuity": "Same employee record — attendance, leave and payroll history preserved."})
        m = re.match(r"^/api/employees/(\d+)/history$", path)
        if m and method == "GET":
            emp = c.execute("SELECT * FROM employees WHERE id=?", (m.group(1),)).fetchone()
            if not emp: return self.send_json({"error": "Employee not found"}, 404)
            return self.send_json({
                "employee": dict(emp),
                "transfers": rows(c, "SELECT * FROM employee_transfers WHERE employee_id=? ORDER BY id", (m.group(1),)),
                "attendance_records": c.execute("SELECT COUNT(*) FROM attendance WHERE employee_id=?", (m.group(1),)).fetchone()[0],
                "leave_records": c.execute("SELECT COUNT(*) FROM leaves WHERE employee_id=?", (m.group(1),)).fetchone()[0]})
        # ----- Master CV (reusable) vs submitted snapshot (locked) -----
        if path == "/api/cv-sections":
            return self.send_json({"sections": CV_SECTIONS,
                                   "weights": {k: v[0] for k, v in STRENGTH_RULES.items()}})
        if path == "/api/my/master-cv" and method == "GET":
            u = self.require(c)
            if not u: return
            master = json.loads(u.get("master_cv") or "{}")
            return self.send_json({"master_cv": master, "sections": CV_SECTIONS,
                                   "profile_strength": profile_strength({**master, "email": u["email"]})})
        if path == "/api/my/master-cv" and method in ("PUT", "POST"):
            u = self.require(c)
            if not u: return
            master = {**json.loads(u.get("master_cv") or "{}"), **(data.get("master_cv") or data)}
            c.execute("UPDATE users SET master_cv=? WHERE id=?", (json.dumps(master), u["id"]))
            audit(c, u["email"], "master_cv.save", ""); c.commit()
            return self.send_json({"ok": True, "master_cv": master,
                                   "profile_strength": profile_strength({**master, "email": u["email"]}),
                                   "note": "Master CV saved for future posts. Submitted snapshots unchanged."})
        if path in ("/api/guest/master-cv", "/api/guest/master-cv/save") and method == "POST":
            a = find_application_by_code_mobile(c, data.get("code") or data.get("app_id"), data.get("mobile"))
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            user = dict(c.execute("SELECT * FROM users WHERE id=?", (a["user_id"],)).fetchone())
            master = json.loads(user.get("master_cv") or "{}")
            if path.endswith("/save"):
                master = {**master, **(data.get("master_cv") or {})}
                c.execute("UPDATE users SET master_cv=? WHERE id=?", (json.dumps(master), user["id"]))
                audit(c, a["app_id"], "master_cv.save", "guest"); c.commit()
            return self.send_json({"master_cv": master, "sections": CV_SECTIONS,
                                   "profile_strength": profile_strength({**master, "email": a["email"]}),
                                   "cv_snapshot_locked": True})
        m = re.match(r"^/api/my/applications/(\d+)/cv$", path)
        if m and method in ("PUT", "POST"):
            u = self.require(c)
            if not u: return
            app_row = c.execute("SELECT * FROM applications WHERE id=? AND user_id=?",
                                (m.group(1), u["id"])).fetchone()
            if not app_row: return self.send_json({"error": "Application not found"}, 404)
            # submitted post CVs are permanently locked snapshots
            return self.send_json({"error": "Submitted CV is permanently locked and cannot be edited "
                                            "after submission. Edit your Master CV for future posts.",
                                   "cv_locked": True, "app_id": app_row["app_id"]}, 403)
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
        return self.send_json({"token": tok, "user": public_user(u),
                               "must_change_password": bool(u.get("must_change_password"))})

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
