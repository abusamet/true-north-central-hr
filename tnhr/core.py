"""Pure domain helpers: pipeline, exams, scoring, attendance maths, permissions.

Nothing in this module touches the database or the network, so every function is unit-testable.
"""
from __future__ import annotations
import base64 as _b64, csv, hashlib, hmac, html, io, json, math as _math, os, re, secrets
import struct as _struct, time
from datetime import date, datetime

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
    """Google sign-in works only with the owner's own client ID, secret and public address."""
    need = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "TNHR_PUBLIC_URL")
    missing = [k for k in need if not os.environ.get(k, "").strip()]
    return {"configured": not missing, "provider": "google", "missing": missing,
            "note": ("Google sign-in is set up. It works for people who already have an account here." if not missing else
                     "Google sign-in is not configured on this deployment. Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and "
                     "TNHR_PUBLIC_URL, and register the redirect address in Google Cloud Console. Password sign-in works without it.")}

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

def esc(x):
    return html.escape(str(x if x is not None else ""))
def table_html(recs, fields):
    if not recs: return "<p>No records.</p>"
    return "<table><tr>"+"".join(f"<th>{esc(f)}</th>" for f in fields)+"</tr>"+"".join(
        "<tr>"+"".join(f"<td>{esc(r.get(f,''))}</td>" for f in fields)+"</tr>" for r in recs)+"</table>"
def csv_safe(v):
    """Stop spreadsheet formula injection: text that starts like a formula gets a leading apostrophe."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v
def to_csv(rows: list[dict], fields: list[str]) -> str:
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    for r in rows: w.writerow({k: csv_safe(v) for k, v in r.items()})
    return buf.getvalue()


# ---------- v0.4 staff suite: pure helpers ----------
STAFF_PERMISSIONS = {
    "Super Admin": ["*"],
    "HR Admin": ["dashboard","employees","attendance","leave","payroll","pipeline","exams","viva","onboarding","notices","reports","settings","hrms","automation","self"],
    "HR": ["dashboard","employees","attendance","leave","payroll","pipeline","exams","viva","onboarding","notices","reports","settings","hrms","automation","self"],
    "Dept Head": ["dashboard","employees","attendance","leave","pipeline","notices","reports","hrms","self"],
    "Finance": ["dashboard","payroll","reports","notices","self"],  # plus expense/loan records, see hrms routes
    "Employee": ["dashboard","notices","self"],
}
def can_access(role: str, module: str) -> bool:
    perms = STAFF_PERMISSIONS.get(role, [])
    return "*" in perms or module in perms
def haversine_m(lat1, lng1, lat2, lng2) -> float:
    R = 6371000.0
    p1, p2 = _math.radians(float(lat1)), _math.radians(float(lat2))
    dp = _math.radians(float(lat2)-float(lat1)); dl = _math.radians(float(lng2)-float(lng1))
    a = _math.sin(dp/2)**2 + _math.cos(p1)*_math.cos(p2)*_math.sin(dl/2)**2
    return 2*R*_math.asin(_math.sqrt(a))
def geofence_check(lat, lng, office_lat, office_lng, radius_m) -> dict:
    if lat is None or lng is None:
        return {"ok": False, "distance_m": None, "reason": "location unavailable"}
    d = haversine_m(lat, lng, office_lat, office_lng)
    return {"ok": d <= float(radius_m), "distance_m": round(d, 1), "radius_m": float(radius_m)}
def qr_attendance_token(company: str, day: str, secret: str) -> str:
    sig = hmac.new(secret.encode(), f"{company}|{day}".encode(), hashlib.sha256).hexdigest()[:12].upper()
    return f"TNQR-{day.replace('-','')}-{sig}"
def verify_qr_token(token: str, company: str, day: str, secret: str) -> bool:
    return hmac.compare_digest((token or "").strip().upper(), qr_attendance_token(company, day, secret))
def _mins(t):
    if not t: return None
    p = str(t).split(":"); return int(p[0])*60 + int(p[1])
def attendance_flags(check_in, check_out, shift_start="09:00", shift_end="18:00", grace_min=15) -> dict:
    ci, co, ss, se = _mins(check_in), _mins(check_out), _mins(shift_start), _mins(shift_end)
    if se <= ss:  # night shift crosses midnight
        se += 1440
        if ci is not None and ci < ss - 720: ci += 1440
        if co is not None and co < ss: co += 1440
    late = max(0, ci - ss - grace_min) if ci is not None else 0
    early = max(0, se - co) if co is not None else 0
    overtime = max(0, co - se) if co is not None else 0
    worked = max(0, co - ci) if (ci is not None and co is not None) else 0
    return {"late_min": late, "is_late": late > 0, "early_leave_min": early,
            "overtime_min": overtime, "worked_min": worked}
def is_weekly_off(day: str, weekly_off: str = "Friday") -> bool:
    try: return date.fromisoformat(day).strftime("%A") == weekly_off
    except Exception: return False
LEAVE_ENTITLEMENT = {"Casual": 10, "Sick": 14, "Annual": 15, "Earned": 15, "Maternity": 120}
LEAVE_KINDS = ("Casual", "Sick", "Annual", "Maternity", "Unpaid")
def leave_balance(kind: str, used: int, accrued_extra: int = 0) -> dict:
    total = LEAVE_ENTITLEMENT.get(kind, 10) + accrued_extra
    return {"kind": kind, "entitlement": total, "used": used, "remaining": max(0, total-used)}
def emi_schedule(principal: float, months: int) -> list:
    months = max(1, int(months)); emi = round(float(principal)/months, 2)
    return [{"installment": i+1, "amount": emi} for i in range(months)]
def final_settlement(basic: float, notice_days: int, served_days: int, leave_remaining: int = 0) -> dict:
    daily = float(basic)/30.0
    shortfall = max(0, notice_days-served_days)
    return {"daily_rate": round(daily,2), "notice_shortfall_days": shortfall,
            "notice_deduction": round(daily*shortfall,2),
            "leave_encashment": round(daily*leave_remaining,2),
            "net": round(daily*leave_remaining - daily*shortfall,2)}
def next_run_at(last_run_ts: float, interval_min: int) -> float:
    return (last_run_ts or 0) + max(1,int(interval_min))*60
def job_due(last_run_ts, interval_min: int, now_ts: float, enabled: bool = True) -> bool:
    return bool(enabled) and now_ts >= next_run_at(last_run_ts or 0, interval_min)
def expiry_alert_level(days_left: int):
    for d in (1,7,30):
        if days_left <= d: return d
    return None


# ---------- research + improvement helpers ----------
_MATCH_STOP = frozenset("and the for with from years year experience related strong good preferred basics required "
                        "must have minimum any other our your who are will able should".split())
def match_score(cv: dict, job: dict) -> dict:
    text = set(re.findall(r"[a-z]{3,}", " ".join(str(cv.get(k,"")) for k in
        ("skills","education","experience","designation","training","career_objective")).lower()))
    req = (str(job.get("requirements","")) + " " + str(job.get("title",""))).lower()
    words = [w for w in re.findall(r"[a-z]{3,}", req) if w not in _MATCH_STOP]
    uniq = sorted(set(words)); hit = [w for w in uniq if w in text]
    score = round(100*len(hit)/len(uniq)) if uniq else 0
    return {"score": score, "matched": hit, "missing": [w for w in uniq if w not in hit],
            "matched_count": len(hit), "total": len(uniq),
            "note": "HR-assist only — never auto-rejects a candidate."}
def duplicate_application(existing: list, email: str, mobile: str, nid: str = "") -> dict:
    reasons = []
    for a in existing:
        cv = a.get("cv") if isinstance(a.get("cv"), dict) else json.loads(a.get("cv") or "{}")
        if email and (a.get("email","").lower() == email.lower()): reasons.append("same email")
        if mobile and normalize_mobile(cv.get("phone","")) == normalize_mobile(mobile): reasons.append("same mobile")
        if nid and cv.get("nid") and hashlib.sha256(str(cv["nid"]).encode()).hexdigest() == hashlib.sha256(str(nid).encode()).hexdigest():
            reasons.append("same NID")
    return {"duplicate": bool(reasons), "reasons": sorted(set(reasons))}
def merit_score(profile: float, mcq: float, written: float, viva: float, weights=None) -> float:
    w = weights or {"profile": .2, "mcq": .3, "written": .3, "viva": .2}
    return round(profile*w["profile"] + mcq*w["mcq"] + written*w["written"] + viva*w["viva"], 2)
def examiner_payment(copies: int, rate: float) -> dict:
    return {"copies": copies, "rate_per_copy": rate, "total": round(copies*rate, 2)}
def needs_third_examiner(marks: list, threshold: float = 20) -> bool:
    return len(marks) >= 2 and (max(marks) - min(marks)) >= threshold
def totp_secret() -> str:
    return _b64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
def totp_code(secret_b32: str, at: float | None = None, digits: int = 6) -> str:
    key = _b64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8))
    counter = int((at or time.time()) // 30)
    digest = hmac.new(key, _struct.pack(">Q", counter), hashlib.sha1).digest()
    off = digest[-1] & 0x0F
    code = (_struct.unpack(">I", digest[off:off+4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code).zfill(digits)
def verify_totp(secret_b32: str, code: str, at: float | None = None) -> bool:
    now = at or time.time()
    return any(hmac.compare_digest(totp_code(secret_b32, now + d*30), str(code).strip()) for d in (-1, 0, 1))
_RATE = {}
def rate_limited(key: str, limit: int = 10, window: int = 300, now: float | None = None) -> bool:
    now = now or time.time()
    hits = [t for t in _RATE.get(key, []) if now - t < window]
    hits.append(now); _RATE[key] = hits
    return len(hits) > limit
def ics_event(title, start_iso, venue=""):
    dt = str(start_iso).replace("-", "").replace(":", "").replace(" ", "T")[:15]
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//True North Central HR//EN\r\nBEGIN:VEVENT\r\n"
            f"UID:{secrets.token_hex(8)}@truenorthdigital.tech\r\nDTSTART:{dt}\r\nSUMMARY:{title}\r\nLOCATION:{venue}\r\n"
            "END:VEVENT\r\nEND:VCALENDAR\r\n")
