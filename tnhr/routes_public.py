"""Public, candidate, guest, panel, examiner and sign-in endpoints."""
from __future__ import annotations
import csv, hashlib, hmac, io, json, os, re, secrets, sqlite3, time
from datetime import date, datetime, timedelta

from .core import *       # noqa: F401,F403
from .core import _mins
from . import __version__
from .mcp import McpRoutes
from .web import FriendlyError, MAX_BACKUP_BODY, MAX_BODY, log
from .printing import *   # noqa: F401,F403
from .storage import *    # noqa: F401,F403
from .queries import *    # noqa: F401,F403
from .payroll import *    # noqa: F401,F403
from .security import *   # noqa: F401,F403
from .integrations import *  # noqa: F401,F403
from .validation import *  # noqa: F401,F403

GOOGLE_TICKETS: dict[str, tuple[int, float]] = {}


API_QUERIES = {
    "jobs": "SELECT id,title,company,department,location,type,vacancy,deadline,status FROM jobs WHERE deleted_at IS NULL",
    "employees": "SELECT id,name,email,department,designation,company,joined,status FROM employees WHERE deleted_at IS NULL",
    "attendance": "SELECT a.id,a.employee_id,a.day,a.check_in,a.check_out,a.status,a.late_min,a.overtime_min FROM attendance a",
    "leaves": "SELECT id,employee_id,kind,start,end,days,status FROM leaves",
    "applications": "SELECT id,app_id,job_id,status,created FROM applications WHERE deleted_at IS NULL"}


def free_code(c, table: str, prefix: str) -> str:
    """A random sign-in ID nobody has yet. ``table`` is a fixed name from this file, never user input."""
    for size in (9000, 9000, 9000, 9_000_000):
        code = f"{prefix}-{secrets.randbelow(size) + size // 9}"
        if not one(c, f"SELECT 1 FROM {table} WHERE code=?", (code,)): return code
    raise FriendlyError("Please try again")


class PublicRoutes(McpRoutes):
    def send_text(self, text, *args, **kw):
        if "<!-- demo-label -->" in text and self.conn is not None and demo_active(self.conn):
            text = text.replace("<!-- demo-label -->", "<b>Demo workspace. Sample data, not an official document.</b> ")
        return super().send_text(text, *args, **kw)

    def dispatch(self, method, path, qs, c):
        self.conn = c
        if path.startswith("/iclock/"):  # attendance devices speak plain text, not JSON
            return self.device_push(method, path, qs, c)
        if path == "/mcp": return self.mcp(method, c)
        limit = MAX_BACKUP_BODY if path == "/api/staff/backup" else MAX_BODY
        data = self.body_json(limit) if method in ("POST", "PUT", "DELETE") else {}
        HR = list(HR_ROLES)
        RECRUIT = HR + ["Dept Head"]  # department heads recruit for their own department only
        if path == "/api/health":
            return self.send_json({"status": "ok", "app": "True North Central HR", "version": __version__, "sandbox": demo_active(c)})
        if path.startswith("/api/v1/"):
            return self.api_v1(method, path, qs, c)
        # auth
        if path == "/api/auth/register" and method == "POST":
            self.check_new_account(data)
            try:
                cur = c.execute("INSERT INTO users(name,email,pw,role,profile) VALUES(?,?,?,'Candidate',?)",
                                (clean(data["name"], 120), data["email"].strip().lower(), hash_password(data["password"]),
                                 json.dumps(safe_profile(data.get("profile")))))
                c.commit()
            except sqlite3.IntegrityError:
                return self.send_json({"error": "Email already registered"}, 409)
            return self._login(c, cur.lastrowid)
        if path == "/api/auth/login" and method == "POST":
            return self.password_login(c, data, guests=False)
        if path == "/api/auth/logout" and method == "POST":
            for table in ("sessions", "guest_sessions", "panel_sessions", "examiner_sessions"):
                c.execute(f"DELETE FROM {table} WHERE token=?", (self.bearer(),))
            c.commit()
            return self.send_json({"ok": True})
        if path == "/api/auth/me":
            u = self.require(c)
            if u: return self.send_json(public_user(u))
            return
        if path == "/api/auth/profile" and method == "PUT":
            u = self.require(c)
            if not u: return
            prof = {**json.loads(u["profile"] or "{}"), **safe_profile(data.get("profile"))}
            c.execute("UPDATE users SET name=?, profile=? WHERE id=?",
                      (clean(data.get("name") or u["name"], 120), json.dumps(prof), u["id"])); c.commit()
            return self.send_json({"ok": True})
        # public jobs
        if path == "/api/jobs" and method == "GET":
            jobs = rows(c, "SELECT * FROM jobs WHERE deleted_at IS NULL ORDER BY id DESC")
            if qs.get("all") == "1":
                u = self.require(c, RECRUIT)
                if not u: return
                if u["role"] == "Dept Head": jobs = [j for j in jobs if j["department"] == u.get("department")]
                counts = {r["job_id"]: r["n"] for r in rows(c, "SELECT job_id,COUNT(*) n FROM applications WHERE deleted_at IS NULL GROUP BY job_id")}
                for j in jobs: j["applicants"] = counts.get(j["id"], 0)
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
            r = c.execute("SELECT * FROM jobs WHERE id=? AND deleted_at IS NULL", (m.group(1),)).fetchone()
            if r and r["status"] == "Draft":  # drafts are for HR only
                u = self.current_user(c)
                if not u or u["role"] not in RECRUIT: r = None
            return self.send_json(dict(r) if r else {"error": "Not found"}, 200 if r else 404)
        if path == "/api/jobs" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            check_job(data, new=True)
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
                c.execute("UPDATE jobs SET deleted_at=? WHERE id=?", (datetime.now().isoformat(timespec="seconds"), m.group(1)))
            else:
                check_job(data)
                for k in ["title","company","department","location","type","vacancy","deadline","salary_min","salary_max","description","requirements","status"]:
                    if k in data:
                        c.execute(f"UPDATE jobs SET {k}=? WHERE id=?", (data[k], m.group(1)))
            audit(c, u["email"], "job." + method.lower(), m.group(1)); c.commit()
            return self.send_json({"ok": True})
        # applications
        if path == "/api/apply" and method == "POST":
            u = self.require(c)
            if not u: return
            job = c.execute("SELECT * FROM jobs WHERE id=? AND status='Published' AND deleted_at IS NULL", (data.get("job_id"),)).fetchone()
            if not job: return self.send_json({"error": "Job not open"}, 404)
            if job["deadline"] and job["deadline"] < date.today().isoformat():
                c.execute("UPDATE jobs SET status='Closed' WHERE id=?", (job["id"],)); c.commit()
                return self.send_json({"error": "Circular expired and auto-closed; applications no longer accepted"}, 410)
            if c.execute("SELECT id FROM applications WHERE job_id=? AND user_id=?", (job["id"], u["id"])).fetchone():
                return self.send_json({"error": "Already applied to this job"}, 409)
            master = json.loads(u.get("master_cv") or "{}")
            snapshot = {**master, **clean_cv(data.get("cv"))}  # submitted post CV snapshot — permanently locked
            existing = rows(c, "SELECT a.cv,u.email FROM applications a JOIN users u ON u.id=a.user_id WHERE a.job_id=?", (job["id"],))
            dup = duplicate_application(existing, u["email"], snapshot.get("phone",""), snapshot.get("nid",""))
            if dup["duplicate"] and not data.get("confirm_duplicate"):
                return self.send_json({"error": "Possible duplicate application detected", **dup}, 409)
            # the ID comes from the row's own number, so two people applying at once can never collide
            c.execute("BEGIN IMMEDIATE")
            seq = c.execute("SELECT COALESCE(MAX(id),0) FROM applications").fetchone()[0] + 1
            app_id = make_application_id(seq)
            while c.execute("SELECT 1 FROM applications WHERE app_id=?", (app_id,)).fetchone():
                seq += 1; app_id = make_application_id(seq)
            now = datetime.now().isoformat(timespec="seconds")
            cur = c.execute("INSERT INTO applications(app_id,job_id,user_id,status,cv,cv_snapshot,cv_locked,created)"
                            " VALUES(?,?,?,'Applied',?,?,1,?)",
                            (app_id, job["id"], u["id"], json.dumps(snapshot), json.dumps(snapshot), now))
            c.execute("INSERT INTO application_events(application_id,to_status,actor,created) VALUES(?,'Applied',?,?)",
                      (cur.lastrowid, "candidate", now))
            self.emit_later(c, "application.created", {"app_id": app_id, "job_id": job["id"], "job": job["title"]})
            audit(c, u["email"], "application.create", app_id); c.commit()
            # strength is guidance only — a low score never blocks applying
            return self.send_json({"app_id": app_id, "status": "Applied",
                                   "profile_strength": profile_strength(snapshot), "cv_locked": True})
        if path == "/api/my/applications":
            u = self.require(c)
            if not u: return
            return self.send_json(rows(c, "SELECT a.*, j.title job_title, j.company, j.department FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.user_id=? AND a.deleted_at IS NULL ORDER BY a.id DESC", (u["id"],)))
        if path == "/api/admin/applications":
            u = self.require(c, RECRUIT)
            if not u: return
            apps = rows(c, "SELECT a.*, j.title job_title, j.department, u.name candidate, u.email FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE a.deleted_at IS NULL ORDER BY a.id DESC")
            if u["role"] == "Dept Head": apps = [a for a in apps if a["department"] == u.get("department")]
            if qs.get("status"): apps = [a for a in apps if a["status"] == qs["status"]]
            if qs.get("q"):
                q = qs["q"].lower()
                apps = [a for a in apps if q in f"{a['candidate']} {a['email']} {a['app_id']} {a['job_title']}".lower()]
            return self.send_json(apps)
        if path == "/api/admin/applications/status" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            nxt = data.get("status", "")
            res = self.move_applications(c, u["email"], data.get("ids", []), nxt, data.get("reason", ""), data.get("exam_at"))
            c.commit()
            return self.send_json({"changed": len(res["changed"]), "skipped": res["skipped"]})
        if path == "/api/admin/export.csv":
            u = self.require(c, HR)
            if not u: return
            apps = rows(c, "SELECT a.app_id, u.name candidate, u.email, j.title job, a.status, a.roll, a.created FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE a.deleted_at IS NULL")
            return self.send_text(to_csv(apps, ["app_id","candidate","email","job","status","roll","created"]), "text/csv")
        # exams
        if path == "/api/exams" and method == "GET":
            return self.send_json([exam_window_payload(c, e) for e in
                                   rows(c, "SELECT * FROM exams WHERE status='Published' AND deleted_at IS NULL ORDER BY id DESC")])
        if path == "/api/exam-windows" and method == "GET":
            return self.send_json([exam_window_payload(c, e) for e in
                                   rows(c, "SELECT * FROM exams WHERE status='Published' AND deleted_at IS NULL ORDER BY starts_at")])
        m = re.match(r"^/api/exam-windows/(\d+)$", path)
        if m and method == "GET":
            e = c.execute("SELECT * FROM exams WHERE id=? AND status='Published' AND deleted_at IS NULL", (m.group(1),)).fetchone()
            if not e: return self.send_json({"error": "Exam window not found"}, 404)
            return self.send_json(exam_window_payload(c, dict(e)))
        if path == "/api/exams" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            check_exam(data)
            pin = str(data.get("hall_pin") or "").strip() or "TN-" + secrets.token_hex(3).upper()  # no PIN would lock everyone out
            cur = c.execute("INSERT INTO exams(title,job_id,duration_min,set_name,questions,status,starts_at,venue,hall_pin,revised,company,selection_only,pass_marks)"
                            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (data["title"], data.get("job_id"), int(data.get("duration_min", 30)),
                             data.get("set_name", "Set-A"), json.dumps(data.get("questions", [])),
                             data.get("status", "Published"), data.get("starts_at"),
                             data.get("venue", "True North Online Assessment Portal"),
                             hash_password(pin),
                             1 if data.get("revised") else 0, data.get("company"),
                             0 if data.get("selection_only") is False else 1,
                             data.get("pass_marks")))
            audit(c, u["email"], "exam.create", data["title"]); c.commit()
            return self.send_json({"id": cur.lastrowid, "hall_pin": pin, "note": "Shown once. Share it with candidates through HR."})
        m = re.match(r"^/api/exams/(\d+)/(start|submit)$", path)
        if m and method == "POST":
            if m.group(2) == "submit":
                return self.exam_submit(c, int(m.group(1)), data)
            # Signed-in candidates use the same guarded door as guests: PIN, window, one attempt.
            u = self.require(c)
            if not u: return
            a = c.execute("SELECT a.app_id FROM applications a JOIN exams e ON e.job_id=a.job_id"
                          " WHERE e.id=? AND a.user_id=? AND a.deleted_at IS NULL", (m.group(1), u["id"])).fetchone()
            if not a:
                return self.send_json({"error": "You have no application for this exam's post"}, 403)
            prof = json.loads(u["profile"] or "{}")
            entry = self.exam_entry(c, {**data, "exam_id": int(m.group(1)), "app_id": a["app_id"], "roll_id": "",
                                        "full_name": data.get("full_name") or u["name"]}, user_id=u["id"])
            if entry["attempt_state"] != "live":
                return self.send_json({"error": "Paper unlocks automatically at the scheduled start", **entry}, 403)
            return self.send_json({**entry, **self.exam_paper(c, entry["entry_token"])})
        if path == "/api/admin/attempts":
            u = self.require(c, HR)
            if not u: return
            return self.send_json(rows(c, "SELECT t.*, u.name candidate, e.title exam FROM attempts t JOIN users u ON u.id=t.user_id JOIN exams e ON e.id=t.exam_id ORDER BY t.id DESC"))
        m = re.match(r"^/api/admin/attempts/(\d+)/mark$", path)
        if m and method == "POST":
            u = self.require(c, HR)
            if not u: return
            att = c.execute("SELECT t.status,e.questions FROM attempts t JOIN exams e ON e.id=t.exam_id WHERE t.id=?", (m.group(1),)).fetchone()
            if not att: return self.send_json({"error": "Attempt not found"}, 404)
            if att["status"] != "Submitted": return self.send_json({"error": "This paper has not been submitted yet"}, 409)
            marks, total = float(data.get("written_marks", 0)), exam_sections(json.loads(att["questions"]))["written_marks"]
            if not 0 <= marks <= total: return self.send_json({"error": f"Marks must be 0-{total:g}"}, 400)
            c.execute("UPDATE attempts SET written_marks=?, remarks=? WHERE id=?", (marks, data.get("remarks", ""), m.group(1)))
            audit(c, u["email"], "exam.mark_written", m.group(1)); c.commit()
            return self.send_json({"ok": True})
        # interviews / offers / notices
        if path == "/api/admin/interviews" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            if not one(c, "SELECT id FROM applications WHERE id=? AND deleted_at IS NULL", (data["application_id"],)):
                return self.send_json({"error": "Application not found"}, 404)
            clash = interview_clashes(c, data) if not data.get("allow_clash") else []
            if clash: return self.send_json({"error": "This time clashes with another interview", "clashes": clash}, 409)
            cur = c.execute("INSERT INTO interviews(application_id,at,venue,panel) VALUES(?,?,?,?)",
                            (data["application_id"], data.get("at", ""), data.get("venue", "True North Digital Office"),
                             data.get("panel", "")))
            self.move_applications(c, u["email"], [data["application_id"]], "Interview", "Interview scheduled")
            audit(c, u["email"], "interview.schedule", str(data["application_id"])); c.commit()
            return self.send_json({"id": cur.lastrowid})
        if path == "/api/admin/offers" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            app = c.execute("SELECT a.*, u.name candidate, j.title job FROM applications a JOIN users u ON u.id=a.user_id JOIN jobs j ON j.id=a.job_id WHERE a.id=?",
                            (data["application_id"],)).fetchone()
            if not app: return self.send_json({"error": "Application not found"}, 404)
            if app["status"] in ("Hired", "Rejected"):
                return self.send_json({"error": f"This application is already {app['status']}"}, 409)
            if float(data.get("salary") or 0) <= 0: return self.send_json({"error": "Enter the monthly salary for the offer"}, 400)
            body = offer_letter(app["candidate"], app["job"], float(data.get("salary", 0)), data.get("joining", ""))
            cur = c.execute("INSERT INTO offers(application_id,salary,joining,body,created) VALUES(?,?,?,?,?)",
                            (app["id"], float(data.get("salary", 0)), data.get("joining", ""), body,
                             datetime.now().isoformat(timespec="seconds")))
            self.move_applications(c, u["email"], [app["id"]], "Offer", "Offer issued")
            audit(c, u["email"], "offer.create", app["app_id"]); c.commit()
            return self.send_json({"id": cur.lastrowid, "letter": body})
        if path == "/api/notices" and method == "GET":
            return self.send_json(rows(c, "SELECT id,title,body,audience,created FROM notices WHERE deleted_at IS NULL AND COALESCE(audience,'All') IN ('All','Candidates') AND target_company IS NULL AND target_department IS NULL ORDER BY id DESC LIMIT 100"))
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
            return self.send_json({"companies": rows(c, "SELECT id,name,code,category FROM companies WHERE deleted_at IS NULL"),
                                   "departments": rows(c, "SELECT id,name,company FROM departments WHERE deleted_at IS NULL")})
        if path in ("/api/companies", "/api/departments") and method == "POST":
            u = self.require(c, HR)
            if not u: return
            if path == "/api/companies":
                cur = c.execute("INSERT INTO companies(name,code) VALUES(?,?)", (data["name"], data.get("code", "")))
            else:
                cur = c.execute("INSERT INTO departments(name,company) VALUES(?,?)", (data["name"], data.get("company", "")))
            audit(c, u["email"], path[5:] + ".create", data["name"]); c.commit(); return self.send_json({"id": cur.lastrowid})
        if path == "/api/admin/users":
            u = self.require(c, ["Super Admin", "HR"])
            if not u: return
            return self.send_json(rows(c, "SELECT id,name,email,role FROM users WHERE deleted_at IS NULL ORDER BY id"))
        if path == "/api/admin/users/role" and method == "POST":
            u = self.require(c, ["Super Admin"])
            if not u: return
            if data.get("role") not in ROLES: return self.send_json({"error": "Bad role"}, 400)
            self.set_role(c, u, int(data["user_id"]), data["role"])
            audit(c, u["email"], "user.role", f"{data['user_id']}->{data['role']}"); c.commit()
            return self.send_json({"ok": True})
        if path == "/api/admin/stats":
            u = self.require(c, HR)
            if not u: return
            by_status = {r["status"]: r["n"] for r in rows(c, "SELECT status, COUNT(*) n FROM applications WHERE deleted_at IS NULL GROUP BY status")}
            return self.send_json({
                "jobs": c.execute("SELECT COUNT(*) FROM jobs WHERE status='Published' AND deleted_at IS NULL").fetchone()[0],
                "applications": c.execute("SELECT COUNT(*) FROM applications WHERE deleted_at IS NULL").fetchone()[0],
                "candidates": c.execute("SELECT COUNT(*) FROM users WHERE role='Candidate'").fetchone()[0],
                "employees": c.execute("SELECT COUNT(*) FROM employees WHERE deleted_at IS NULL").fetchone()[0],
                "by_status": by_status})
        if path == "/api/admin/audit":
            u = self.require(c, HR)
            if not u: return
            return self.send_json(rows(c, "SELECT * FROM audit ORDER BY id DESC LIMIT 200"))
        # employee core
        if path == "/api/employees" and method == "GET":
            u = self.require(c, RECRUIT + ["Finance"])
            if not u: return
            return self.send_json([employee_view(u, e) for e in rows(c, "SELECT * FROM employees WHERE deleted_at IS NULL ORDER BY name")
                                   if u["role"] != "Dept Head" or e["department"] == u.get("department")])
        if path == "/api/employees" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            cur = c.execute("INSERT INTO employees(name,email,department,designation,company,basic,allowances,joined) VALUES(?,?,?,?,?,?,?,?)",
                            (data["name"], data.get("email", ""), data.get("department", ""), data.get("designation", ""),
                             data.get("company", "True North Digital"), float(data.get("basic", 0)),
                             float(data.get("allowances", 0)), data.get("joined", date.today().isoformat())))
            audit(c, u["email"], "employee.create", data["name"]); c.commit(); return self.send_json({"id": cur.lastrowid})
        if path == "/api/attendance" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            emp = one(c, "SELECT * FROM employees WHERE id=? AND deleted_at IS NULL", (data["employee_id"],))
            if not emp: return self.send_json({"error": "Employee not found"}, 404)
            today = date.today().isoformat()
            self.record_attendance(c, emp, today, "out" if data.get("action") == "out" else "in", source="hr")
            audit(c, u["email"], "attendance.mark", f"{emp['name']} {data.get('action', 'in')}"); c.commit()
            return self.send_json(rows(c, "SELECT * FROM attendance WHERE day=?", (today,)))
        if path == "/api/attendance":
            u = self.require(c, RECRUIT)
            if not u: return
            dept = u.get("department") if u["role"] == "Dept Head" else None
            return self.send_json(rows(c, "SELECT a.*, e.name FROM attendance a JOIN employees e ON e.id=a.employee_id WHERE (? IS NULL OR e.department=?) ORDER BY a.id DESC LIMIT 100", (dept, dept)))
        if path == "/api/leaves" and method == "GET":
            u = self.require(c, RECRUIT)
            if not u: return
            dept = u.get("department") if u["role"] == "Dept Head" else None
            return self.send_json(rows(c, "SELECT l.*, e.name FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE (? IS NULL OR e.department=?) ORDER BY l.id DESC", (dept, dept)))
        if path == "/api/leaves" and method == "POST":
            u = self.require(c)
            if not u: return
            res = self.apply_leave(c, u, data); c.commit()
            return self.send_json(res)
        m = re.match(r"^/api/leaves/(\d+)/(approve|reject)$", path)
        if m and method == "POST":
            u = self.require(c, RECRUIT)
            if not u: return
            res = self.decide_leave(c, u, int(m.group(1)), m.group(2)); c.commit()
            return self.send_json(res)
        if path == "/api/payroll":
            u = self.require(c, list(PAY_ROLES))
            if not u: return
            out = []
            for e in rows(c, "SELECT * FROM employees WHERE deleted_at IS NULL"):
                out.append({**e, "pay": payroll_calc(e["basic"], e["allowances"],
                            float(qs.get("deductions", 0)), int(qs.get("absent_days", 0)))})
            return self.send_json(out)
        m = re.match(r"^/api/payroll/(\d+)/payslip$", path)
        if m:
            u = self.require(c)
            if not u: return
            e = c.execute("SELECT * FROM employees WHERE id=?", (m.group(1),)).fetchone()
            mine = self.my_employee(c, u)
            if u["role"] not in PAY_ROLES and (not mine or not e or mine["id"] != e["id"]):
                return self.send_json({"error": "You can open only your own payslip"}, 403)
            if not e: return self.send_json({"error": "Not found"}, 404)
            return self.send_text(payslip_html(dict(e), payroll_calc(e["basic"], e["allowances"])))
        # ----- homepage portals / profile strength -----
        if path == "/api/portals":
            return self.send_json({"portals": PORTALS, "company_categories": COMPANY_CATEGORIES,
                                   "companies": rows(c, "SELECT name,code,category FROM companies WHERE deleted_at IS NULL"),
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
            a = self.guest_identity(c, data)
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            tok = secrets.token_urlsafe(32)
            c.execute("INSERT INTO guest_sessions(token,application_id,created) VALUES(?,?,?)", (tok, a["id"], time.time()))
            c.commit()
            return self.send_json({"token": tok, "dashboard": guest_payload(c, a)})
        if path == "/api/guest/dashboard":
            owner = session_owner(c, "guest_sessions", "application_id", self.bearer())
            r = {"application_id": owner}
            if not owner: return self.send_json({"error": "Guest login required"}, 401)
            a = dict(c.execute("SELECT a.*, j.title job_title, j.company, j.department, u.name candidate, u.email, u.profile"
                               " FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE a.id=?",
                               (r["application_id"],)).fetchone())
            return self.send_json(guest_payload(c, a))
        # ----- exam check-in + written status -----
        if path == "/api/exam/checkin" and method == "POST":
            a = self.guest_identity(c, data)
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
            a = self.guest_identity(c, data)
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            return self.send_json({"app_id": a["app_id"], "status": a["status"], "results": written_status(c, a)})
        # ----- viva guest panel -----
        if path == "/api/admin/panelists" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            code = data.get("code") or free_code(c, "panelists", "PANEL")
            passcode = check_passcode(data.get("passcode"))
            try:
                cur = c.execute("INSERT INTO panelists(code,name,passcode) VALUES(?,?,?)",
                                (code, data.get("name", "Panelist"), hash_password(passcode)))
                c.commit()
            except sqlite3.IntegrityError:
                return self.send_json({"error": "Panelist code already exists"}, 409)
            audit(c, u["email"], "panelist.create", code); c.commit()
            return self.send_json({"id": cur.lastrowid, "code": code, "passcode": passcode, "note": "Shown once. Share it privately."})
        if path == "/api/admin/viva" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            panel = c.execute("SELECT id FROM panelists WHERE (code=? OR id=?) AND deleted_at IS NULL",
                              (data.get("panelist_code", ""), data.get("panelist_id", -1))).fetchone()
            if not panel: return self.send_json({"error": "Panelist not found"}, 404)
            cur = c.execute("INSERT INTO viva_sessions(application_id,panelist_id,at,venue) VALUES(?,?,?,?)",
                            (data["application_id"], panel["id"], data.get("at", ""),
                             data.get("venue", "True North Digital Office, Dhaka")))
            audit(c, u["email"], "viva.assign", str(data["application_id"])); c.commit()
            return self.send_json({"id": cur.lastrowid})
        if path == "/api/panel/login" and method == "POST":
            r = self.code_login(c, "panelists", data.get("code"), data.get("passcode", ""))
            if not r: return self.send_json({"error": "This panel ID and passcode do not match. Check both, or ask HR for a new passcode."}, 401)
            tok = secrets.token_urlsafe(32)
            c.execute("INSERT INTO panel_sessions(token,panelist_id,created) VALUES(?,?,?)", (tok, r["id"], time.time()))
            c.commit()
            return self.send_json({"token": tok, "panelist": {"code": r["code"], "name": r["name"]}})
        if path.startswith("/api/panel/"):
            sess = {"panelist_id": session_owner(c, "panel_sessions", "panelist_id", self.bearer())}
            if not sess["panelist_id"]: return self.send_json({"error": "Panelist login required"}, 401)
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
                audit(c, f"panelist {sess['panelist_id']}", "viva.score", f"session {v['id']}"); c.commit()
                return self.send_json({"ok": True, "score": score})
        # ----- external examiner (blind marking) -----
        if path == "/api/admin/examiners" and method == "POST":
            u = self.require(c, HR)
            if not u: return
            code = data.get("code") or free_code(c, "examiners", "EXAMINER")
            passcode = check_passcode(data.get("passcode"))
            try:
                cur = c.execute("INSERT INTO examiners(code,name,passcode) VALUES(?,?,?)",
                                (code, data.get("name", "Examiner"), hash_password(passcode)))
                c.commit()
            except sqlite3.IntegrityError:
                return self.send_json({"error": "Examiner code already exists"}, 409)
            audit(c, u["email"], "examiner.create", code); c.commit()
            return self.send_json({"id": cur.lastrowid, "code": code, "passcode": passcode, "note": "Shown once. Share it privately."})
        if path == "/api/examiner/login" and method == "POST":
            r = self.code_login(c, "examiners", data.get("code"), data.get("passcode", ""))
            if not r: return self.send_json({"error": "This examiner ID and passcode do not match. Check both, or ask HR for a new passcode."}, 401)
            tok = secrets.token_urlsafe(32)
            c.execute("INSERT INTO examiner_sessions(token,examiner_id,created) VALUES(?,?,?)", (tok, r["id"], time.time()))
            c.commit()
            return self.send_json({"token": tok, "examiner": {"code": r["code"], "name": r["name"]}})
        if path.startswith("/api/examiner/"):
            sess = {"examiner_id": session_owner(c, "examiner_sessions", "examiner_id", self.bearer())}
            if not sess["examiner_id"]: return self.send_json({"error": "Examiner login required"}, 401)
            if path == "/api/examiner/queue":
                queue = []
                for t in rows(c, "SELECT t.id, t.answers, e.title exam, e.questions FROM attempts t"
                                 " JOIN exams e ON e.id=t.exam_id WHERE t.status='Submitted'"
                                 " AND t.id NOT IN (SELECT attempt_id FROM examiner_marks WHERE examiner_id=?)"
                                 # once HR assigns a script, only its assigned examiners see it
                                 " AND (NOT EXISTS (SELECT 1 FROM examiner_assignments x WHERE x.attempt_id=t.id)"
                                 "  OR EXISTS (SELECT 1 FROM examiner_assignments x WHERE x.attempt_id=t.id AND x.examiner_id=?))"
                                 " ORDER BY t.id", (sess["examiner_id"], sess["examiner_id"])):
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
                if not t or t["status"] != "Submitted": return self.send_json({"error": "Attempt not found"}, 404)
                assigned = [r["examiner_id"] for r in rows(c, "SELECT examiner_id FROM examiner_assignments WHERE attempt_id=?", (t["id"],))]
                if assigned and sess["examiner_id"] not in assigned:
                    return self.send_json({"error": "This script is not assigned to you"}, 403)
                total = sum(float(q.get("marks", 0)) for q in json.loads(t["questions"]) if q.get("type") == "written")
                marks = float(data.get("marks", -1))
                if not 0 <= marks <= total:
                    return self.send_json({"error": f"Marks must be 0-{total:g}"}, 400)
                try:
                    c.execute("INSERT INTO examiner_marks(attempt_id,examiner_id,marks,remarks,created) VALUES(?,?,?,?,?)",
                              (t["id"], sess["examiner_id"], marks, data.get("remarks", ""),
                               datetime.now().isoformat(timespec="seconds")))
                    c.execute("UPDATE examiner_assignments SET status='Marked' WHERE attempt_id=? AND examiner_id=?", (t["id"], sess["examiner_id"]))
                    audit(c, f"examiner {sess['examiner_id']}", "examiner.mark", f"attempt {t['id']}"); c.commit()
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
                    if not self.guest_identity(c, {"app_id": a["app_id"], "mobile": data.get("mobile")}):
                        return self.send_json({"error": "Onboarding token or registered mobile does not match"}, 401)
            else:
                a = self.guest_identity(c, data)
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
                                       "status": a["status"], "appointment_letter": letter if offer else "Appointment Letter: available after HR approves your offer.",
                                       "letter_approved": bool(offer),
                                       "offer_decision": ob["offer_decision"],
                                       "offer_decided_at": ob["offer_decided_at"],
                                       "onboarding_status": ob["status"],
                                       "offer": {"salary": offer["salary"], "joining": offer["joining"]} if offer else None,
                                       "form": json.loads(ob["form"] or "{}"),
                                       "checklist": ["nid", "photo", "education_certificate"]})
            if path == "/api/joining/appointment-letter":
                if not offer:
                    return self.send_json({"error": "Appointment letter is available after HR approves your offer"}, 403)
                paras = "".join(f"<p>{esc(p)}</p>" for p in letter.split("\n\n")[1:])
                return self.send_text(print_doc("Appointment Letter", f"TN-APT-{a['app_id']}", paras, a["company"]))
            if path == "/api/joining/offer-decision":
                decision = str(data.get("decision", "")).lower()
                if decision not in ("accept", "decline"):
                    return self.send_json({"error": "Decision must be accept or decline"}, 400)
                if ob["offer_decision"]:
                    return self.send_json({"error": "Offer decision already recorded",
                                           "offer_decision": ob["offer_decision"],
                                           "offer_decided_at": ob["offer_decided_at"]}, 409)
                if decision == "accept" and (not offer or a["status"] != "Offer"):
                    return self.send_json({"error": "There is no approved offer to accept yet"}, 409)
                decided_at = datetime.now().isoformat(timespec="seconds")
                c.execute("UPDATE onboardings SET offer_decision=?, offer_decided_at=?, status=? WHERE id=?",
                          (decision, decided_at,
                           "Offer Accepted" if decision == "accept" else "Offer Declined", ob["id"]))
                if decision == "accept":
                    self.move_applications(c, a["app_id"], [a["id"]], "Hired", "Offer accepted")
                elif a["status"] != "Hired":
                    self.move_applications(c, a["app_id"], [a["id"]], "Rejected", "Declined by the candidate")
                self.emit_later(c, "offer.accepted" if decision == "accept" else "offer.declined", {"app_id": a["app_id"]})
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
            return self.send_json(self.exam_entry(c, data))
        if path == "/api/exam/waiting-room":
            sess = entry_session(c, self.bearer() or qs.get("entry_token"))
            if not sess: return self.send_json({"error": "Exam entry session required"}, 401)
            return self.send_json(waiting_payload(c, sess))
        if path == "/api/exam/paper" and method == "POST":
            return self.send_json(self.exam_paper(c, data.get("entry_token")))
        if path == "/api/exam/save" and method == "POST":
            sess = entry_session(c, data.get("entry_token"))
            if not sess: return self.send_json({"error": "Exam entry session required"}, 401)
            att = one(c, "SELECT * FROM attempts WHERE id=?", (sess["attempt_id"],))
            exam = one(c, "SELECT * FROM exams WHERE id=?", (sess["exam_id"],))
            if att["status"] == "Submitted" or att.get("state") != "live" or exam_expired(att["started"], exam["duration_min"]):
                return self.send_json({"error": "The paper is closed"}, 409)
            c.execute("UPDATE attempts SET answers=? WHERE id=?", (json.dumps(clean_answers(data.get("answers"))), att["id"])); c.commit()
            return self.send_json({"saved": True, "saved_at": datetime.now().isoformat(timespec="seconds")})
        if path == "/api/exam/proctor-event" and method == "POST":
            sess = entry_session(c, data.get("entry_token"))
            if not sess: return self.send_json({"error": "Exam entry session required"}, 401)
            att = dict(c.execute("SELECT * FROM attempts WHERE id=?", (sess["attempt_id"],)).fetchone())
            if att["status"] == "Submitted":
                return self.send_json({"error": "This attempt is already submitted", "attempt_state": att.get("state")}, 409)
            if att.get("state") == "waiting":  # the paper is not visible yet, so nothing to protect
                return self.send_json({"logged": False, "leave_count": 0, "action": "none", "reason": "", "warning_seconds": 0})
            kind = str(data.get("kind", "event"))[:40]
            away = max(0.0, float(data.get("away_seconds", 0) or 0))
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
                answers = clean_answers(data.get("answers")) or json.loads(att["answers"] or "{}")
                state = self.finish_attempt(c, att, exam, answers, True, decision["reason"])
                audit(c, str(sess["application_id"]), "exam.auto_submit", decision["reason"])
                result.update({"auto_submitted": True, "attempt_state": state})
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
                             " JOIN jobs j ON j.id=a.job_id WHERE a.user_id=? AND a.deleted_at IS NULL ORDER BY a.id DESC", (u["id"],)):
                out.append({"app_id": a["app_id"], "job_title": a["job_title"], "status": a["status"],
                            "admit_cards": admit_cards_for(c, {**a, "user_id": u["id"]})})
            return self.send_json(out)
        m = re.match(r"^/api/my/admit-cards/([\w-]+)/(mcq|written)$", path, re.I)
        if m:  # signed-in candidates print from their own session
            u = self.require(c)
            if not u: return
            a = one(c, "SELECT a.*, j.title job_title, j.company FROM applications a JOIN jobs j ON j.id=a.job_id"
                       " WHERE a.app_id=? AND a.user_id=? AND a.deleted_at IS NULL", (m.group(1), u["id"]))
            if not a: return self.send_json({"error": "Application not found"}, 404)
            card = next(x for x in admit_cards_for(c, a) if x["stage"].lower() == m.group(2).lower())
            if not card["unlocked"]: return self.send_json({"error": card["state"]}, 403)
            return self.send_text(admit_card_html({**a, "candidate": u["name"]}, card))
        if path == "/api/guest/admit-cards" and method == "POST":
            a = self.guest_identity(c, data)
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            return self.send_json({"app_id": a["app_id"], "status": a["status"],
                                   "admit_cards": admit_cards_for(c, a),
                                   "note": "Admit cards unlock sequentially as you qualify each stage."})
        if path == "/api/guest/admit-card-print" and method == "POST":
            a = self.guest_identity(c, data)
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            stage = str(data.get("stage", "MCQ")).title()
            card = next((x for x in admit_cards_for(c, a) if x["stage"].lower() == stage.lower()), None)
            if not card: return self.send_json({"error": "Unknown admit card stage"}, 400)
            if not card["unlocked"]:
                return self.send_json({"error": card["state"], "admit_card": card}, 403)
            return self.send_text(admit_card_html(a, card))
        # ----- written portal gate + selection-only status -----
        if path in ("/api/guest/written-portal", "/api/guest/selection-status") and method == "POST":
            a = self.guest_identity(c, data)
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            att = c.execute("SELECT t.*, e.selection_only, e.pass_marks, e.starts_at, e.duration_min, e.title exam"
                            " FROM attempts t JOIN exams e ON e.id=t.exam_id"
                            " WHERE t.application_id=? AND t.status='Submitted' ORDER BY t.id DESC",
                            (a["id"],)).fetchone()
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
            state = secrets.token_urlsafe(24)
            return self.send_json({"url": google_auth_url(state)}, headers={
                "Set-Cookie": f"tnhr_gstate={state}; Path=/api/auth/google; Max-Age=600; HttpOnly; SameSite=Lax"
                              + ("; Secure" if google_redirect_uri().startswith("https") else "")})
        if path == "/api/auth/google/callback":
            return self.google_callback(c, qs)
        if path == "/api/auth/google/finish" and method == "POST":
            entry = GOOGLE_TICKETS.pop(str(data.get("ticket", "")), None)
            if not entry or time.time() - entry[1] > 60:
                return self.send_json({"error": "The Google sign-in has expired. Try again."}, 401)
            return self._login(c, entry[0])
        if path == "/api/auth/unified-login" and method == "POST":
            return self.password_login(c, data, guests=True)
        if path == "/api/auth/change-password" and method == "POST":
            u = self.require(c)
            if not u: return
            if not verify_password(data.get("current_password", ""), u["pw"]):
                return self.send_json({"error": "Current password does not match"}, 401)
            if len(data.get("new_password", "")) < 8:
                return self.send_json({"error": "New password must be 8+ characters"}, 400)
            if data["new_password"] == data["current_password"]:
                return self.send_json({"error": "Choose a password different from the current one"}, 400)
            c.execute("UPDATE users SET pw=?, must_change_password=0 WHERE id=?",
                      (hash_password(data["new_password"]), u["id"]))
            c.execute("DELETE FROM sessions WHERE user_id=? AND token<>?", (u["id"], self.bearer()))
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
            if u["role"] != "Super Admin" and role not in DELEGABLE_ROLES:
                return self.send_json({"error": f"Only a Super Admin can create a {role} account"}, 403)
            username = (data.get("username") or data["email"].split("@")[0]).strip().lower()
            if one(c, "SELECT id FROM users WHERE lower(username)=?", (username,)):
                return self.send_json({"error": "That username is already taken"}, 409)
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
            return self.send_json(org_tree(rows(c, "SELECT * FROM companies WHERE deleted_at IS NULL"),
                                           rows(c, "SELECT * FROM departments WHERE deleted_at IS NULL")))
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
            u = self.require(c)
            if not u: return
            emp = one(c, "SELECT * FROM employees WHERE id=?", (m.group(1),))
            mine = self.my_employee(c, u)
            if not (is_hr(u) or (u["role"] == "Dept Head" and emp and emp["department"] == u.get("department"))
                    or (mine and emp and mine["id"] == emp["id"])):
                return self.send_json({"error": "You cannot open this employee's history"}, 403)
            if not emp: return self.send_json({"error": "Employee not found"}, 404)
            return self.send_json({
                "employee": employee_view(u, emp),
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
            master = {**json.loads(u.get("master_cv") or "{}"), **clean_cv(data.get("master_cv") or data)}
            c.execute("UPDATE users SET master_cv=? WHERE id=?", (json.dumps(master), u["id"]))
            audit(c, u["email"], "master_cv.save", ""); c.commit()
            return self.send_json({"ok": True, "master_cv": master,
                                   "profile_strength": profile_strength({**master, "email": u["email"]}),
                                   "note": "Master CV saved for future posts. Submitted snapshots unchanged."})
        if path in ("/api/guest/master-cv", "/api/guest/master-cv/save") and method == "POST":
            a = self.guest_identity(c, data)
            if not a: return self.send_json({"error": "Application Code or mobile does not match"}, 401)
            user = dict(c.execute("SELECT * FROM users WHERE id=?", (a["user_id"],)).fetchone())
            master = json.loads(user.get("master_cv") or "{}")
            if path.endswith("/save"):
                master = {**master, **clean_cv(data.get("master_cv"))}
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
            self.check_new_account(data)
            try:
                c.execute("INSERT INTO users(name,email,pw,role,profile,status,requested_role,department)"
                          " VALUES(?,?,?,?,?,'Pending Activation',?,?)",
                          (clean(data["name"], 120), data["email"].strip().lower(), hash_password(data["password"]), "Employee",
                           json.dumps(safe_profile(data.get("profile"))), role, data.get("department", "")))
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

    # ---------- sign-in ----------
    def _login(self, c, user_id):
        tok = new_session(c, user_id)
        u = dict(c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())
        return self.send_json({"kind": "staff", "token": tok, "user": public_user(u),
                               "must_change_password": bool(u.get("must_change_password"))})

    def check_new_account(self, data):
        if rate_limited("register:" + self.client_ip(), 200, 3600):
            raise FriendlyError("Too many new accounts from this network. Please try later.", 429)
        if not valid_email(str(data.get("email", "")).strip()) or len(str(data.get("password", ""))) < 8 or not str(data.get("name", "")).strip():
            raise FriendlyError("Name, valid email and 8+ char password required")

    def throttle(self, kind, ident):
        if sign_in_blocked(kind, ident, self.client_ip()):
            raise FriendlyError("Too many failed attempts. Please wait five minutes and try again.", 429)

    def code_login(self, c, table, code, passcode):
        """Panelist/examiner row for a correct code + passcode, else None. ``table`` is a constant."""
        code = str(code or "").strip()
        self.throttle(table, code)
        r = one(c, f"SELECT * FROM {table} WHERE UPPER(code)=UPPER(?) AND deleted_at IS NULL", (code,))
        if r and verify_password(str(passcode), r["passcode"]):
            clear_failures(table, code)
            return r
        note_failure(table, code, self.client_ip())
        return None

    def password_login(self, c, data, guests):
        ident = str(data.get("identifier") or data.get("email") or data.get("username") or "").strip()
        pw = str(data.get("password", ""))
        self.throttle("login", ident)
        r = find_login_user(c, ident)
        if r and verify_password(pw, r["pw"]):
            if (r["status"] or "Active") != "Active":
                return self.send_json({"error": "Account awaiting Super Admin activation" if r["status"] == "Pending Activation"
                                       else "This account is not active. Contact HR."}, 403)
            prof = json.loads(r["profile"] or "{}")
            if prof.get("totp_enabled"):
                if not data.get("code"):
                    return self.send_json({"error": "Enter the 6-digit code from your authenticator app", "totp_required": True}, 401)
                if not verify_totp(prof.get("totp_secret", ""), data["code"]):
                    note_failure("login", ident, self.client_ip())
                    return self.send_json({"error": "That code is not correct or has expired", "totp_required": True}, 401)
            clear_failures("login", ident)
            return self._login(c, r["id"])
        if guests:
            for table, sess, col, kind in (("panelists", "panel_sessions", "panelist_id", "viva_panelist"),
                                           ("examiners", "examiner_sessions", "examiner_id", "written_examiner")):
                g = one(c, f"SELECT * FROM {table} WHERE UPPER(code)=UPPER(?) AND deleted_at IS NULL", (ident,))
                if g and verify_password(pw, g["passcode"]):
                    clear_failures("login", ident)
                    tok = secrets.token_urlsafe(32)
                    c.execute(f"INSERT INTO {sess}(token,{col},created) VALUES(?,?,?)", (tok, g["id"], time.time())); c.commit()
                    return self.send_json({"kind": kind, "token": tok, "user": {"code": g["code"], "name": g["name"]}})
        note_failure("login", ident, self.client_ip())
        return self.send_json({"error": "The user ID or email and the password do not match. Check both and try again."}, 401)

    def google_callback(self, c, qs):
        """Google sends the browser back here with a code. Only existing active accounts may sign in."""
        def back(params): return self._send(b"", "text/plain", 303, {"Location": "/#" + params})
        cookie = re.search(r"tnhr_gstate=([\w-]+)", self.headers.get("Cookie", ""))
        if not google_oauth_config()["configured"]: return back("google_error=not_configured")
        if not cookie or not hmac.compare_digest(cookie.group(1), qs.get("state", "")) or not qs.get("code"):
            return back("google_error=cancelled")
        try:
            info = google_exchange(qs["code"])
        except Exception as exc:
            log.warning("google sign-in failed: %s", exc)
            return back("google_error=failed")
        u = one(c, "SELECT * FROM users WHERE lower(email)=? AND deleted_at IS NULL", (info["email"].lower(),))
        if not u or (u["status"] or "Active") != "Active": return back("google_error=no_account")
        if json.loads(u["profile"] or "{}").get("totp_enabled"): return back("google_error=two_step")
        ticket = secrets.token_urlsafe(24)
        GOOGLE_TICKETS[ticket] = (u["id"], time.time())
        audit(c, u["email"], "auth.google"); c.commit()
        return back("google=" + ticket)

    def guest_identity(self, c, data):
        """Application for a matching code + mobile, or for a signed-in guest session."""
        code = str(data.get("code") or data.get("app_id") or "").strip()
        owner = session_owner(c, "guest_sessions", "application_id", self.bearer())
        if owner:
            a = one(c, "SELECT a.*, j.title job_title, j.company, j.department, u.name candidate, u.email, u.profile"
                       " FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id"
                       " WHERE a.id=? AND a.deleted_at IS NULL", (owner,))
            if a and (not code or code.upper() == a["app_id"].upper()):
                return a
        self.throttle("guest", code)
        a = find_application_by_code_mobile(c, code, data.get("mobile"))
        if not a:
            note_failure("guest", code, self.client_ip())
        return a

    # ---------- exam hall: one guarded door for guests and signed-in candidates ----------
    def exam_entry(self, c, data, user_id=None):
        exam = one(c, "SELECT * FROM exams WHERE id=? AND status='Published' AND deleted_at IS NULL", (data.get("exam_id"),))
        if not exam: raise FriendlyError("Exam not found", 404)
        if not data.get("declaration"):
            raise FriendlyError("Please accept the one-attempt declaration to check in")
        who = str(data.get("roll_id") or data.get("roll") or data.get("code") or data.get("app_id") or "")
        self.throttle("hall", f"{exam['id']}:{who}")
        if not verify_hall_pin(data.get("hall_pin", ""), exam.get("hall_pin")):
            note_failure("hall", f"{exam['id']}:{who}", self.client_ip())
            audit(c, "exam-entry", "exam.pin_rejected", f"exam {exam['id']}"); c.commit()
            raise FriendlyError("Incorrect Exam Hall PIN. Use the PIN issued by HR for this exam.", 401)
        a = None
        if user_id:
            a = one(c, "SELECT a.*, u.email FROM applications a JOIN users u ON u.id=a.user_id WHERE a.app_id=? AND a.user_id=?",
                    (data["app_id"], user_id))
        else:
            if data.get("roll_id") or data.get("roll"):
                a = find_application_by_roll_mobile(c, data.get("roll_id") or data.get("roll"), data.get("mobile"))
            if not a and (data.get("code") or data.get("app_id")):
                a = self.guest_identity(c, data)
            if not a:
                note_failure("hall", f"{exam['id']}:{who}", self.client_ip())
                raise FriendlyError("Roll ID/Application Code or mobile does not match our records", 401)
        if data.get("email") and data["email"].strip().lower() != (a["email"] or "").lower():
            raise FriendlyError("Email does not match the application record", 401)
        if not str(data.get("full_name", "")).strip():
            raise FriendlyError("Full name is required")
        if exam.get("job_id") and a["job_id"] != exam["job_id"]:
            # same person, different post: use their application for this exam's post, if they have one
            other = one(c, "SELECT a.*, u.email FROM applications a JOIN users u ON u.id=a.user_id"
                           " WHERE a.user_id=? AND a.job_id=? AND a.deleted_at IS NULL", (a["user_id"], exam["job_id"]))
            if not other: raise FriendlyError("This exam is for a different post than your application", 403)
            a = other
        if a["status"] == "Rejected" or not a.get("roll"):
            raise FriendlyError("No admit card has been issued for this application", 403)
        win = exam_window_state(exam.get("starts_at"), exam["duration_min"], revised=bool(exam.get("revised")))
        if win["state"] == "Window Closed":
            raise FriendlyError("This exam window is closed", 403, window=exam_window_payload(c, exam))
        c.execute("BEGIN IMMEDIATE")  # two tabs must not create two attempts
        att = one(c, "SELECT * FROM attempts WHERE application_id=? AND exam_id=? ORDER BY id DESC", (a["id"], exam["id"]))
        if att and att["status"] == "Submitted":
            c.rollback()
            raise FriendlyError("Single attempt already used — this exam allows one attempt only", 409, attempt_state=att.get("state"))
        now_iso, state0 = datetime.now().isoformat(timespec="seconds"), "live" if win["state"] == "Live" else "waiting"
        chk = one(c, "SELECT * FROM checkins WHERE application_id=?", (a["id"],))
        email = data.get("email") or a["email"]
        if chk:
            c.execute("UPDATE checkins SET exam_id=?, roll_id=?, full_name=?, email=?, declaration=1, hall_pin_verified=1, state=? WHERE id=?",
                      (exam["id"], a.get("roll"), clean(data["full_name"], 120), email, state0, chk["id"]))
            checkin_id, checked_at = chk["id"], chk["checked_at"]
        else:
            cur = c.execute("INSERT INTO checkins(application_id,exam_id,checked_at,roll_id,full_name,email,declaration,hall_pin_verified,state)"
                            " VALUES(?,?,?,?,?,?,1,1,?)", (a["id"], exam["id"], now_iso, a.get("roll"), clean(data["full_name"], 120), email, state0))
            checkin_id, checked_at = cur.lastrowid, now_iso
        attempt_id = att["id"] if att else c.execute(
            "INSERT INTO attempts(exam_id,user_id,application_id,started,state) VALUES(?,?,?,?,?)",
            (exam["id"], a["user_id"], a["id"], parse_dt(exam.get("starts_at")) or time.time(), state0)).lastrowid
        tok = secrets.token_urlsafe(32)
        c.execute("INSERT INTO exam_entry_sessions(token,checkin_id,application_id,exam_id,attempt_id,created) VALUES(?,?,?,?,?,?)",
                  (tok, checkin_id, a["id"], exam["id"], attempt_id, time.time()))
        audit(c, a["app_id"], "exam.entry", f"exam {exam['id']} pin verified"); c.commit()
        return {"entry_token": tok, "attempt_id": attempt_id, "checked_at": checked_at, "app_id": a["app_id"], "roll": a.get("roll"),
                **waiting_payload(c, entry_session(c, tok))}

    def exam_paper(self, c, token):
        sess = entry_session(c, token)
        if not sess: raise FriendlyError("Exam entry session required", 401)
        payload = waiting_payload(c, sess)
        if payload["attempt_state"] in ("submitted", "auto-submitted"):
            raise FriendlyError("Single attempt already submitted", 409, **payload)
        if not payload["paper_unlocked"]:
            raise FriendlyError("Paper unlocks automatically at the scheduled start", 403, **payload)
        exam = one(c, "SELECT * FROM exams WHERE id=?", (sess["exam_id"],))
        att = one(c, "SELECT * FROM attempts WHERE id=?", (sess["attempt_id"],))
        if exam_expired(att["started"], exam["duration_min"]):
            self.finish_attempt(c, att, exam, json.loads(att["answers"] or "{}"), True, "timer expired"); c.commit()
            raise FriendlyError("Time is over. Your saved answers were submitted.", 409, attempt_state="auto-submitted")
        safe = [{k: v for k, v in q.items() if k != "answer"} for q in json.loads(exam["questions"])]
        return {**payload, "questions": safe, "answers": json.loads(att["answers"] or "{}"), "duration_min": exam["duration_min"],
                "seconds_left": max(0, int(att["started"] + exam["duration_min"] * 60 - time.time())), "shared_timer": True,
                "note": "One shared timer covers Section A (MCQ) + Section B (Written). Strict screen-lock proctoring is active."}

    def exam_submit(self, c, exam_id, data):
        """Submit by entry token (guests) or by the signed-in owner of the attempt. Never returns marks."""
        sess = entry_session(c, data.get("entry_token"))
        if sess and sess["exam_id"] == exam_id:
            att = one(c, "SELECT * FROM attempts WHERE id=?", (sess["attempt_id"],))
        else:
            u = self.current_user(c)
            if not u: raise FriendlyError("Exam entry session required", 401)
            att = one(c, "SELECT * FROM attempts WHERE id=? AND user_id=? AND exam_id=?", (data.get("attempt_id"), u["id"], exam_id))
        if not att: raise FriendlyError("Attempt not found", 404)
        if att["status"] == "Submitted": raise FriendlyError("Already submitted", 409)
        if (att.get("state") or "live") != "live": raise FriendlyError("The paper has not started yet", 403)
        exam = one(c, "SELECT * FROM exams WHERE id=?", (exam_id,))
        end = att["started"] + exam["duration_min"] * 60
        late, answers = time.time() > end, clean_answers(data.get("answers"))
        if time.time() > end + 60:  # one minute for slow networks; after that only what was saved in time counts
            answers = json.loads(att["answers"] or "{}")
        auto = bool(data.get("auto")) or late
        state = self.finish_attempt(c, att, exam, answers, auto, "timer expired" if late else str(data.get("auto_reason") or "")[:120] or None)
        c.commit()
        return self.send_json({"submitted": True, "auto_submitted": auto, "attempt_state": state,
                               "message": "Your answers were received. HR will publish your selection status."})

    def set_role(self, c, actor, user_id, role):
        """Change a role and end the user's sessions. The last active Super Admin is protected."""
        target = one(c, "SELECT * FROM users WHERE id=?", (user_id,))
        if not target: raise FriendlyError("User not found", 404)
        if target["role"] == "Super Admin" and role != "Super Admin": self.keep_one_super_admin(c, user_id)
        c.execute("UPDATE users SET role=? WHERE id=?", (role, user_id))
        c.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))

    def keep_one_super_admin(self, c, user_id):
        if not one(c, "SELECT id FROM users WHERE role='Super Admin' AND COALESCE(status,'Active')='Active' AND deleted_at IS NULL AND id<>?", (user_id,)):
            raise FriendlyError("At least one active Super Admin must remain", 409)

    # ---------- read-only API for other systems ----------
    def api_key(self, c):
        """The active API key sent with this request, or None after answering 401."""
        key = self.headers.get("X-API-Key") or self.bearer()
        self.throttle("apikey", self.client_ip())
        digest, rec = hashlib.sha256(key.encode()).hexdigest(), None
        for r in rows(c, "SELECT * FROM hr_records WHERE kind='api_key' AND status='Active' AND deleted_at IS NULL") if key else []:
            if hmac.compare_digest(json.loads(r["data"] or "{}").get("secret_hash", ""), digest): rec = r
        if not rec:
            note_failure("apikey", self.client_ip(), self.client_ip())
            self.send_json({"error": "A valid X-API-Key header is required"}, 401)
        return rec

    def api_read(self, c, rec, name, limit, offset, action="api.read") -> dict:
        """One page of a data set, written to the audit log. The caller has checked the key's scope."""
        limit, offset = min(500, max(1, limit)), max(0, offset)
        total = c.execute(f"SELECT COUNT(*) FROM ({API_QUERIES[name]})").fetchone()[0]
        data = rows(c, API_QUERIES[name] + " ORDER BY 1 LIMIT ? OFFSET ?", (limit, offset))
        audit(c, f"api-key {rec['id']}", action, f"{name} {offset}+{len(data)}"); c.commit()
        return {"data": data, "total": total, "limit": limit, "offset": offset}

    def api_v1(self, method, path, qs, c):
        rec = self.api_key(c)
        if not rec: return
        name = path[8:]
        if name not in API_QUERIES: return self.send_json({"error": "Not found"}, 404)
        if method != "GET": return self.send_json({"error": "API keys are read-only"}, 405)
        if name not in (json.loads(rec["data"]).get("scopes") or []): return self.send_json({"error": f"This key has no '{name}' permission"}, 403)
        return self.send_json(self.api_read(c, rec, name, int(qs.get("limit", 100)), int(qs.get("offset", 0))))

    # ---------- attendance devices (ZKTeco ADMS style push) ----------
    def device_push(self, method, path, qs, c):
        """Accept punches only from devices HR approved. New serials are listed as Pending."""
        text = lambda s, code=200: self.send_text(s, "text/plain", code)  # noqa: E731
        sn, ip, now = str(qs.get("SN", ""))[:40], self.client_ip(), datetime.now().isoformat(timespec="seconds")
        raw = self.raw_body() if method == "POST" else b""
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,40}", sn): return text("ERROR: bad serial", 400)
        allowed = [x.strip() for x in str(get_setting(c, "device_allowed_ips", "") or "").split(",") if x.strip()]
        if allowed and ip not in allowed: return text("ERROR: address not allowed", 403)
        dev = one(c, "SELECT * FROM devices WHERE sn=?", (sn,))
        if not dev:
            if c.execute("SELECT COUNT(*) FROM devices WHERE status='Pending'").fetchone()[0] < 50:
                c.execute("INSERT INTO devices(sn,status,last_seen,last_ip,created) VALUES(?,'Pending',?,?,?)", (sn, now, ip, now)); c.commit()
            return text("ERROR: device waiting for approval", 403)
        c.execute("UPDATE devices SET last_seen=?,last_ip=? WHERE id=?", (now, ip, dev["id"])); c.commit()
        if dev["status"] != "Active": return text("ERROR: device not approved", 403)
        if path == "/iclock/cdata" and method == "GET":
            return text(f"GET OPTION FROM: {sn}\nATTLOGStamp=None\nOPERLOGStamp=9999\nATTPHOTOStamp=None\nErrorDelay=30\nDelay=10\n"
                        "TransTimes=00:00;14:05\nTransInterval=1\nTransFlag=TransData AttLog\nTimeZone=6\nRealtime=1\nEncrypt=None\n")
        if path == "/iclock/cdata" and str(qs.get("table", "")).upper() == "ATTLOG":
            stored = self.store_punches(c, sn, parse_attlog(raw.decode("utf-8", "replace"))); c.commit()
            return text(f"OK: {stored['received']}")
        return text("OK")
