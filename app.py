#!/usr/bin/env python3
# Copyright (c) 2026 Abu Samet Ibna Haque. All rights reserved.
"""True North Central HR — original central HR & career portal (sandbox).

Zero-install Python 3.11+ stdlib full-stack: http.server + SQLite.
Run: python3 app.py  ->  http://127.0.0.1:8801

Domain code lives in the ``tnhr`` package; this file is the HTTP layer and entry point.
Helpers are re-exported here so ``app.<helper>`` keeps working.
"""
from __future__ import annotations
import csv, hashlib, html, hmac, io, json, os, re, secrets, sqlite3, time
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from tnhr.core import *      # noqa: F401,F403
from tnhr.core import _RATE, _mins  # noqa: F401
from tnhr.printing import *  # noqa: F401,F403
from tnhr.storage import *   # noqa: F401,F403
from tnhr.queries import *   # noqa: F401,F403

PORT = int(os.environ.get("TNHR_PORT", "8801"))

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
        data = self.body_json() if method in ("POST", "PUT", "DELETE") else {}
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
                if rate_limited("login-fail:" + ident, 10):
                    return self.send_json({"error": "Too many failed login attempts, try later"}, 429)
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
            out = filter_jobs(jobs, qs.get("q", ""), qs.get("department", ""), qs.get("location", ""), qs.get("type", ""))
            if qs.get("company"): out = [j for j in out if j["company"] == qs["company"]]
            out = [j for j in out if not j["deadline"] or j["deadline"] >= date.today().isoformat()]
            if qs.get("sort") == "deadline": out.sort(key=lambda j: j["deadline"] or "9999")
            elif qs.get("sort") == "title": out.sort(key=lambda j: j["title"])
            for j in out: j["share_url"] = f"/job/{j['id']}"
            return self.send_json(out)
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
            if job["deadline"] and job["deadline"] < date.today().isoformat():
                c.execute("UPDATE jobs SET status='Closed' WHERE id=?", (job["id"],)); c.commit()
                return self.send_json({"error": "Circular expired and auto-closed; applications no longer accepted"}, 410)
            if c.execute("SELECT id FROM applications WHERE job_id=? AND user_id=?", (job["id"], u["id"])).fetchone():
                return self.send_json({"error": "Already applied to this job"}, 409)
            seq = c.execute("SELECT COUNT(*) FROM applications").fetchone()[0] + 1
            app_id = make_application_id(seq)
            master = json.loads(u.get("master_cv") or "{}")
            snapshot = {**master, **(data.get("cv") or {})}  # submitted post CV snapshot — permanently locked
            existing = rows(c, "SELECT a.cv,u.email FROM applications a JOIN users u ON u.id=a.user_id WHERE a.job_id=?", (job["id"],))
            dup = duplicate_application(existing, u["email"], snapshot.get("phone",""), snapshot.get("nid",""))
            if dup["duplicate"] and not data.get("confirm_duplicate"):
                return self.send_json({"error": "Possible duplicate application detected", **dup}, 409)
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
        if self.staff_dispatch(method, path, qs, c, data): return
        return self.send_json({"error": "Not found: " + path}, 404)

    # ---------- v0.4 staff workspace ----------
    def staff_guard(self, c, module):
        u = self.current_user(c)
        if not u: self.send_json({"error": "Login required"}, 401); return None
        if not can_access(u["role"], module):
            self.send_json({"error": f"Forbidden: {u['role']} cannot access {module}"}, 403); return None
        return u
    def my_employee(self, c, u):
        r = c.execute("SELECT * FROM employees WHERE user_id=? OR lower(email)=?", (u["id"], u["email"].lower())).fetchone()
        return dict(r) if r else None
    def shift_for(self, c, emp):
        if emp and emp.get("shift_id"):
            r = c.execute("SELECT * FROM shifts WHERE id=?", (emp["shift_id"],)).fetchone()
            if r: return dict(r)
        r = c.execute("SELECT * FROM shifts ORDER BY id LIMIT 1").fetchone()
        return dict(r) if r else {"start": get_setting(c,"shift_start"), "end": get_setting(c,"shift_end"),
                                   "grace_min": int(get_setting(c,"grace_min",15)), "weekly_off": get_setting(c,"weekly_off")}
    def record_attendance(self, c, emp, day, action, when=None, source="manual", lat=None, lng=None, geo=None):
        shift = self.shift_for(c, emp)
        now_t = when or datetime.now().strftime("%H:%M:%S")
        r = c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], day)).fetchone()
        if action == "out":
            if not r:
                c.execute("INSERT INTO attendance(employee_id,day,check_out,status,source) VALUES(?,?,?,'Present',?)",
                          (emp["id"], day, now_t, source))
            else:
                c.execute("UPDATE attendance SET check_out=?,source=? WHERE id=?", (now_t, source, r["id"]))
        else:
            if not r:
                c.execute("INSERT INTO attendance(employee_id,day,check_in,status,source,lat,lng,geofence_ok) VALUES(?,?,?,'Present',?,?,?,?)",
                          (emp["id"], day, now_t, source, lat, lng, (1 if geo and geo["ok"] else 0 if geo else None)))
        r = dict(c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], day)).fetchone())
        f = attendance_flags(r.get("check_in"), r.get("check_out"), shift["start"], shift["end"], int(shift["grace_min"]))
        flags = ",".join([k for k,v in [("late",f["is_late"]),("early-leave",f["early_leave_min"]>0 and bool(r.get("check_out"))),
                                        ("overtime",f["overtime_min"]>0)] if v])
        c.execute("UPDATE attendance SET late_min=?,overtime_min=?,early_leave_min=?,flags=? WHERE id=?",
                  (f["late_min"], f["overtime_min"], f["early_leave_min"], flags, r["id"]))
        return {**r, **f, "flags": flags}
    def month_pack_data(self, c, month):
        like = month + "%"
        def one(sql, a=(like,)):
            r = c.execute(sql, a).fetchone(); return r[0] if r and r[0] is not None else 0
        headcount = c.execute("SELECT COUNT(*) FROM employees WHERE COALESCE(status,'Active')='Active'").fetchone()[0]
        joined = one("SELECT COUNT(*) FROM employees WHERE joined LIKE ?")
        exited = c.execute("SELECT COUNT(*) FROM employees WHERE status='Exited'").fetchone()[0]
        present = one("SELECT COUNT(*) FROM attendance WHERE day LIKE ? AND check_in IS NOT NULL")
        absent = one("SELECT COUNT(*) FROM attendance WHERE day LIKE ? AND status='Absent'")
        late = one("SELECT COUNT(*) FROM attendance WHERE day LIKE ? AND late_min>0")
        workdays = max(1, present + absent)
        leave_taken = one("SELECT COALESCE(SUM(days),0) FROM leaves WHERE status='Approved' AND start LIKE ?")
        run = c.execute("SELECT * FROM payroll_runs WHERE month=?", (month,)).fetchone()
        pay_total = paid = unpaid = 0
        if run:
            pay_total = run["total"]
            paid = c.execute("SELECT COALESCE(SUM(net),0) FROM payroll_items WHERE run_id=? AND status='Paid'", (run["id"],)).fetchone()[0]
            unpaid = c.execute("SELECT COALESCE(SUM(net),0) FROM payroll_items WHERE run_id=? AND status!='Paid'", (run["id"],)).fetchone()[0]
        funnel = {r["status"]: r["n"] for r in rows(c, "SELECT status,COUNT(*) n FROM applications GROUP BY status")}
        exams = one("SELECT COUNT(*) FROM attempts WHERE submitted LIKE ?")
        viva = c.execute("SELECT COUNT(*) FROM viva_sessions WHERE score IS NOT NULL").fetchone()[0]
        expenses = c.execute("SELECT COALESCE(SUM(CAST(json_extract(data,'$.amount') AS REAL)),0) FROM hr_records WHERE kind='expense' AND status IN ('Approved','Reimbursed')").fetchone()[0]
        loans = c.execute("SELECT COALESCE(SUM(CAST(json_extract(data,'$.amount') AS REAL)),0) FROM hr_records WHERE kind='loan' AND status='Approved'").fetchone()[0]
        nxt = (date.fromisoformat(month+"-01") + timedelta(days=32)).replace(day=1)
        expiries = []
        for r in rows(c, "SELECT * FROM hr_records WHERE kind='document'"):
            d = json.loads(r["data"] or "{}")
            if d.get("expiry") and month <= d["expiry"][:7] <= nxt.isoformat()[:7]:
                expiries.append({"title": r["title"], "expiry": d["expiry"], "employee_id": r["employee_id"]})
        auto = one("SELECT COUNT(*) FROM automation_logs WHERE created LIKE ?")
        return {"month": month, "headcount": headcount, "joined": joined, "exited": exited,
                "attendance_present": present, "attendance_absent": absent, "late_total": late,
                "attendance_percent": round(100*present/workdays, 1), "leave_taken_days": leave_taken,
                "payroll_total": pay_total, "payroll_paid": paid, "payroll_unpaid": unpaid,
                "recruitment_funnel": funnel, "hires": funnel.get("Hired", 0),
                "exam_attempts": exams, "viva_scored": viva, "expenses_approved": expenses,
                "loans_approved": loans, "document_expiries": expiries, "automation_actions": auto}
    def run_automation_job(self, c, name, actor="automation"):
        today = date.today(); now = datetime.now(); detail = []
        def log(action, d=""):
            auto_log(c, name, action, d); detail.append(f"{action}: {d}")
        if name == "auto-absent":
            cutoff = get_setting(c, "absent_cutoff", "11:00")
            if now.strftime("%H:%M") >= cutoff or True:
                for e in rows(c, "SELECT * FROM employees WHERE COALESCE(status,'Active')='Active'"):
                    if is_weekly_off(today.isoformat(), e.get("weekly_off") or get_setting(c,"weekly_off")): continue
                    if c.execute("SELECT 1 FROM leaves WHERE employee_id=? AND status='Approved' AND start<=? AND end>=?",
                                 (e["id"], today.isoformat(), today.isoformat())).fetchone(): continue
                    if not c.execute("SELECT 1 FROM attendance WHERE employee_id=? AND day=?", (e["id"], today.isoformat())).fetchone():
                        c.execute("INSERT INTO attendance(employee_id,day,status,source,flags) VALUES(?,?,'Absent','auto','auto-absent')",
                                  (e["id"], today.isoformat())); log("absent-marked", e["name"])
        elif name == "auto-checkout":
            buf = int(get_setting(c, "auto_checkout_buffer_min", 60))
            for a in rows(c, "SELECT a.*,e.name FROM attendance a JOIN employees e ON e.id=a.employee_id WHERE a.day=? AND a.check_in IS NOT NULL AND a.check_out IS NULL", (today.isoformat(),)):
                shift = self.shift_for(c, {"shift_id": None})
                out_t = f"{(_mins(shift['end'])+buf)//60:02d}:{(_mins(shift['end'])+buf)%60:02d}:00"
                c.execute("UPDATE attendance SET check_out=?,flags=COALESCE(flags,'')||',auto-checkout',source='auto' WHERE id=?", (out_t, a["id"]))
                log("auto-checkout", a["name"])
        elif name == "leave-accrual":
            cur = int(get_setting(c, "leave_accrual_extra", 0)) + int(get_setting(c, "leave_accrual_per_month", 1))
            c.execute("INSERT INTO settings(k,v) VALUES('leave_accrual_extra',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (str(cur),))
            log("accrued", f"+{get_setting(c,'leave_accrual_per_month')} day(s), extra={cur}")
        elif name == "document-expiry-alerts":
            for r in rows(c, "SELECT * FROM hr_records WHERE kind='document'"):
                d = json.loads(r["data"] or "{}")
                if d.get("expiry"):
                    days = (date.fromisoformat(d["expiry"]) - today).days
                    lvl = expiry_alert_level(days)
                    if lvl and days >= 0:
                        queue_outbox(c, "email", "hr@truenorthdigital.tech", f"Document expiry in {days} day(s)",
                                     f"{r['title']} expires {d['expiry']}"); log("expiry-alert", f"{r['title']} {days}d")
        elif name == "birthday-anniversary":
            for e in rows(c, "SELECT * FROM employees WHERE COALESCE(status,'Active')='Active'"):
                if e.get("dob") and e["dob"][5:] == today.isoformat()[5:]:
                    c.execute("INSERT INTO notices(title,body,audience,created) VALUES(?,?,?,?)",
                              (f"Happy Birthday {e['name']}!", "Warm wishes from True North Central HR.", "All", now.isoformat(timespec="seconds")))
                    log("birthday", e["name"])
                if e.get("joined") and e["joined"][5:] == today.isoformat()[5:] and e["joined"][:4] != str(today.year):
                    log("anniversary", e["name"])
                    queue_outbox(c, "email", e["email"], "Work anniversary", f"Congratulations {e['name']}!")
        elif name == "exam-window-monitor":
            for e in rows(c, "SELECT * FROM exams WHERE status='Published'"):
                st = exam_window_state(e.get("starts_at"), e["duration_min"] or 60)
                log("exam-state", f"{e['title']}: {st}")
                if st == "closed" and not e.get("results_published"):
                    queue_outbox(c, "email", "hr@truenorthdigital.tech", "Publish exam results", e["title"])
        elif name == "admit-card-auto-issue":
            if rule_enabled(c, "application.shortlisted", "issue_admit_card"):
                for a in rows(c, "SELECT * FROM applications WHERE status IN ('Shortlisted','Exam') AND roll IS NULL"):
                    c.execute("UPDATE applications SET roll=? WHERE id=?", (make_roll(a["id"]), a["id"])); log("admit-issued", a["app_id"])
        elif name == "onboarding-token-auto-issue":
            if rule_enabled(c, "offer.accepted", "issue_onboarding_token"):
                for o in rows(c, "SELECT * FROM onboardings WHERE offer_decision='Accepted'"):
                    log("onboarding-ready", f"application {o['application_id']} token {o['token']}")
        elif name == "payroll-reminder":
            month = today.strftime("%Y-%m")
            if not c.execute("SELECT 1 FROM payroll_runs WHERE month=?", (month,)).fetchone():
                queue_outbox(c, "email", "finance@truenorthdigital.tech", "Payroll reminder", f"Generate {month} payroll run")
                log("payroll-reminder", month)
            else: log("payroll-ok", month)
        elif name == "late-summary":
            lates = rows(c, "SELECT e.name,e.department,a.late_min FROM attendance a JOIN employees e ON e.id=a.employee_id WHERE a.day=? AND a.late_min>0", (today.isoformat(),))
            for l in lates: log("late", f"{l['name']} ({l['department']}) {l['late_min']}m")
            if lates: queue_outbox(c, "email", "head@truenorthdigital.tech", "Late summary", json.dumps(lates))
        elif name in ("probation-alerts", "contract-expiry-alerts"):
            col = "probation_end" if name == "probation-alerts" else "contract_end"
            for e in rows(c, f"SELECT * FROM employees WHERE {col} IS NOT NULL"):
                days = (date.fromisoformat(e[col]) - today).days
                if 0 <= days <= 30:
                    queue_outbox(c, "email", "hr@truenorthdigital.tech", f"{col} in {days} day(s)", e["name"]); log(col, f"{e['name']} {days}d")
        elif name == "month-end-pack":
            month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m") if today.day <= 3 else today.strftime("%Y-%m")
            data = self.month_pack_data(c, month)
            c.execute("INSERT INTO month_packs(month,data,created,created_by) VALUES(?,?,?,?) ON CONFLICT(month) DO UPDATE SET data=excluded.data,created=excluded.created",
                      (month, json.dumps(data), now.isoformat(timespec="seconds"), actor))
            log("pack-generated", month)
        else:
            return None
        c.execute("UPDATE automation_jobs SET last_run=?,last_status='ok',last_detail=? WHERE name=?",
                  (time.time(), "; ".join(detail)[:500], name))
        audit(c, actor, "automation." + name, "; ".join(detail)[:300]); c.commit()
        return {"job": name, "actions": detail}
    # ----- Admin AI Assistant -----
    def ai_answer(self, c, u, q):
        ql = (q or "").lower(); today = date.today().isoformat(); month = today[:7]
        pack = self.month_pack_data(c, month)
        def has(*words): return any(w in ql for w in words)
        # actions first (confirmation handled by caller flag)
        action = None
        if has("approve leave","leave approve","chuti approve","ছুটি অনুমোদন"):
            lv = c.execute("SELECT l.id,e.name FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE l.status='Pending' ORDER BY l.id LIMIT 1").fetchone()
            action = {"type":"approve_leave","leave_id":lv["id"] if lv else None,
                      "label":f"Approve leave #{lv['id']} ({lv['name']})" if lv else "No pending leave"}
        elif has("publish notice","notice dao","notice publish","নোটিশ"):
            action = {"type":"publish_notice","label":"Publish notice from chat text","text":q}
        elif has("month pack","month-end","mas sesh","মাস শেষ"):
            action = {"type":"generate_month_pack","label":f"Generate month-end pack {month}","month":month}
        elif has("run automation","automation chalao","job run"):
            job = next((j["name"] for j in rows(c,"SELECT name FROM automation_jobs") if j["name"] in ql), "auto-absent")
            action = {"type":"run_job","label":f"Run automation job {job}","job":job}
        elif has("shortlist"):
            a = c.execute("SELECT id,app_id FROM applications WHERE status='Applied' ORDER BY id LIMIT 1").fetchone()
            action = {"type":"shortlist","application_id":a["id"] if a else None,
                      "label":f"Shortlist {a['app_id']}" if a else "No Applied candidate"}
        if action:
            return {"intent":"action","answer":f"I can do this: {action['label']}. Confirm to execute (audit-logged).",
                    "action":action,"needs_confirmation":True}
        if has("headcount","employee koy","koyjon","কর্মী","staff count"):
            return {"intent":"headcount","answer":f"Headcount: {pack['headcount']} active employees ({pack['joined']} joined this month, {pack['exited']} exited)."}
        if has("late","deri","দেরি"):
            lates = rows(c,"SELECT e.name,a.late_min FROM attendance a JOIN employees e ON e.id=a.employee_id WHERE a.day=? AND a.late_min>0",(today,))
            return {"intent":"late","answer":("Late today: "+", ".join(f"{x['name']} ({x['late_min']}m)" for x in lates)) if lates else "Nobody is late today."}
        if has("absent","onuposthit","অনুপস্থিত"):
            ab = rows(c,"SELECT e.name FROM attendance a JOIN employees e ON e.id=a.employee_id WHERE a.day=? AND a.status='Absent'",(today,))
            return {"intent":"absent","answer":("Absent today: "+", ".join(x["name"] for x in ab)) if ab else "No absences marked today."}
        if has("attendance","uposthiti","উপস্থিতি","present"):
            return {"intent":"attendance","answer":f"Attendance {month}: {pack['attendance_percent']}% · present records {pack['attendance_present']} · absent {pack['attendance_absent']} · late {pack['late_total']}."}
        if has("leave","chuti","ছুটি"):
            pend = rows(c,"SELECT l.id,e.name,l.kind,l.start,l.end FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE l.status='Pending'")
            return {"intent":"leave","answer":f"{len(pend)} leave request(s) pending"+(": "+", ".join(f"#{x['id']} {x['name']} {x['kind']} {x['start']}→{x['end']}" for x in pend) if pend else ".")+f" Leave taken this month: {pack['leave_taken_days']} day(s)."}
        if has("payroll","salary","beton","বেতন"):
            return {"intent":"payroll","answer":f"Payroll {month}: total BDT {pack['payroll_total']:,.0f} · paid BDT {pack['payroll_paid']:,.0f} · unpaid BDT {pack['payroll_unpaid']:,.0f}."}
        if has("funnel","recruitment","candidate","hiring"):
            return {"intent":"funnel","answer":"Recruitment funnel: "+", ".join(f"{k} {v}" for k,v in pack["recruitment_funnel"].items())+f". Hires: {pack['hires']}."}
        if has("top candidate","best candidate","match"):
            apps = rows(c,"SELECT a.*,j.title job_title,j.requirements,u.name candidate,u.email FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id")
            scored = []
            for a in apps:
                cv = json.loads(a["cv"] or "{}")
                scored.append((match_score(cv,{"title":a["job_title"],"requirements":a["requirements"]})["score"],
                               profile_strength({**cv,"email":a["email"]})["score"], a["candidate"], a["app_id"]))
            scored.sort(reverse=True)
            return {"intent":"top_candidates","answer":"Top candidates: "+", ".join(f"{n} ({aid}) match {m} profile {p}" for m,p,n,aid in scored[:5])}
        if has("exam","result","viva"):
            return {"intent":"exam","answer":f"Exam attempts this month: {pack['exam_attempts']} · viva scored: {pack['viva_scored']}."}
        if has("expir","document","nid","passport"):
            ex = pack["document_expiries"]
            return {"intent":"expiries","answer":("Document expiries soon: "+", ".join(f"{x['title']} {x['expiry']}" for x in ex)) if ex else "No document expiries this/next month."}
        if has("expense","loan","khoroch"):
            return {"intent":"finance","answer":f"Approved expenses: BDT {pack['expenses_approved']:,.0f} · approved loans: BDT {pack['loans_approved']:,.0f}."}
        if has("automation","job log"):
            logs = rows(c,"SELECT * FROM automation_logs ORDER BY id DESC LIMIT 5")
            return {"intent":"automation","answer":f"Automation actions this month: {pack['automation_actions']}. Latest: "+", ".join(f"{l['job']}/{l['action']}" for l in logs)}
        if has("insight","analysis","report","bishleshon","বিশ্লেষণ","anomaly","risk"):
            return {"intent":"insights","answer":self.ai_insights(c)["summary"],"insights":self.ai_insights(c)}
        return {"intent":"help","answer":"Ask me about headcount, attendance, late/absent list, pending leave, payroll, recruitment funnel, top candidates, exam results, document expiries, expenses/loans, automation — or ask me to approve leave, publish a notice, generate the month pack, run a job, or shortlist a candidate (I will ask for confirmation)."}
    def ai_insights(self, c):
        month = date.today().strftime("%Y-%m"); pack = self.month_pack_data(c, month)
        anomalies = []
        if pack["attendance_absent"] >= 3: anomalies.append(f"Absent spike: {pack['attendance_absent']} absences this month")
        if pack["late_total"] >= 5: anomalies.append(f"Late trend: {pack['late_total']} late arrivals this month")
        funnel = pack["recruitment_funnel"]
        bottleneck = max(funnel, key=funnel.get) if funnel else None
        if bottleneck and funnel[bottleneck] >= 3: anomalies.append(f"Hiring bottleneck at {bottleneck} stage ({funnel[bottleneck]} candidates)")
        exited = pack["exited"]
        if exited: anomalies.append(f"Attrition signal: {exited} exited employee(s) on record")
        recs = []
        if pack["payroll_unpaid"] > 0: recs.append("Payroll has unpaid items — Finance should clear them before month end.")
        if pack["document_expiries"]: recs.append("Renew expiring documents listed in the month pack.")
        if not anomalies: recs.append("No anomalies detected; keep weekly automation reviews on.")
        summary = (f"Monthly insights {month}: headcount {pack['headcount']}, attendance {pack['attendance_percent']}%, "
                   f"late {pack['late_total']}, absent {pack['attendance_absent']}, hires {pack['hires']}. "
                   + ("Anomalies: "+"; ".join(anomalies)+". " if anomalies else "No anomalies. ")
                   + "Recommendations: "+"; ".join(recs))
        return {"month":month,"anomalies":anomalies,"recommendations":recs,"summary":summary,"pack":pack}
    def ai_execute(self, c, u, action):
        t = action.get("type"); result = {}
        if t == "approve_leave" and action.get("leave_id"):
            c.execute("UPDATE leaves SET status='Approved' WHERE id=?", (action["leave_id"],)); result = {"approved_leave": action["leave_id"]}
        elif t == "publish_notice":
            text = action.get("text","Notice from Admin AI")
            cur = c.execute("INSERT INTO notices(title,body,audience,created) VALUES(?,?,?,?)",
                            ("Announcement", text, "All", datetime.now().isoformat(timespec="seconds")))
            result = {"notice_id": cur.lastrowid}
        elif t == "generate_month_pack":
            month = action.get("month", date.today().strftime("%Y-%m")); pack = self.month_pack_data(c, month)
            c.execute("INSERT INTO month_packs(month,data,created,created_by) VALUES(?,?,?,?) ON CONFLICT(month) DO UPDATE SET data=excluded.data",
                      (month, json.dumps(pack), datetime.now().isoformat(timespec="seconds"), u["email"]))
            result = {"month": month}
        elif t == "run_job":
            result = self.run_automation_job(c, action.get("job","auto-absent"), u["email"]) or {}
        elif t == "shortlist" and action.get("application_id"):
            c.execute("UPDATE applications SET status='Shortlisted' WHERE id=?", (action["application_id"],))
            result = {"shortlisted": action["application_id"]}
        else:
            return None
        audit(c, u["email"], "ai.action." + str(t), json.dumps(result)[:200]); c.commit()
        return result
    def staff_dispatch(self, method, path, qs, c, data):
        # returns True if handled
        today = date.today().isoformat()
        def J(obj, code=200): self.send_json(obj, code); return True
        # public improvement endpoints
        if path == "/manifest.webmanifest":
            return J({"name": "True North Central HR", "short_name": "TN HR", "start_url": "/",
                      "display": "standalone", "background_color": "#0a1f44", "theme_color": "#0a1f44",
                      "icons": []})
        if path in ("/faq", "/privacy", "/terms", "/notices-page", "/status"):
            pages = {"faq": ("Frequently Asked Questions", "<p>How do I apply? Open Careers, choose a circular, complete the CV form and submit. Track status in Guest Dashboard with your Application Code + mobile.</p><p>How does the exam work? Check in with your Hall PIN in the waiting room; paper unlocks at start time.</p>"),
                     "privacy": ("Privacy Policy", "<p>We collect application and employee data only for recruitment and HR administration. Submitted CV snapshots are locked. Sandbox demo data is fictional.</p>"),
                     "terms": ("Terms of Use", "<p>Use this portal honestly; one exam attempt per candidate; false information may cancel candidature.</p>"),
                     "notices-page": ("Notices", "".join(f"<p><b>{n['title']}</b> — {n['body']}</p>" for n in rows(c,"SELECT * FROM notices ORDER BY id DESC LIMIT 20"))),
                     "status": ("System Status", f"<p>✅ Operational · Database OK · {c.execute('SELECT COUNT(*) FROM users').fetchone()[0]} accounts · Automation jobs: {c.execute('SELECT COUNT(*) FROM automation_jobs WHERE enabled=1').fetchone()[0]} enabled</p>")}
            t, b = pages[path[1:]]
            self.send_text(print_doc(t, "TN-" + path[1:].upper(), b)); return True
        m = re.match(r"^/job/(\d+)$", path)
        if m:
            j = c.execute("SELECT * FROM jobs WHERE id=?", (m.group(1),)).fetchone()
            if not j: return J({"error": "Job not found"}, 404)
            j = dict(j)
            self.send_text(print_doc(j["title"], f"JOB-{j['id']:04d}",
                f"<p><b>{j['company']}</b> · {j['department']} · {j['location']} · {j['type']}</p>"
                f"<p>Vacancy: {j['vacancy']} · Deadline: {j['deadline']}</p><p>{j['description']}</p>"
                f"<p><b>Requirements:</b> {j['requirements']}</p><p>Shareable link: /job/{j['id']} — apply from the Careers portal.</p>"))
            return True
        if path == "/api/cron/run-due" and method == "POST":
            secret = os.environ.get("TNHR_CRON_SECRET", "")
            if not secret or self.headers.get("X-Cron-Secret") != secret:
                return J({"error": "Cron secret required (TNHR_CRON_SECRET env + X-Cron-Secret header)"}, 403)
            out = []
            for j in rows(c, "SELECT * FROM automation_jobs WHERE enabled=1"):
                if job_due(j["last_run"], j["interval_min"], time.time(), bool(j["enabled"])):
                    out.append(self.run_automation_job(c, j["name"], "cron"))
            return J({"ran": out})
        if not path.startswith("/api/staff/"):
            return False
        # module from path
        seg = path.split("/")[3] if len(path.split("/")) > 3 else ""
        module_map = {"dashboard":"dashboard","employees":"employees","attendance":"attendance","leaves":"leave",
                      "payroll":"payroll","pipeline":"pipeline","exams":"exams","viva":"viva","examiners":"viva",
                      "onboarding":"onboarding","notices":"notices","reports":"reports","settings":"settings",
                      "users":"settings","audit":"settings","me":"self","hrms":"hrms","automation":"automation",
                      "month-pack":"reports","approvals":"dashboard","search":"dashboard","backup":"settings",
                      "api-keys":"settings","webhooks":"settings","sessions":"self","totp":"self","merit":"pipeline",
                      "examiner-payments":"payroll","crm":"pipeline","ai":"dashboard","crud":"employees","trash":"employees","jobs":"pipeline","applicants":"pipeline"}
        module = module_map.get(seg, "dashboard")
        # employee self-service attendance QR/corrections allowed for Employee
        if seg == "attendance" and any(x in path for x in ("qr-scan","corrections")) and method == "POST":
            module = "self"
        if seg == "leaves" and method == "POST": module = "self"
        if seg == "hrms" and method == "POST": module = "self"
        u = self.staff_guard(c, module)
        if not u: return True
        role, dept = u["role"], u.get("department") or ""
        HR = role in ("Super Admin", "HR Admin", "HR")
        # ----- dashboard -----
        if path == "/api/staff/dashboard":
            month = today[:7]
            pack = self.month_pack_data(c, month)
            recent = rows(c, "SELECT * FROM audit ORDER BY id DESC LIMIT 10")
            by_dept = rows(c, "SELECT department,COUNT(*) n FROM employees WHERE COALESCE(status,'Active')='Active' GROUP BY department")
            birthdays = [e["name"] for e in rows(c,"SELECT * FROM employees") if e.get("dob") and e["dob"][5:]==today[5:]]
            return J({"role": role, "month_end_summary": pack, "present_today":
                      c.execute("SELECT COUNT(*) FROM attendance WHERE day=? AND check_in IS NOT NULL",(today,)).fetchone()[0],
                      "pending_leave": c.execute("SELECT COUNT(*) FROM leaves WHERE status='Pending'").fetchone()[0],
                      "open_circulars": c.execute("SELECT COUNT(*) FROM jobs WHERE status='Published' AND deadline>=?",(today,)).fetchone()[0],
                      "exams_today": c.execute("SELECT COUNT(*) FROM exams WHERE starts_at LIKE ?",(today+"%",)).fetchone()[0],
                      "recent_activity": recent, "headcount_by_department": by_dept, "birthdays_today": birthdays,
                      "quick_actions": ["Add employee","Publish job","Run payroll","Generate month pack","Run automation"]})
        # ----- employees -----
        if path == "/api/staff/employees" and method == "GET":
            q = qs.get("q","").lower(); out = []
            for e in rows(c, "SELECT * FROM employees WHERE deleted_at IS NULL ORDER BY name"):
                if role == "Dept Head" and e["department"] != dept: continue
                if qs.get("company") and e["company"] != qs["company"]: continue
                if qs.get("department") and e["department"] != qs["department"]: continue
                if qs.get("status") and (e.get("status") or "Active") != qs["status"]: continue
                if q and q not in (e["name"]+e["email"]+e["department"]).lower(): continue
                out.append(e)
            return J(out)
        if path == "/api/staff/employees" and method == "POST":
            if not HR: return J({"error":"HR only"},403)
            cur = c.execute("INSERT INTO employees(name,email,department,designation,company,basic,allowances,deductions,joined,status,phone,bank,emergency,dob) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (data["name"],data.get("email",""),data.get("department",""),data.get("designation",""),
                 data.get("company","True North Digital"),float(data.get("basic",0)),float(data.get("allowances",0)),
                 float(data.get("deductions",0)),data.get("joined",today),data.get("status","Active"),
                 data.get("phone",""),data.get("bank",""),data.get("emergency",""),data.get("dob")))
            audit(c,u["email"],"employee.create",data["name"]); c.commit(); return J({"id":cur.lastrowid})
        m = re.match(r"^/api/staff/employees/(\d+)(/id-card)?$", path)
        if m:
            e = c.execute("SELECT * FROM employees WHERE id=?",(m.group(1),)).fetchone()
            if not e: return J({"error":"Not found"},404)
            e = dict(e)
            if role == "Employee":
                me_emp = self.my_employee(c,u)
                if not me_emp or me_emp["id"] != e["id"]: return J({"error":"Self only"},403)
            if m.group(2):
                body = f"""<div style="display:flex;gap:20px"><div class="photo">Photo</div><table>
                <tr><th>Name</th><td>{e['name']}</td></tr><tr><th>Designation</th><td>{e['designation']}</td></tr>
                <tr><th>Department</th><td>{e['department']}</td></tr><tr><th>Company</th><td>{e['company']}</td></tr>
                <tr><th>Employee ID</th><td>TN-EMP-{e['id']:04d}</td></tr><tr><th>Joined</th><td>{e['joined']}</td></tr></table></div>
                <div class="qr">QR verification</div>"""
                self.send_text(print_doc("Employee ID Card", f"TN-EMP-{e['id']:04d}", body, e["company"])); return True
            if method in ("PUT","POST"):
                if not HR: return J({"error":"HR only"},403)
                for f in ("name","email","department","designation","company","status","phone","bank","emergency","dob","probation_end","contract_end","weekly_off"):
                    if f in data: c.execute(f"UPDATE employees SET {f}=? WHERE id=?",(data[f],e["id"]))
                for f in ("basic","allowances","deductions"):
                    if f in data: c.execute(f"UPDATE employees SET {f}=? WHERE id=?",(float(data[f]),e["id"]))
                audit(c,u["email"],"employee.update",e["name"]); c.commit()
                return J(dict(c.execute("SELECT * FROM employees WHERE id=?",(e["id"],)).fetchone()))
            return J(e)
        # ----- attendance / auto attendance -----
        if path == "/api/staff/attendance" and method == "GET":
            day = qs.get("date", today)
            return J({"date":day,"roster":rows(c,"SELECT e.id employee_id,e.name,e.department,a.* FROM employees e LEFT JOIN attendance a ON a.employee_id=e.id AND a.day=? WHERE COALESCE(e.status,'Active')='Active' ORDER BY e.name",(day,)),
                      "counts":{k:c.execute(q,(day,)).fetchone()[0] for k,q in {
                        "present":"SELECT COUNT(*) FROM attendance WHERE day=? AND check_in IS NOT NULL",
                        "late":"SELECT COUNT(*) FROM attendance WHERE day=? AND late_min>0",
                        "absent":"SELECT COUNT(*) FROM attendance WHERE day=? AND status='Absent'"}.items()},
                      "on_leave":c.execute("SELECT COUNT(*) FROM leaves WHERE status='Approved' AND start<=? AND end>=?",(day,day)).fetchone()[0]})
        if path == "/api/staff/attendance/mark" and method == "POST":
            if not HR: return J({"error":"HR only"},403)
            e = dict(c.execute("SELECT * FROM employees WHERE id=?",(data["employee_id"],)).fetchone())
            r = self.record_attendance(c,e,data.get("day",today),data.get("action","in"),data.get("time"),"hr-correction")
            audit(c,u["email"],"attendance.correction",e["name"]); c.commit(); return J(r)
        if path == "/api/staff/attendance/qr" and method == "GET":
            if not HR: return J({"error":"HR display only"},403)
            company = qs.get("company","True North Digital")
            tok = qr_attendance_token(company,today,get_setting(c,"qr_secret"))
            return J({"company":company,"date":today,"token":tok,"payload":f"TNHR-ATTEND|{company}|{today}|{tok}",
                      "note":"Rotates daily. Display this QR/token at office; employees scan or enter it."})
        if path == "/api/staff/attendance/qr-scan" and method == "POST":
            if rate_limited("qr:"+u["email"],30): return J({"error":"Too many attempts"},429)
            emp = self.my_employee(c,u)
            if not emp and data.get("employee_id") and HR:
                emp = dict(c.execute("SELECT * FROM employees WHERE id=?",(data["employee_id"],)).fetchone())
            if not emp: return J({"error":"No employee record linked to your account"},400)
            company = data.get("company", emp["company"])
            if not verify_qr_token(data.get("token",""),company,today,get_setting(c,"qr_secret")):
                return J({"error":"Invalid or expired QR token (rotates daily)"},403)
            geo = geofence_check(data.get("lat"),data.get("lng"),float(get_setting(c,"office_lat")),
                                 float(get_setting(c,"office_lng")),float(get_setting(c,"geofence_radius_m")))
            if not geo["ok"] and not data.get("override_reason"):
                return J({"error":"Outside office geofence","geofence":geo,
                          "hint":"Enable location, or submit override_reason for HR approval."},403)
            if not geo["ok"] and data.get("override_reason"):
                cur=c.execute("INSERT INTO attendance_corrections(employee_id,day,reason,created) VALUES(?,?,?,?)",
                              (emp["id"],today,"Geofence override: "+data["override_reason"],datetime.now().isoformat(timespec="seconds")))
                c.commit(); return J({"status":"override-requested","correction_id":cur.lastrowid,"geofence":geo},202)
            existing = c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?",(emp["id"],today)).fetchone()
            action = "out" if existing and existing["check_in"] and not existing["check_out"] else "in"
            r = self.record_attendance(c,emp,today,action,source="qr",lat=data.get("lat"),lng=data.get("lng"),geo=geo)
            c.commit(); return J({"action":action,"attendance":r,"geofence":geo})
        if path == "/api/staff/attendance/import" and method == "POST":
            if not HR: return J({"error":"HR only"},403)
            imported = skipped = 0
            for line in (data.get("csv") or "").strip().splitlines():
                parts=[x.strip() for x in line.split(",")]
                if len(parts)<3 or parts[0].lower()=="employee_id": continue
                emp_id, ts, typ = parts[0], parts[1], parts[2].lower()
                e = c.execute("SELECT * FROM employees WHERE id=?",(emp_id,)).fetchone()
                if not e: skipped+=1; continue
                day, tm = ts[:10], ts[11:19] or "09:00:00"
                ex = c.execute("SELECT * FROM attendance WHERE employee_id=? AND day=?",(emp_id,day)).fetchone()
                if ex and ((typ in ("in","check_in") and ex["check_in"]==tm) or (typ in ("out","check_out") and ex["check_out"]==tm)):
                    skipped+=1; continue
                self.record_attendance(c,dict(e),day,"out" if typ.startswith("out") or typ=="check_out" else "in",tm,"biometric-import")
                imported+=1
            audit(c,u["email"],"attendance.import",f"{imported} imported {skipped} skipped"); c.commit()
            return J({"imported":imported,"skipped_duplicates":skipped})
        if path in ("/api/staff/attendance/auto-absent","/api/staff/attendance/auto-checkout") and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            job = "auto-absent" if path.endswith("absent") else "auto-checkout"
            return J(self.run_automation_job(c,job,u["email"]))
        if path == "/api/staff/attendance/register":
            month = qs.get("month", today[:7])
            recs = rows(c,"SELECT a.*,e.name FROM attendance a JOIN employees e ON e.id=a.employee_id WHERE a.day LIKE ? ORDER BY e.name,a.day",(month+"%",))
            if qs.get("format")=="csv" or path.endswith(".csv"):
                self.send_text(to_csv(recs,["name","day","check_in","check_out","status","late_min","overtime_min","source"]),"text/csv"); return True
            if qs.get("format")=="print":
                trs="".join(f"<tr><td>{r['name']}</td><td>{r['day']}</td><td>{r['check_in'] or ''}</td><td>{r['check_out'] or ''}</td><td>{r['status']}</td><td>{r['late_min']}</td><td>{r['overtime_min']}</td></tr>" for r in recs)
                self.send_text(print_doc("Attendance Register",f"TN-ATT-{month}",f"<table><tr><th>Employee</th><th>Date</th><th>In</th><th>Out</th><th>Status</th><th>Late (m)</th><th>OT (m)</th></tr>{trs}</table>")); return True
            summary={}
            for r in recs:
                s=summary.setdefault(r["name"],{"present":0,"absent":0,"late":0,"overtime_min":0})
                s["present"]+=1 if r["check_in"] else 0; s["absent"]+=1 if r["status"]=="Absent" else 0
                s["late"]+=1 if r["late_min"] else 0; s["overtime_min"]+=r["overtime_min"] or 0
            return J({"month":month,"records":recs,"summary":summary})
        if path == "/api/staff/attendance/corrections" and method=="POST":
            emp=self.my_employee(c,u)
            emp_id = data.get("employee_id") or (emp["id"] if emp else None)
            if not emp_id: return J({"error":"employee_id required"},400)
            cur=c.execute("INSERT INTO attendance_corrections(employee_id,day,requested_in,requested_out,reason,created) VALUES(?,?,?,?,?,?)",
                          (emp_id,data.get("day",today),data.get("requested_in"),data.get("requested_out"),data.get("reason",""),datetime.now().isoformat(timespec="seconds")))
            c.commit(); return J({"id":cur.lastrowid,"status":"Pending"})
        if path == "/api/staff/attendance/corrections" and method=="GET":
            return J(rows(c,"SELECT ac.*,e.name FROM attendance_corrections ac JOIN employees e ON e.id=ac.employee_id ORDER BY ac.id DESC"))
        m=re.match(r"^/api/staff/attendance/corrections/(\d+)/(approve|reject)$",path)
        if m and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            corr=c.execute("SELECT * FROM attendance_corrections WHERE id=?",(m.group(1),)).fetchone()
            if not corr: return J({"error":"Not found"},404)
            status="Approved" if m.group(2)=="approve" else "Rejected"
            c.execute("UPDATE attendance_corrections SET status=?,decided_by=? WHERE id=?",(status,u["email"],corr["id"]))
            if status=="Approved":
                e=dict(c.execute("SELECT * FROM employees WHERE id=?",(corr["employee_id"],)).fetchone())
                if corr["requested_in"]: self.record_attendance(c,e,corr["day"],"in",corr["requested_in"],"correction-approved")
                if corr["requested_out"]: self.record_attendance(c,e,corr["day"],"out",corr["requested_out"],"correction-approved")
                if not corr["requested_in"] and not corr["requested_out"]:
                    self.record_attendance(c,e,corr["day"],"in",None,"geofence-override-approved")
            audit(c,u["email"],"attendance.correction."+m.group(2),str(corr["id"])); c.commit()
            return J({"ok":True,"status":status})
        if path == "/api/staff/shifts":
            if method=="POST":
                if not HR: return J({"error":"HR only"},403)
                cur=c.execute("INSERT INTO shifts(name,start,end,grace_min,weekly_off) VALUES(?,?,?,?,?)",
                              (data["name"],data.get("start","09:00"),data.get("end","18:00"),int(data.get("grace_min",15)),data.get("weekly_off","Friday")))
                c.commit(); return J({"id":cur.lastrowid})
            return J(rows(c,"SELECT * FROM shifts"))
        if path == "/api/staff/shifts/assign" and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            if data.get("department"):
                c.execute("UPDATE employees SET shift_id=? WHERE department=?",(data["shift_id"],data["department"]))
            else:
                c.execute("UPDATE employees SET shift_id=? WHERE id=?",(data["shift_id"],data["employee_id"]))
            c.commit(); return J({"ok":True})
        # ----- leave -----
        if path == "/api/staff/leaves" and method == "GET":
            out = rows(c,"SELECT l.*,e.name,e.department FROM leaves l JOIN employees e ON e.id=l.employee_id ORDER BY l.id DESC")
            if role=="Dept Head": out=[x for x in out if x["department"]==dept]
            if role=="Employee":
                emp=self.my_employee(c,u); out=[x for x in out if emp and x["employee_id"]==emp["id"]]
            return J({"leaves":out,"calendar":[{"date":x["start"],"end":x["end"],"name":x["name"],"kind":x["kind"]} for x in out if x["status"]=="Approved"]})
        if path == "/api/staff/leaves" and method == "POST":
            emp=self.my_employee(c,u)
            emp_id=data.get("employee_id") or (emp["id"] if emp else None)
            if role=="Employee" and emp and int(emp_id)!=emp["id"]: return J({"error":"Self only"},403)
            days=leave_days(data["start"],data["end"])
            cur=c.execute("INSERT INTO leaves(employee_id,kind,start,end,days,reason) VALUES(?,?,?,?,?,?)",
                          (emp_id,data.get("kind","Casual"),data["start"],data["end"],days,data.get("reason","")))
            c.commit(); return J({"id":cur.lastrowid,"days":days,"status":"Pending"})
        m=re.match(r"^/api/staff/leaves/(\d+)/(approve|reject)$",path)
        if m and method=="POST":
            lv=c.execute("SELECT l.*,e.department FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE l.id=?",(m.group(1),)).fetchone()
            if not lv: return J({"error":"Not found"},404)
            if role=="Dept Head" and lv["department"]!=dept: return J({"error":"Own department only"},403)
            if not (HR or role=="Dept Head"): return J({"error":"Approver only"},403)
            status="Approved" if m.group(2)=="approve" else "Rejected"
            c.execute("UPDATE leaves SET status=? WHERE id=?",(status,lv["id"]))
            audit(c,u["email"],"leave."+m.group(2),str(lv["id"])); c.commit(); return J({"ok":True,"status":status})
        m=re.match(r"^/api/staff/leaves/balance/(\d+)$",path)
        if m:
            extra=int(get_setting(c,"leave_accrual_extra",0) or 0); out=[]
            for kind in ("Casual","Sick","Annual"):
                used=c.execute("SELECT COALESCE(SUM(days),0) FROM leaves WHERE employee_id=? AND kind=? AND status='Approved'",(m.group(1),kind)).fetchone()[0]
                out.append(leave_balance(kind,used,extra if kind=="Annual" else 0))
            return J(out)
        # ----- payroll -----
        if path == "/api/staff/payroll" and method=="GET":
            month=qs.get("month",today[:7])
            run=c.execute("SELECT * FROM payroll_runs WHERE month=?",(month,)).fetchone()
            items=rows(c,"SELECT pi.*,e.name,e.department FROM payroll_items pi JOIN employees e ON e.id=pi.employee_id WHERE pi.run_id=?",(run["id"],)) if run else []
            return J({"month":month,"run":dict(run) if run else None,"items":items,
                      "totals":{"total":sum(i["net"] for i in items),"paid":sum(i["net"] for i in items if i["status"]=="Paid"),
                                "unpaid":sum(i["net"] for i in items if i["status"]!="Paid")}})
        if path == "/api/staff/payroll/run" and method=="POST":
            month=data.get("month",today[:7])
            c.execute("INSERT OR IGNORE INTO payroll_runs(month,created,created_by) VALUES(?,?,?)",(month,datetime.now().isoformat(timespec="seconds"),u["email"]))
            run=dict(c.execute("SELECT * FROM payroll_runs WHERE month=?",(month,)).fetchone())
            total=0
            for e in rows(c,"SELECT * FROM employees WHERE COALESCE(status,'Active')='Active'"):
                loan_ded=0
                for lr in rows(c,"SELECT * FROM hr_records WHERE kind='loan' AND employee_id=? AND status='Approved'",(e["id"],)):
                    d=json.loads(lr["data"] or "{}"); loan_ded+=emi_schedule(d.get("amount",0),d.get("months",1))[0]["amount"]
                pay=payroll_calc(e["basic"],e["allowances"],(e.get("deductions") or 0)+loan_ded)
                c.execute("INSERT INTO payroll_items(run_id,employee_id,basic,allowances,deductions,net) VALUES(?,?,?,?,?,?) ON CONFLICT(run_id,employee_id) DO UPDATE SET basic=excluded.basic,allowances=excluded.allowances,deductions=excluded.deductions,net=excluded.net",
                          (run["id"],e["id"],pay["basic"],pay["allowances"],pay["deductions"],pay["net"]))
                total+=pay["net"]
                if rule_enabled(c,"payroll.run_generated","generate_payslips"):
                    queue_outbox(c,"email",e["email"],f"Payslip {month} ready",f"Net pay BDT {pay['net']:,.0f}. View in self-service.")
            c.execute("UPDATE payroll_runs SET total=?,status='Generated' WHERE id=?",(total,run["id"]))
            audit(c,u["email"],"payroll.run",month); c.commit()
            return J({"run_id":run["id"],"month":month,"total":total,"employees":c.execute("SELECT COUNT(*) FROM payroll_items WHERE run_id=?",(run["id"],)).fetchone()[0]})
        m=re.match(r"^/api/staff/payroll/items/(\d+)/(pay|payslip)$",path)
        if m:
            item=c.execute("SELECT pi.*,e.name,e.designation,e.department,e.company FROM payroll_items pi JOIN employees e ON e.id=pi.employee_id WHERE pi.id=?",(m.group(1),)).fetchone()
            if not item: return J({"error":"Not found"},404)
            item=dict(item)
            if m.group(2)=="pay" and method=="POST":
                c.execute("UPDATE payroll_items SET status='Paid' WHERE id=?",(item["id"],)); c.commit(); return J({"ok":True,"status":"Paid"})
            body=f"""<p><b>{item['name']}</b> · {item['designation']} · {item['department']}</p>
            <table><tr><th>Component</th><th>Amount (BDT)</th></tr>
            <tr><td>Basic</td><td>{item['basic']:,.0f}</td></tr><tr><td>Allowances</td><td>{item['allowances']:,.0f}</td></tr>
            <tr><td>Deductions</td><td>{item['deductions']:,.0f}</td></tr>
            <tr class="total"><td>Net Pay</td><td>{item['net']:,.0f}</td></tr></table><p>Status: {item['status']}</p>"""
            self.send_text(print_doc("Payslip",f"TN-PAY-{item['id']:05d}",body,item["company"])); return True
        # ----- pipeline / merit / CRM -----
        if path == "/api/staff/pipeline":
            apps=rows(c,"SELECT a.*,j.title job_title,j.company,j.department,j.requirements,u.name candidate,u.email FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id ORDER BY a.id DESC")
            board={}
            for st in PIPELINE+["Interview"]:
                board[st]=[]
            for a in apps:
                cv=json.loads(a["cv"] or "{}")
                a["profile_score"]=profile_strength({**cv,"email":a["email"]})["score"]
                a["match"]=match_score(cv,{"title":a["job_title"],"requirements":a["requirements"]})
                board.setdefault(a["status"],[]).append(a)
            if qs.get("rank")=="profile":
                for st in board: board[st].sort(key=lambda x:-x["profile_score"])
            return J({"board":board,"counts":{k:len(v) for k,v in board.items()}})
        if path == "/api/staff/pipeline/move" and method=="POST":
            stage=data.get("stage")
            if stage not in PIPELINE+["Interview"]: return J({"error":"Bad stage"},400)
            c.execute("UPDATE applications SET status=? WHERE id=?",(stage,data["application_id"]))
            if stage=="Shortlisted" and rule_enabled(c,"application.shortlisted","issue_admit_card"):
                a=c.execute("SELECT * FROM applications WHERE id=?",(data["application_id"],)).fetchone()
                if a and not a["roll"]: c.execute("UPDATE applications SET roll=? WHERE id=?",(make_roll(a["id"]),a["id"]))
            audit(c,u["email"],"pipeline.move",f"{data['application_id']}->{stage}"); c.commit(); return J({"ok":True,"stage":stage})
        if path == "/api/staff/merit":
            weights={"profile":float(qs.get("w_profile",.2)),"mcq":float(qs.get("w_mcq",.3)),
                     "written":float(qs.get("w_written",.3)),"viva":float(qs.get("w_viva",.2))}
            out=[]
            for a in rows(c,"SELECT a.*,j.title job_title,u.name candidate,u.email FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id"):
                cv=json.loads(a["cv"] or "{}"); prof=profile_strength({**cv,"email":a["email"]})["score"]
                att=c.execute("SELECT * FROM attempts WHERE application_id=? ORDER BY id DESC",(a["id"],)).fetchone()
                mcq=(100*att["mcq_score"]/att["mcq_total"]) if att and att["mcq_total"] else 0
                written=att["written_marks"] or 0 if att else 0
                viva_r=c.execute("SELECT AVG(score) s FROM viva_sessions WHERE application_id=? AND score IS NOT NULL",(a["id"],)).fetchone()
                viva=viva_r["s"] or 0
                out.append({"application_id":a["id"],"app_id":a["app_id"],"candidate":a["candidate"],"job":a["job_title"],
                            "profile":prof,"mcq_percent":round(mcq,1),"written":written,"viva":viva,
                            "merit":merit_score(prof,mcq,written,viva,weights)})
            out.sort(key=lambda x:-x["merit"])
            for i,x in enumerate(out): x["rank"]=i+1
            return J({"weights":weights,"merit_list":out})
        if path == "/api/staff/crm" and method=="POST":
            cur=c.execute("INSERT INTO hr_records(kind,employee_id,title,data,status,created) VALUES('crm_note',?,?,?,?,?)",
                          (data.get("application_id"),data.get("title","Note"),
                           json.dumps({"note":data.get("note",""),"tags":data.get("tags",[]),"by":u["email"]}),"Open",datetime.now().isoformat(timespec="seconds")))
            c.commit(); return J({"id":cur.lastrowid})
        if path == "/api/staff/crm":
            return J(rows(c,"SELECT * FROM hr_records WHERE kind='crm_note' ORDER BY id DESC"))
        # ----- exams / viva / examiners -----
        if path == "/api/staff/exams":
            return J({"exams":rows(c,"SELECT id,title,duration_min,set_name,status,starts_at,venue,revised,company,selection_only,pass_marks,results_published FROM exams ORDER BY id DESC"),
                      "checkins":rows(c,"SELECT * FROM checkins ORDER BY id DESC LIMIT 100"),
                      "proctor_events":rows(c,"SELECT * FROM proctor_events ORDER BY id DESC LIMIT 100")})
        m=re.match(r"^/api/staff/exams/(\d+)/(hall-pin|publish-results|selection-only)$",path)
        if m and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            if m.group(2)=="hall-pin":
                pin=data.get("pin") or ("TN-"+secrets.token_hex(3).upper())
                c.execute("UPDATE exams SET hall_pin=? WHERE id=?",(hash_password(pin),m.group(1)))
                audit(c,u["email"],"exam.hall_pin_rotate",m.group(1)); c.commit()
                return J({"hall_pin":pin,"note":"Shown once — share with candidates via HR channel."})
            if m.group(2)=="publish-results":
                c.execute("UPDATE exams SET results_published=1 WHERE id=?",(m.group(1),)); c.commit()
                return J({"ok":True,"results_published":True})
            val=1 if data.get("selection_only",True) else 0
            c.execute("UPDATE exams SET selection_only=? WHERE id=?",(val,m.group(1))); c.commit()
            return J({"ok":True,"selection_only":bool(val)})
        if path in ("/api/staff/viva","/api/staff/examiners"):
            return J({"panelists":rows(c,"SELECT id,code,name FROM panelists"),
                      "examiners":rows(c,"SELECT id,code,name FROM examiners"),
                      "viva_sessions":rows(c,"SELECT v.*,a.app_id FROM viva_sessions v JOIN applications a ON a.id=v.application_id ORDER BY v.id DESC"),
                      "examiner_marks":rows(c,"SELECT * FROM examiner_marks ORDER BY id DESC"),
                      "assignments":rows(c,"SELECT * FROM examiner_assignments ORDER BY id DESC")})
        if path == "/api/staff/examiners/assign" and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            try:
                cur=c.execute("INSERT INTO examiner_assignments(attempt_id,examiner_id,created) VALUES(?,?,?)",
                              (data["attempt_id"],data["examiner_id"],datetime.now().isoformat(timespec="seconds")))
                c.commit(); return J({"id":cur.lastrowid})
            except sqlite3.IntegrityError: return J({"error":"Already assigned"},409)
        if path == "/api/staff/examiner-payments":
            rate=float(qs.get("rate",get_setting(c,"examiner_rate_per_copy",50)))
            out=[]
            for ex in rows(c,"SELECT * FROM examiners"):
                copies=c.execute("SELECT COUNT(*) FROM examiner_marks WHERE examiner_id=?",(ex["id"],)).fetchone()[0]
                out.append({"examiner":ex["name"],"code":ex["code"],**examiner_payment(copies,rate)})
            # divergence -> third examiner flags
            flags=[]
            for att in rows(c,"SELECT attempt_id,GROUP_CONCAT(marks) ms FROM examiner_marks GROUP BY attempt_id"):
                marks=[float(x) for x in att["ms"].split(",")]
                if needs_third_examiner(marks,float(get_setting(c,"examiner_divergence_threshold",20))):
                    flags.append({"attempt_id":att["attempt_id"],"marks":marks,"needs_third_examiner":True})
            return J({"rate_per_copy":rate,"settlements":out,"divergence_flags":flags})
        if path == "/api/staff/examiner-payments/approve" and method=="POST":
            cur=c.execute("INSERT INTO hr_records(kind,title,data,status,created) VALUES('examiner_settlement',?,?,?,?)",
                          (f"Examiner settlement {data.get('month',today[:7])}",json.dumps(data),"Approved",datetime.now().isoformat(timespec="seconds")))
            audit(c,u["email"],"examiner.settlement.approve",str(data)); c.commit(); return J({"id":cur.lastrowid,"status":"Approved"})
        # ----- onboarding / notices -----
        if path == "/api/staff/onboarding":
            out=[]
            for o in rows(c,"SELECT o.*,a.app_id,u.name candidate FROM onboardings o JOIN applications a ON a.id=o.application_id JOIN users u ON u.id=a.user_id ORDER BY o.id DESC"):
                form=json.loads(o["form"] or "{}"); ok,missing=onboarding_complete(form)
                out.append({**o,"paperwork_complete":ok,"missing":missing})
            return J(out)
        if path == "/api/staff/notices":
            if method=="POST":
                if not HR: return J({"error":"HR only"},403)
                cur=c.execute("INSERT INTO notices(title,body,audience,target_company,target_department,created) VALUES(?,?,?,?,?,?)",
                              (data["title"],data.get("body",""),data.get("audience","All"),data.get("company"),data.get("department"),datetime.now().isoformat(timespec="seconds")))
                audit(c,u["email"],"notice.create",data["title"]); c.commit(); return J({"id":cur.lastrowid})
            return J(rows(c,"SELECT * FROM notices ORDER BY id DESC"))
        # ----- reports / month pack -----
        if path == "/api/staff/reports":
            return J({"headcount_by_company":rows(c,"SELECT company,COUNT(*) n FROM employees GROUP BY company"),
                      "headcount_by_department":rows(c,"SELECT department,COUNT(*) n FROM employees GROUP BY department"),
                      "attendance_trend":rows(c,"SELECT substr(day,1,7) month,COUNT(*) present,SUM(late_min>0) late FROM attendance WHERE check_in IS NOT NULL GROUP BY month"),
                      "leave_trend":rows(c,"SELECT substr(start,1,7) month,SUM(days) days FROM leaves WHERE status='Approved' GROUP BY month"),
                      "recruitment_funnel":{r["status"]:r["n"] for r in rows(c,"SELECT status,COUNT(*) n FROM applications GROUP BY status")},
                      "attrition":{"exited":c.execute("SELECT COUNT(*) FROM employees WHERE status='Exited'").fetchone()[0],
                                   "active":c.execute("SELECT COUNT(*) FROM employees WHERE COALESCE(status,'Active')='Active'").fetchone()[0]}})
        m=re.match(r"^/api/staff/reports/(\w+)\.csv$",path)
        if m:
            kind=m.group(1)
            data_rows={"employees":rows(c,"SELECT id,name,email,department,designation,company,status FROM employees"),
                       "attendance":rows(c,"SELECT a.day,e.name,a.check_in,a.check_out,a.status,a.late_min FROM attendance a JOIN employees e ON e.id=a.employee_id"),
                       "leaves":rows(c,"SELECT l.*,e.name FROM leaves l JOIN employees e ON e.id=l.employee_id"),
                       "applications":rows(c,"SELECT a.app_id,a.status,u.name,u.email FROM applications a JOIN users u ON u.id=a.user_id")}.get(kind,[])
            fields=list(data_rows[0].keys()) if data_rows else ["empty"]
            self.send_text(to_csv(data_rows,fields),"text/csv"); return True
        if path == "/api/staff/month-pack" and method=="GET":
            month=qs.get("month",today[:7])
            pack=c.execute("SELECT * FROM month_packs WHERE month=?",(month,)).fetchone()
            data=json.loads(pack["data"]) if pack else self.month_pack_data(c,month)
            prev=(date.fromisoformat(month+"-01")-timedelta(days=1)).strftime("%Y-%m")
            prev_pack=c.execute("SELECT * FROM month_packs WHERE month=?",(prev,)).fetchone()
            prev_data=json.loads(prev_pack["data"]) if prev_pack else self.month_pack_data(c,prev)
            deltas={k:(data[k]-prev_data[k]) for k in ("headcount","attendance_percent","late_total","leave_taken_days","payroll_total","hires") if isinstance(data.get(k),(int,float))}
            if qs.get("format")=="print":
                trs="".join(f"<tr><td>{k.replace('_',' ').title()}</td><td>{v}</td><td>{deltas.get(k,'')}</td></tr>" for k,v in data.items() if not isinstance(v,(dict,list)))
                funnel="".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k,v in data["recruitment_funnel"].items())
                self.send_text(print_doc(f"Month-End Report Pack — {month}",f"TN-MONTH-{month}",
                    f"<h3 style='font-family:Arial'>Executive Summary</h3><table><tr><th>Metric</th><th>Value</th><th>Δ vs prev</th></tr>{trs}</table>"
                    f"<h3 style='font-family:Arial'>Recruitment Funnel</h3><table>{funnel}</table>")); return True
            if qs.get("format")=="csv":
                flat={k:v for k,v in data.items() if not isinstance(v,(dict,list))}
                self.send_text(to_csv([flat],list(flat.keys())),"text/csv"); return True
            return J({"pack":data,"previous_month":prev,"deltas":deltas,
                      "archive":[r["month"] for r in rows(c,"SELECT month FROM month_packs ORDER BY month DESC")]})
        if path == "/api/staff/month-pack/generate" and method=="POST":
            month=data.get("month",today[:7]); pack=self.month_pack_data(c,month)
            c.execute("INSERT INTO month_packs(month,data,created,created_by) VALUES(?,?,?,?) ON CONFLICT(month) DO UPDATE SET data=excluded.data,created=excluded.created",
                      (month,json.dumps(pack),datetime.now().isoformat(timespec="seconds"),u["email"]))
            audit(c,u["email"],"month_pack.generate",month); c.commit(); return J({"month":month,"pack":pack})
        # ----- settings / users / org CRUD -----
        if path == "/api/staff/settings":
            if method in ("PUT","POST"):
                if role!="Super Admin": return J({"error":"Super Admin only"},403)
                for k,v in (data.get("settings") or data).items():
                    c.execute("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",(k,str(v)))
                audit(c,u["email"],"settings.update",str(list(data.keys()))); c.commit()
            return J({r["k"]:r["v"] for r in rows(c,"SELECT * FROM settings")})
        if path == "/api/staff/users":
            if method=="POST":
                if role!="Super Admin": return J({"error":"Super Admin only"},403)
                if data.get("role") not in STAFF_ROLES: return J({"error":"Bad role"},400)
                try:
                    cur=c.execute("INSERT INTO users(name,email,pw,role,profile,username,department,status) VALUES(?,?,?,?,?,?,?,'Active')",
                                  (data["name"],data["email"].lower(),hash_password(data.get("password","Change@123")),data["role"],"{}",
                                   data["email"].split("@")[0],data.get("department","")))
                    c.commit(); return J({"id":cur.lastrowid})
                except sqlite3.IntegrityError: return J({"error":"Email exists"},409)
            return J(rows(c,"SELECT id,name,email,username,role,department,status FROM users ORDER BY id"))
        m=re.match(r"^/api/staff/users/(\d+)/(activate|deactivate|role)$",path)
        if m and method=="POST":
            if role!="Super Admin": return J({"error":"Super Admin only"},403)
            if m.group(2)=="role":
                if data.get("role") not in ROLES: return J({"error":"Bad role"},400)
                c.execute("UPDATE users SET role=? WHERE id=?",(data["role"],m.group(1)))
            else:
                c.execute("UPDATE users SET status=? WHERE id=?",("Active" if m.group(2)=="activate" else "Inactive",m.group(1)))
            audit(c,u["email"],"user."+m.group(2),m.group(1)); c.commit(); return J({"ok":True})
        m=re.match(r"^/api/staff/org/(companies|departments)(?:/(\d+))?$",path)
        if m:
            table=m.group(1)
            if method=="GET": return J(rows(c,f"SELECT * FROM {table}"))
            if role!="Super Admin" and not HR: return J({"error":"HR only"},403)
            if method=="POST":
                if table=="companies": cur=c.execute("INSERT INTO companies(name,code,category) VALUES(?,?,?)",(data["name"],data.get("code",""),data.get("category","")))
                else: cur=c.execute("INSERT INTO departments(name,company) VALUES(?,?)",(data["name"],data.get("company","")))
                c.commit(); return J({"id":cur.lastrowid})
            if method in ("PUT",) and m.group(2):
                for f in ("name","code","category","company"):
                    if f in data:
                        try: c.execute(f"UPDATE {table} SET {f}=? WHERE id=?",(data[f],m.group(2)))
                        except sqlite3.OperationalError: pass
                c.commit(); return J({"ok":True})
            if method=="DELETE" and m.group(2):
                c.execute(f"DELETE FROM {table} WHERE id=?",(m.group(2),)); c.commit(); return J({"ok":True})
        if path == "/api/staff/audit":
            return J(rows(c,"SELECT * FROM audit ORDER BY id DESC LIMIT 300"))
        # ----- HRMS records modules -----
        HRMS_KINDS={"appraisal","training","asset","document","expense","loan","ticket","disciplinary",
                    "promotion","resignation","holiday","letter","profile_update","certificate"}
        if path == "/api/staff/hrms" and method=="GET":
            kind=qs.get("kind","")
            out=rows(c,"SELECT r.*,e.name employee_name FROM hr_records r LEFT JOIN employees e ON e.id=r.employee_id WHERE (?='' OR r.kind=?) ORDER BY r.id DESC",(kind,kind))
            for r in out: r["data"]=json.loads(r["data"] or "{}")
            if role=="Employee":
                emp=self.my_employee(c,u); out=[x for x in out if emp and x["employee_id"]==emp["id"] or x["kind"]=="holiday"]
            extra={}
            if kind=="document":
                extra["expiry_alerts"]=[]
                for r in out:
                    exp=r["data"].get("expiry")
                    if exp:
                        days=(date.fromisoformat(exp)-date.today()).days
                        if expiry_alert_level(days) and days>=0: extra["expiry_alerts"].append({"title":r["title"],"days_left":days})
            return J({"records":out,**extra})
        if path == "/api/staff/hrms" and method=="POST":
            kind=data.get("kind")
            if kind not in HRMS_KINDS: return J({"error":"Unknown HRMS kind"},400)
            emp=self.my_employee(c,u)
            emp_id=data.get("employee_id") or (emp["id"] if emp else None)
            if role=="Employee" and emp and emp_id and int(emp_id)!=emp["id"]: return J({"error":"Self only"},403)
            d=data.get("data") or {}
            if kind=="loan": d["emi_schedule"]=emi_schedule(d.get("amount",0),d.get("months",1))
            if kind=="resignation":
                e=c.execute("SELECT * FROM employees WHERE id=?",(emp_id,)).fetchone()
                d["final_settlement"]=final_settlement(e["basic"] if e else 0,int(d.get("notice_days",30)),
                                                      int(d.get("served_days",0)),int(d.get("leave_remaining",0)))
                d["clearance"]=d.get("clearance") or {"assets_returned":False,"handover_done":False,"finance_cleared":False,"it_access_revoked":False}
            if kind=="training": d.setdefault("certificate",None)
            status=data.get("status","Pending" if kind in ("expense","loan","resignation","letter","profile_update") else "Open")
            cur=c.execute("INSERT INTO hr_records(kind,employee_id,title,data,status,created,updated) VALUES(?,?,?,?,?,?,?)",
                          (kind,emp_id,data.get("title",kind.title()),json.dumps(d),status,
                           datetime.now().isoformat(timespec="seconds"),datetime.now().isoformat(timespec="seconds")))
            audit(c,u["email"],"hrms."+kind+".create",data.get("title","")); c.commit()
            return J({"id":cur.lastrowid,"kind":kind,"status":status,"data":d})
        m=re.match(r"^/api/staff/hrms/(\d+)/(approve|reject|complete|return|close|print)$",path)
        if m and method in ("POST","GET"):
            rec=c.execute("SELECT r.*,e.name employee_name,e.designation,e.department,e.company,e.joined FROM hr_records r LEFT JOIN employees e ON e.id=r.employee_id WHERE r.id=?",(m.group(1),)).fetchone()
            if not rec: return J({"error":"Not found"},404)
            rec=dict(rec); d=json.loads(rec["data"] or "{}"); act=m.group(2)
            if act=="print":
                body=f"<p><b>{rec.get('employee_name') or ''}</b> · {rec.get('designation') or ''} · {rec.get('department') or ''}</p><p>{d.get('body') or rec['title']}</p><table>"+"".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k,v in d.items() if not isinstance(v,(dict,list)))+"</table>"
                self.send_text(print_doc(rec["title"],f"TN-HR-{rec['id']:05d}",body,rec.get("company") or "True North Digital")); return True
            if not (HR or role in ("Dept Head","Finance")): return J({"error":"Approver only"},403)
            status={"approve":"Approved","reject":"Rejected","complete":"Completed","return":"Returned","close":"Closed"}[act]
            if rec["kind"]=="expense" and act=="approve" and data.get("reimburse"): status="Reimbursed"
            if rec["kind"]=="training" and act=="complete": d["certificate"]=f"TN-CERT-{rec['id']:05d}"
            if rec["kind"]=="asset" and act=="return": d["returned_at"]=today
            if rec["kind"]=="appraisal" and data.get("rating") is not None: d["manager_rating"]=data["rating"]
            c.execute("UPDATE hr_records SET status=?,data=?,updated=? WHERE id=?",(status,json.dumps(d),datetime.now().isoformat(timespec="seconds"),rec["id"]))
            audit(c,u["email"],f"hrms.{rec['kind']}.{act}",str(rec["id"])); c.commit()
            return J({"ok":True,"status":status,"data":d})
        if path == "/api/staff/approvals":
            items=[]
            for l in rows(c,"SELECT l.*,e.name,e.department FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE l.status='Pending'"):
                if role!="Dept Head" or l["department"]==dept: items.append({"type":"leave","id":l["id"],"title":f"{l['name']} {l['kind']} leave {l['start']}→{l['end']}"})
            for r in rows(c,"SELECT * FROM hr_records WHERE status='Pending' ORDER BY id DESC"):
                items.append({"type":r["kind"],"id":r["id"],"title":r["title"]})
            for corr in rows(c,"SELECT * FROM attendance_corrections WHERE status='Pending'"):
                items.append({"type":"attendance_correction","id":corr["id"],"title":f"Correction {corr['day']}"})
            if role=="Super Admin":
                for pu in rows(c,"SELECT * FROM users WHERE status='Pending Activation'"):
                    items.append({"type":"staff_activation","id":pu["id"],"title":pu["email"]})
            return J({"pending":items,"count":len(items)})
        # ----- automation -----
        if path == "/api/staff/automation":
            return J({"jobs":rows(c,"SELECT * FROM automation_jobs ORDER BY id"),
                      "rules":rows(c,"SELECT * FROM automation_rules ORDER BY id"),
                      "logs":rows(c,"SELECT * FROM automation_logs ORDER BY id DESC LIMIT 100"),
                      "outbox":rows(c,"SELECT * FROM outbox ORDER BY id DESC LIMIT 100"),
                      "note":"Email/SMS/webhook delivery needs provider keys in env; outbox is dry-run queued by default."})
        m=re.match(r"^/api/staff/automation/jobs/([\w-]+)/(run|toggle)$",path)
        if m and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            if m.group(2)=="toggle":
                c.execute("UPDATE automation_jobs SET enabled=1-enabled WHERE name=?",(m.group(1),)); c.commit()
                return J(dict(c.execute("SELECT * FROM automation_jobs WHERE name=?",(m.group(1),)).fetchone()))
            res=self.run_automation_job(c,m.group(1),u["email"])
            return J(res or {"error":"Unknown job"},200 if res else 404)
        m=re.match(r"^/api/staff/automation/rules/(\d+)/toggle$",path)
        if m and method=="POST":
            c.execute("UPDATE automation_rules SET enabled=1-enabled WHERE id=?",(m.group(1),)); c.commit()
            return J(dict(c.execute("SELECT * FROM automation_rules WHERE id=?",(m.group(1),)).fetchone()))
        if path == "/api/staff/automation/outbox/send" and method=="POST":
            sent=0
            for o in rows(c,"SELECT * FROM outbox WHERE status IN ('Queued','Failed') AND attempts<3"):
                # dry-run adapter: no provider keys => stays queued with attempt recorded honestly
                configured = bool(os.environ.get("TNHR_SMTP_HOST") or os.environ.get("TNHR_SMS_API_KEY") or os.environ.get("TNHR_WEBHOOK_URL"))
                c.execute("UPDATE outbox SET attempts=attempts+1,status=?,sent_at=? WHERE id=?",
                          ("Sent" if configured else "Queued",datetime.now().isoformat(timespec="seconds") if configured else None,o["id"]))
                sent+=1 if configured else 0
            c.commit(); return J({"processed":sent,"dry_run":not bool(os.environ.get("TNHR_SMTP_HOST")),
                                  "note":"Configure TNHR_SMTP_HOST/TNHR_SMS_API_KEY/TNHR_WEBHOOK_URL for live delivery."})
        # ----- search / backup / keys / webhooks / sessions / totp -----
        if path == "/api/staff/search":
            q=qs.get("q","").lower()
            return J({"employees":[e for e in rows(c,"SELECT id,name,email,department FROM employees") if q in (e["name"]+e["email"]).lower()],
                      "candidates":[a for a in rows(c,"SELECT a.app_id,a.status,u.name,u.email FROM applications a JOIN users u ON u.id=a.user_id") if q in (a["name"]+a["email"]+a["app_id"]).lower()],
                      "jobs":[j for j in rows(c,"SELECT id,title,company,department,status FROM jobs") if q in (j["title"]+j["company"]).lower()]})
        if path == "/api/staff/backup":
            if role!="Super Admin": return J({"error":"Super Admin only"},403)
            if method=="POST":
                data_in=data.get("backup") or {}
                restored=0
                for table,recs in data_in.items():
                    if table not in TABLES: continue
                    cols=[r[1] for r in c.execute(f"PRAGMA table_info({table})")]
                    for rec in recs:
                        keys=[k for k in rec if k in cols]
                        try:
                            c.execute(f"INSERT OR REPLACE INTO {table}({','.join(keys)}) VALUES({','.join('?'*len(keys))})",[rec[k] for k in keys]); restored+=1
                        except Exception: pass
                c.commit(); return J({"restored":restored})
            tables=["companies","departments","jobs","employees","notices","settings","shifts"]
            return J({"backup":{t:rows(c,f"SELECT * FROM {t}") for t in tables},"exported_at":datetime.now().isoformat(timespec="seconds")})
        if path in ("/api/staff/api-keys","/api/staff/webhooks"):
            kind="api_key" if path.endswith("api-keys") else "webhook"
            if method=="POST":
                if role!="Super Admin": return J({"error":"Super Admin only"},403)
                secret=secrets.token_urlsafe(24) if kind=="api_key" else data.get("url","")
                cur=c.execute("INSERT INTO hr_records(kind,title,data,status,created) VALUES(?,?,?,?,?)",
                              (kind,data.get("name",kind),json.dumps({"secret_hash":hashlib.sha256(secret.encode()).hexdigest(),"url":data.get("url",""),"events":data.get("events",[])}),"Active",datetime.now().isoformat(timespec="seconds")))
                c.commit(); return J({"id":cur.lastrowid,"api_key":secret if kind=="api_key" else None,"note":"Shown once."})
            return J(rows(c,"SELECT id,kind,title,status,created FROM hr_records WHERE kind=?",(kind,)))
        if path == "/api/staff/sessions":
            if method=="POST" and data.get("revoke_token"):
                c.execute("DELETE FROM sessions WHERE token=? AND user_id=?",(data["revoke_token"],u["id"])); c.commit(); return J({"ok":True})
            return J(rows(c,"SELECT token,created FROM sessions WHERE user_id=? ORDER BY created DESC",(u["id"],)))
        if path == "/api/staff/totp/enable" and method=="POST":
            secret=totp_secret()
            prof=json.loads(u["profile"] or "{}"); prof["totp_secret"]=secret
            c.execute("UPDATE users SET profile=? WHERE id=?",(json.dumps(prof),u["id"])); c.commit()
            return J({"secret":secret,"otpauth":f"otpauth://totp/TrueNorthHR:{u['email']}?secret={secret}&issuer=TrueNorthHR"})
        if path == "/api/staff/totp/verify" and method=="POST":
            prof=json.loads(u["profile"] or "{}")
            ok=bool(prof.get("totp_secret")) and verify_totp(prof["totp_secret"],data.get("code",""))
            if ok:
                prof["totp_enabled"]=True; c.execute("UPDATE users SET profile=? WHERE id=?",(json.dumps(prof),u["id"])); c.commit()
            return J({"ok":ok},200 if ok else 403)
        # ----- Admin AI Assistant -----
        if path == "/api/staff/ai/chat" and method == "POST":
            if role not in ("Super Admin","HR Admin","HR"): return J({"error":"Admin AI is Super Admin/HR Admin only"},403)
            if data.get("confirm") and data.get("action"):
                res = self.ai_execute(c, u, data["action"])
                if res is None: return J({"error":"Nothing to execute"},400)
                ans = f"Done ✅ {data['action'].get('label','Action')} — {json.dumps(res)}"
                c.execute("INSERT INTO ai_chats(user_id,question,answer,intent,created) VALUES(?,?,?,?,?)",
                          (u["id"],"[confirmed] "+str(data["action"].get("label","")),ans,"action-executed",datetime.now().isoformat(timespec="seconds")))
                c.commit(); return J({"answer":ans,"executed":res,"needs_confirmation":False})
            out = self.ai_answer(c, u, data.get("message",""))
            out["llm_adapter"] = ("configured" if (os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"))
                                  else "offline deterministic engine (set OPENAI_API_KEY/ANTHROPIC_API_KEY for LLM adapter)")
            c.execute("INSERT INTO ai_chats(user_id,question,answer,intent,created) VALUES(?,?,?,?,?)",
                      (u["id"],data.get("message",""),out["answer"],out["intent"],datetime.now().isoformat(timespec="seconds")))
            c.commit(); return J(out)
        if path == "/api/staff/ai/history":
            if role not in ("Super Admin","HR Admin","HR"): return J({"error":"Admin only"},403)
            return J(rows(c,"SELECT * FROM ai_chats WHERE user_id=? ORDER BY id DESC LIMIT 50",(u["id"],)))
        if path == "/api/staff/ai/insights":
            if role not in ("Super Admin","HR Admin","HR"): return J({"error":"Admin only"},403)
            return J(self.ai_insights(c))
        # ----- applicants shortlist + downloads -----
        m=re.match(r"^/api/staff/jobs/(\d+)/applicants$",path)
        if m and method=="GET":
            if not HR: return J({"error":"HR only"},403)
            job=one(c,"SELECT * FROM jobs WHERE id=?",(m.group(1),))
            if not job: return J({"error":"Job not found"},404)
            apps=[]
            for a in rows(c,"SELECT a.*,u.name,u.email,u.mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.job_id=? AND a.deleted_at IS NULL",(m.group(1),)):
                d=dict(a); cv=json.loads(a.get("cv_snapshot") or "{}"); d["profile_score"]=profile_strength({**cv,"email":a["email"]})["score"]
                d["match"]=match_score(job,cv); apps.append(d)
            return J({"job":job,"applicants":apps})
        if path=="/api/staff/applicants/shortlist" and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            ids=data.get("ids") or []
            for i in ids:
                c.execute("UPDATE applications SET status='Shortlisted' WHERE id=?",(i,))
                a=one(c,"SELECT a.*,u.name,u.email,u.mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.id=?",(i,))
                if a: queue_outbox(c,"email",a["email"],"You are shortlisted","Congratulations, you have been shortlisted.")
            audit(c,u["email"],"applicants.shortlist",str(ids)); c.commit()
            return J({"ok":True,"shortlisted":len(ids)})
        m=re.match(r"^/api/staff/jobs/(\d+)/auto-shortlist$",path)
        if m and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            job=one(c,"SELECT * FROM jobs WHERE id=?",(m.group(1),))
            if not job: return J({"error":"Job not found"},404)
            min_p=float(data.get("min_profile") or 0); min_m=float(data.get("min_match") or 0)
            picked=[]
            for a in rows(c,"SELECT a.*,u.name,u.email,u.mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.job_id=? AND a.deleted_at IS NULL",(m.group(1),)):
                ms=match_score(job,json.loads(a.get("cv_snapshot") or "{}"))["score"]
                ps=profile_strength({**json.loads(a.get("cv_snapshot") or "{}"),"email":a["email"]})["score"]
                if ps>=min_p and ms>=min_m:
                    picked.append({"id":a["id"],"name":a["name"],"profile_score":ps,"match":ms})
            if data.get("apply"):
                for x in picked: c.execute("UPDATE applications SET status='Shortlisted' WHERE id=?",(x["id"],))
                audit(c,u["email"],"applicants.auto-shortlist",str([x["id"] for x in picked])); c.commit()
            return J({"preview":picked,"applied":bool(data.get("apply")),"count":len(picked)})
        m=re.match(r"^/api/staff/jobs/(\d+)/shortlisted\.(csv|xls|html)$",path)
        if m and method=="GET":
            if not HR: return J({"error":"HR only"},403)
            job=one(c,"SELECT * FROM jobs WHERE id=?",(m.group(1),))
            apps=rows(c,"SELECT a.*,u.name,u.email,u.mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.job_id=? AND a.status IN ('Shortlisted','Exam','Viva','Offer','Hired') AND a.deleted_at IS NULL",(m.group(1),))
            recs=[{"name":a["name"],"mobile":a["mobile"],"email":a["email"],"profile_score":profile_strength({**json.loads(a.get("cv_snapshot") or "{}"),"email":a["email"]})["score"],
                   "match":match_score(job,json.loads(a.get("cv_snapshot") or "{}"))["score"],"stage":a["status"],"code":a["app_id"]} for a in apps]
            if m.group(2) in ("csv","xls"):
                self.send_text(to_csv(recs,["name","mobile","email","profile_score","match","stage","code"]),"text/csv"); return True
            body=f"<h3>{esc(job['title'])} — {esc(job['company'])}</h3>"+table_html(recs,["name","mobile","email","profile_score","match","stage"])
            self.send_text(print_doc("Shortlisted Candidates",body,"TN-SHORTLIST-"+m.group(1))); return True
        m=re.match(r"^/api/staff/applicants/(\d+)/cv$",path)
        if m and method=="GET":
            if not HR: return J({"error":"HR only"},403)
            a=one(c,"SELECT a.*,u.name,u.email,u.mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.id=?",(m.group(1),))
            if not a: return J({"error":"Not found"},404)
            cv=json.loads(a.get("cv_snapshot") or "{}")
            body=f"<h3>{esc(a['name'])}</h3><p>{esc(a['mobile'])} · {esc(a['email'])} · {esc(a['app_id'] or '')}</p><pre>{esc(json.dumps(cv,indent=1))}</pre>"
            self.send_text(print_doc("Candidate CV",body,"TN-CV-"+m.group(1))); return True
        if path=="/api/staff/applicants/cv-pack" and method=="GET":
            if not HR: return J({"error":"HR only"},403)
            ids=[i for i in qs.get("ids","").split(",") if i.isdigit()]
            parts=[]
            for i in ids:
                a=one(c,"SELECT a.*,u.name,u.email,u.mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.id=?",(i,))
                if a: parts.append(f"<section style='page-break-after:always'><h3>{esc(a['name'])}</h3><p>{esc(a['mobile'])} · {esc(a['email'])}</p><pre>{esc(json.dumps(json.loads(a.get('cv_snapshot') or '{}'),indent=1))}</pre></section>")
            self.send_text(print_doc("Bulk CV Pack","".join(parts) or "<p>No CVs selected.</p>","TN-CVPACK")); return True
        # ----- universal CRUD (edit/delete/select/bulk/trash) -----
        CRUD_TABLES = {"employees","jobs","applications","departments","companies","notices","exams",
                       "panelists","examiners","hr_records","users","automation_rules"}
        if path == "/api/staff/trash":
            if not HR: return J({"error":"HR only"},403)
            out=[]
            for t in sorted(CRUD_TABLES):
                for r in rows(c,f"SELECT id FROM {t} WHERE deleted_at IS NOT NULL"):
                    out.append({"table":t,"id":r["id"]})
            return J({"trash":out})
        m=re.match(r"^/api/staff/crud/(\w+)(?:/(\d+)/(restore))?$",path)
        if m and m.group(1) in CRUD_TABLES:
            table=m.group(1)
            if role=="Employee" or role=="Finance": return J({"error":"Permission denied for CRUD"},403)
            if m.group(3)=="restore" and method=="POST":
                c.execute(f"UPDATE {table} SET deleted_at=NULL WHERE id=?",(m.group(2),))
                audit(c,u["email"],f"crud.{table}.restore",m.group(2)); c.commit(); return J({"ok":True,"restored":True})
            if method=="GET":
                cols=[r[1] for r in c.execute(f"PRAGMA table_info({table})") if r[1] not in ("pw","passcode","hall_pin")]
                return J(rows(c,f"SELECT {','.join(cols)} FROM {table} WHERE deleted_at IS NULL ORDER BY id DESC"))
            if method=="POST" and data.get("bulk"):
                ids=data.get("ids") or []; act=data.get("action")
                if act=="delete":
                    for i in ids: c.execute(f"UPDATE {table} SET deleted_at=? WHERE id=?",(datetime.now().isoformat(timespec="seconds"),i))
                elif act=="status" and data.get("status"):
                    for i in ids:
                        try: c.execute(f"UPDATE {table} SET status=? WHERE id=?",(data["status"],i))
                        except sqlite3.OperationalError: pass
                elif act in ("approve","reject"):
                    for i in ids:
                        try: c.execute(f"UPDATE {table} SET status=? WHERE id=?",("Approved" if act=="approve" else "Rejected",i))
                        except sqlite3.OperationalError: pass
                elif act=="export":
                    recs=[dict(c.execute(f"SELECT * FROM {table} WHERE id=?",(i,)).fetchone()) for i in ids]
                    recs=[{k:v for k,v in r.items() if k not in ("pw","passcode","hall_pin")} for r in recs if r]
                    self.send_text(to_csv(recs,list(recs[0].keys()) if recs else ["id"]),"text/csv"); return True
                audit(c,u["email"],f"crud.{table}.bulk.{act}",str(ids)); c.commit()
                return J({"ok":True,"action":act,"count":len(ids)})
            if method in ("PUT","POST") and data.get("id"):
                cols={r[1] for r in c.execute(f"PRAGMA table_info({table})")} - {"id","pw","passcode","hall_pin","deleted_at"}
                for k,v in data.items():
                    if k in cols: c.execute(f"UPDATE {table} SET {k}=? WHERE id=?",(v,data["id"]))
                audit(c,u["email"],f"crud.{table}.edit",str(data["id"])); c.commit()
                return J({"ok":True,"id":data["id"]})
            if method=="DELETE" and data.get("id"):
                c.execute(f"UPDATE {table} SET deleted_at=? WHERE id=?",(datetime.now().isoformat(timespec="seconds"),data["id"]))
                audit(c,u["email"],f"crud.{table}.delete",str(data["id"])); c.commit()
                return J({"ok":True,"soft_deleted":True,"id":data["id"]})
        # ----- self service -----
        if path == "/api/staff/me":
            emp=self.my_employee(c,u)
            return J({"user":public_user(u),"employee":emp,
                      "attendance":rows(c,"SELECT * FROM attendance WHERE employee_id=? ORDER BY day DESC LIMIT 31",(emp["id"],)) if emp else [],
                      "leaves":rows(c,"SELECT * FROM leaves WHERE employee_id=? ORDER BY id DESC",(emp["id"],)) if emp else [],
                      "payslips":rows(c,"SELECT pi.*,pr.month FROM payroll_items pi JOIN payroll_runs pr ON pr.id=pi.run_id WHERE pi.employee_id=? ORDER BY pr.month DESC",(emp["id"],)) if emp else []})
        return J({"error":"Not found: "+path},404)

    def _login(self, c, user_id):
        tok = secrets.token_urlsafe(32)
        c.execute("INSERT INTO sessions(token,user_id,created) VALUES(?,?,?)", (tok, user_id, time.time()))
        c.commit()
        u = dict(c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())
        return self.send_json({"token": tok, "user": public_user(u),
                               "must_change_password": bool(u.get("must_change_password"))})

def _scheduler():
    import threading as _t
    def loop():
        while True:
            time.sleep(60)
            try:
                init_db(); c = db(); h = Handler.__new__(Handler)
                for j in rows(c, "SELECT * FROM automation_jobs WHERE enabled=1"):
                    if job_due(j["last_run"], j["interval_min"], time.time(), True):
                        h.run_automation_job(c, j["name"], "scheduler")
                c.close()
            except Exception: pass
    _t.Thread(target=loop, daemon=True).start()
def main():
    init_db()
    if os.environ.get("TNHR_AUTOMATION") == "1": _scheduler()
    print(f"True North Central HR -> http://127.0.0.1:{PORT}  (sandbox demo)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()

if __name__ == "__main__":
    main()
