"""Read models shared by the public, guest and exam endpoints."""
from __future__ import annotations
import json, time
from datetime import date, datetime

from .core import *  # noqa: F401,F403 - shared domain helpers
from .storage import rows, one

def find_application_by_code_mobile(c, code, mobile):
    """Guest identity = Application Code + the mobile on the application/profile."""
    r = c.execute("SELECT a.*, j.title job_title, j.company, j.department, u.name candidate, u.email, u.profile"
                  " FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id"
                  " WHERE UPPER(a.app_id)=UPPER(?) AND a.deleted_at IS NULL", ((code or "").strip(),)).fetchone()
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
                      " WHERE a.user_id=? AND a.deleted_at IS NULL ORDER BY a.id DESC", (a["user_id"],))
    circulars = [j for j in filter_jobs(rows(c, "SELECT * FROM jobs WHERE deleted_at IS NULL ORDER BY id DESC"))
                 if not j["deadline"] or j["deadline"] >= date.today().isoformat()]
    return {"app_id": a["app_id"], "candidate": a["candidate"], "job_title": a["job_title"],
            "company": a["company"], "department": a["department"], "status": a["status"],
            "roll": a.get("roll"), "exam_at": a.get("exam_at"), "created": a.get("created"),
            "pipeline": PIPELINE,
            "profile_strength": profile_strength({**master_cv, "email": a["email"]}),
            "checkin": dict(chk) if chk else None, "admit_cards": admit_cards_for(c, a),
            "notices": rows(c, "SELECT id,title,body,created FROM notices WHERE deleted_at IS NULL AND COALESCE(audience,'All') IN ('All','Candidates')"
                            " AND target_company IS NULL AND target_department IS NULL ORDER BY id DESC LIMIT 10"),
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
            "live_updates": "Live updates appear here on Refresh Status. HR may also send them to your email."}

def written_status(c, a):
    out = []
    for t in rows(c, "SELECT t.*, e.title exam FROM attempts t JOIN exams e ON e.id=t.exam_id"
                     " WHERE t.application_id=? ORDER BY t.id DESC", (a["id"],)):
        marks, remarks = t.get("written_marks"), t.get("remarks")
        if marks is None:
            em = c.execute("SELECT AVG(marks) marks, MAX(remarks) remarks FROM examiner_marks WHERE attempt_id=?",
                           (t["id"],)).fetchone()
            if em["marks"] is not None: marks, remarks = em["marks"], em["remarks"]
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
    done = c.execute("SELECT COUNT(*) FROM attempts WHERE application_id=? AND status='Submitted'",
                     (a["id"],)).fetchone()[0] > 0
    # the exam set for this post gives the venue, length and marks; without one, the date HR gave is shown
    ex = one(c, "SELECT * FROM exams WHERE job_id=? AND deleted_at IS NULL ORDER BY id DESC LIMIT 1", (a["job_id"],)) if a.get("job_id") else None
    more = {"venue": ex["venue"]} if ex and ex.get("venue") else {}
    cards = sequential_admit_cards(a["status"], a.get("roll"), (ex or {}).get("starts_at") or a.get("exam_at"), mcq_done=done, **more)
    marks = sum(float(q.get("marks") or 0) for q in json.loads(ex["questions"] or "[]")) if ex else 0
    return [{**k, "duration_min": ex["duration_min"] if ex else None, "total_marks": marks or None} for k in cards]

def interview_clashes(c, new: dict, gap_min: int = 60) -> list[str]:
    """Scheduled interviews within ``gap_min`` minutes that share the candidate or an interviewer."""
    try: at = datetime.fromisoformat(str(new.get("at")))
    except ValueError: return []
    names = lambda s: {x.strip().casefold() for x in str(s or "").split(",") if x.strip()}  # noqa: E731
    out = []
    for r in rows(c, "SELECT i.*,a.user_id,u.name,(SELECT user_id FROM applications WHERE id=?) new_user FROM interviews i JOIN applications a ON a.id=i.application_id"
                     " JOIN users u ON u.id=a.user_id WHERE COALESCE(i.status,'Scheduled')='Scheduled' AND substr(i.at,1,10)=?", (new.get("application_id"), at.date().isoformat())):
        try: near = abs((datetime.fromisoformat(r["at"]) - at).total_seconds()) < gap_min * 60
        except ValueError: continue
        if near and (r["user_id"] == r["new_user"] or names(r["panel"]) & names(new.get("panel"))): out.append(f"{r['at'][11:16]} {r['name']} ({r['panel'] or '-'})")
    return out

def demo_active(c) -> bool:
    """True while the fictional demo accounts can still sign in. Pages and prints then carry a demo label."""
    return c.execute("SELECT 1 FROM users WHERE email IN ('candidate@example.com','employee@truenorthdigital.tech') AND deleted_at IS NULL"
                     " AND COALESCE(status,'Active')='Active' LIMIT 1").fetchone() is not None

def find_application_by_roll_mobile(c, roll, mobile):
    r = c.execute("SELECT a.*, j.title job_title, j.company, j.department, u.name candidate, u.email, u.profile"
                  " FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id"
                  " WHERE UPPER(a.roll)=UPPER(?) AND a.deleted_at IS NULL", ((roll or "").strip(),)).fetchone()
    if not r: return None
    a = dict(r); cv = json.loads(a.get("cv") or "{}"); prof = json.loads(a.get("profile") or "{}")
    known = {normalize_mobile(cv.get("phone", "")), normalize_mobile(prof.get("phone", ""))}
    return a if normalize_mobile(mobile) and normalize_mobile(mobile) in known else None

def entry_session(c, token):
    if not token: return None
    r = c.execute("SELECT * FROM exam_entry_sessions WHERE token=? AND created>=?", (token, time.time() - 86400)).fetchone()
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
            "department": u.get("department") or "", "username": u.get("username") or "",
            "totp_enabled": bool(json.loads(u.get("profile") or "{}").get("totp_enabled")),
            "profile": {k: v for k, v in json.loads(u.get("profile") or "{}").items() if not k.startswith("totp")}}
