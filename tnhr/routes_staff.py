"""Staff workspace endpoints (/api/staff/*) and public information pages."""
from __future__ import annotations
import csv, hashlib, hmac, io, json, os, re, secrets, sqlite3, time
from datetime import date, datetime, timedelta

from .core import *       # noqa: F401,F403
from .core import _mins
from .growth import GrowthRoutes
from .insights import Insights
from .web import FriendlyError
from .printing import *   # noqa: F401,F403
from .storage import *    # noqa: F401,F403
from .queries import *    # noqa: F401,F403
from .payroll import *    # noqa: F401,F403
from .security import *   # noqa: F401,F403
from .integrations import *  # noqa: F401,F403
from .validation import *  # noqa: F401,F403


class StaffRoutes(Insights, GrowthRoutes):
    # ---------- v0.4 staff workspace ----------
    def staff_guard(self, c, module):
        u = self.current_user(c)
        if not u: self.send_json({"error": "Login required"}, 401); return None
        if not can_access(u["role"], module):
            self.send_json({"error": f"Forbidden: {u['role']} cannot access {module}"}, 403); return None
        if u.get("must_change_password"):
            self.send_json({"error": "Set your own password first", "must_change_password": True}, 403); return None
        return u

    def staff_dispatch(self, method, path, qs, c, data):
        # returns True if handled
        today = date.today().isoformat()
        def J(obj, code=200): self.send_json(obj, code); return True
        # public improvement endpoints
        if path in ("/faq", "/privacy", "/terms", "/notices-page", "/status"):
            pages = {"faq": ("Frequently Asked Questions", "<p>How do I apply? Open Careers, choose a circular, complete the CV form and submit. Track status in Guest Dashboard with your Application Code + mobile.</p><p>How does the exam work? Check in with your Hall PIN in the waiting room; the paper unlocks at start time. You have one attempt.</p>"),
                     "privacy": ("Privacy Policy", "<p>We collect application and employee data only for recruitment and HR administration. Submitted CV snapshots are locked. Sandbox demo data is fictional.</p>"),
                     "terms": ("Terms of Use", "<p>Use this portal honestly; one exam attempt per candidate; false information may cancel candidature.</p>"),
                     "notices-page": ("Notices", "".join(f"<p><b>{esc(n['title'])}</b> — {esc(n['body'])}</p>" for n in rows(c,"SELECT * FROM notices WHERE deleted_at IS NULL AND COALESCE(audience,'All') IN ('All','Candidates') AND target_company IS NULL AND target_department IS NULL ORDER BY id DESC LIMIT 20")) or "<p>No notices yet.</p>"),
                     "status": ("System Status", "<p>The website and its database are working.</p>")}
            t, b = pages[path[1:]]
            self.send_text(print_doc(t, "TN-" + path[1:].upper(), b, public=True)); return True
        if path == "/brand":  # the page itself checks for an administrator
            self.send_response(302); self.send_header("Location", "/#/staff/brand"); self.send_header("Content-Length", "0"); self.end_headers(); return True
        m = re.match(r"^/job/(\d+)$", path)
        if m:
            j = one(c, "SELECT * FROM jobs WHERE id=? AND deleted_at IS NULL AND status<>'Draft'", (m.group(1),))
            if not j: return J({"error": "Job not found"}, 404)
            title = j["title"]; j = {k: esc(v) for k, v in j.items()} | {"id": j["id"]}
            self.send_text(print_doc(title, f"JOB-{j['id']:04d}",
                f"<p><b>{j['company']}</b> · {j['department']} · {j['location']} · {j['type']}</p>"
                f"<p>Vacancy: {j['vacancy']} · Deadline: {j['deadline']}</p><p>{j['description']}</p>"
                f"<p><b>Requirements:</b> {j['requirements']}</p><p><a href='/#job-{j['id']}'>Open this job and apply</a></p>", public=True))
            return True
        if path == "/api/cron/run-due" and method == "POST":
            secret = os.environ.get("TNHR_CRON_SECRET", "")
            if not secret or not hmac.compare_digest(self.headers.get("X-Cron-Secret", ""), secret):
                return J({"error": "Cron secret required (TNHR_CRON_SECRET env + X-Cron-Secret header)"}, 403)
            out = []
            for j in rows(c, "SELECT * FROM automation_jobs WHERE enabled=1"):
                if job_due(j["last_run"], j["interval_min"], time.time(), bool(j["enabled"])):
                    out.append(self.run_automation_job(c, j["name"], "cron"))
            return J({"ran": out, "delivery": deliver_outbox()})
        if not path.startswith("/api/staff/"):
            return False
        # module from path
        seg = path.split("/")[3] if len(path.split("/")) > 3 else ""
        module_map = {"dashboard":"dashboard","employees":"employees","attendance":"attendance","leaves":"leave",
                      "payroll":"payroll","pipeline":"pipeline","exams":"exams","viva":"viva","examiners":"viva",
                      "onboarding":"onboarding","notices":"notices","reports":"reports","settings":"settings",
                      "users":"settings","audit":"settings","org":"settings","shifts":"attendance","devices":"attendance","me":"self",
                      "home":"self","growth":"self","notifications":"self","calendar":"self","analytics":"payroll","hrms":"hrms","automation":"automation",
                      "month-pack":"reports","approvals":"dashboard","search":"dashboard","backup":"settings",
                      "api-keys":"settings","webhooks":"settings","sessions":"self","totp":"self","merit":"pipeline",
                      "examiner-payments":"payroll","crm":"pipeline","ai":"dashboard","crud":"employees","trash":"employees","jobs":"pipeline","applicants":"pipeline"}
        module = module_map.get(seg, "dashboard")
        # employee self-service attendance QR/corrections allowed for Employee
        if path.startswith("/api/staff/payroll/items/") and path.endswith("/payslip"): module = "self"
        if path in ("/api/staff/notices", "/api/staff/approvals"): module = "self"
        if seg == "attendance" and any(path == "/api/staff/attendance/" + x for x in ("qr-scan","corrections")):
            module = "self"
        if re.match(r"^/api/staff/employees/\d+/id-card$", path): module = "self"  # own card; the handler checks whose it is
        if seg == "leaves": module = "self"  # each record is checked below
        if seg == "hrms": module = "self"
        u = self.staff_guard(c, module)
        if not u: return True
        role, dept = u["role"], u.get("department") or ""
        HR = role in HR_ROLES
        me = self.my_employee(c, u)
        month = check_month(qs["month"]) if qs.get("month") else today[:7]
        # ----- employee home, notifications, calendar, analytics -----
        if path == "/api/staff/home": return J(self.home_payload(c, u))
        if path.startswith("/api/staff/growth/"): return self.growth(method, path, c, u, me, data)
        if path == "/api/staff/notifications":
            if method == "POST":
                c.execute("UPDATE users SET notifications_seen=? WHERE id=?", (datetime.now().isoformat(timespec="seconds"), u["id"])); c.commit()
                u = one(c, "SELECT * FROM users WHERE id=?", (u["id"],))
            return J(self.notifications(c, u))
        if path == "/api/staff/calendar": return J(self.calendar(c, u, month))
        if path == "/api/staff/analytics":
            if not HR and role != "Finance": return J({"error": "HR or Finance only"}, 403)
            return J(self.analytics(c, u, min(24, max(3, int(qs.get("months", 6))))))
        if path == "/api/staff/me/profile" and method in ("PUT", "POST"):
            if not me: return J({"error": "No employee record is linked to your account"}, 400)
            fields = {k: clean_employee(data)[k] for k in ("phone", "emergency") if k in data}  # contact details only; pay details need HR
            for k, v in fields.items(): c.execute(f"UPDATE employees SET {k}=? WHERE id=?", (v, me["id"]))
            audit(c, u["email"], "employee.self_update", ",".join(fields)); c.commit()
            return J({"ok": True, "employee": one(c, "SELECT * FROM employees WHERE id=?", (me["id"],))})
        if path == "/api/staff/me/clock" and method == "POST":
            if not me: return J({"error": "No employee record is linked to your account"}, 400)
            if str(get_setting(c, "geo_clock_in", "1")) != "1": return J({"error": "Location clock-in is switched off. Use the office QR code."}, 403)
            geo = geofence_check(data.get("lat"), data.get("lng"), float(get_setting(c, "office_lat")), float(get_setting(c, "office_lng")), float(get_setting(c, "geofence_radius_m")))
            if not geo["ok"]:
                return J({"error": "Your location is not available. Allow location access and try again." if geo["distance_m"] is None
                          else f"You are {geo['distance_m']:.0f} m from the office. Ask HR for a correction if you are working elsewhere.", "geofence": geo}, 403)
            action, day = self.next_punch(c, me)
            r = self.record_attendance(c, me, day, action, source="geo", lat=data["lat"], lng=data["lng"], geo=geo)
            audit(c, u["email"], "attendance.clock_" + action, me["name"]); c.commit()
            return J({"action": action, "attendance": r, "geofence": geo})
        if path == "/api/staff/devices" or path.startswith("/api/staff/devices/"):
            if not HR: return J({"error": "HR only"}, 403)
            m = re.match(r"^/api/staff/devices/(\d+)/(approve|disable)$", path)
            if m and method == "POST":
                c.execute("UPDATE devices SET status=?,name=COALESCE(?,name) WHERE id=?", ("Active" if m.group(2) == "approve" else "Disabled", data.get("name"), m.group(1)))
                audit(c, u["email"], "device." + m.group(2), m.group(1)); c.commit()
            return J({"devices": rows(c, "SELECT d.*,(SELECT COUNT(*) FROM punches p WHERE p.sn=d.sn) punches FROM devices d ORDER BY id DESC"),
                      "unmatched_pins": rows(c, "SELECT pin,COUNT(*) n,MAX(at) last FROM punches WHERE employee_id IS NULL GROUP BY pin ORDER BY last DESC LIMIT 50")})
        # ----- dashboard -----
        if path == "/api/staff/dashboard":
            if role == "Employee": return J({"role": role, **self.home_payload(c, u)})
            pack = self.month_pack_data(c, today[:7])
            if role not in PAY_ROLES:
                pack = {k: v for k, v in pack.items() if not k.startswith(("payroll", "loans", "expenses"))}
            by_dept = rows(c, "SELECT department,COUNT(*) n FROM employees WHERE COALESCE(status,'Active')='Active' AND deleted_at IS NULL GROUP BY department ORDER BY n DESC")
            birthdays = [e["name"] for e in rows(c,"SELECT name,dob FROM employees WHERE deleted_at IS NULL") if e.get("dob") and e["dob"][5:]==today[5:]]
            return J({"role": role, "month_end_summary": pack, "present_today":
                      c.execute("SELECT COUNT(*) FROM attendance WHERE day=? AND check_in IS NOT NULL",(today,)).fetchone()[0],
                      "pending_leave": c.execute("SELECT COUNT(*) FROM leaves WHERE status='Pending'").fetchone()[0],
                      "open_circulars": c.execute("SELECT COUNT(*) FROM jobs WHERE status='Published' AND deadline>=? AND deleted_at IS NULL",(today,)).fetchone()[0],
                      "exams_today": c.execute("SELECT COUNT(*) FROM exams WHERE starts_at LIKE ? AND deleted_at IS NULL",(today+"%",)).fetchone()[0],
                      "recent_activity": rows(c, "SELECT * FROM audit ORDER BY id DESC LIMIT 10") if HR else [],
                      "headcount_by_department": by_dept, "birthdays_today": birthdays,
                      "quick_actions": ["Add employee","Publish job","Run payroll","Generate month pack","Run automation"] if HR else []})
        # ----- employees -----
        if path == "/api/staff/employees" and method == "GET":
            q = qs.get("q","").lower(); out = []
            for e in rows(c, "SELECT * FROM employees WHERE deleted_at IS NULL ORDER BY name"):
                if role == "Dept Head" and e["department"] != dept: continue
                if qs.get("company") and e["company"] != qs["company"]: continue
                if qs.get("department") and e["department"] != qs["department"]: continue
                if qs.get("status") and (e.get("status") or "Active") != qs["status"]: continue
                if q and q not in (e["name"]+e["email"]+e["department"]).lower(): continue
                out.append(employee_view(u, e))
            return J(out)
        if path == "/api/staff/employees" and method == "POST":
            if not HR: return J({"error":"HR only"},403)
            emp = {"company": "True North Digital", "joined": today, "status": "Active", **clean_employee({"name": "", **data})}
            if emp.get("email") and one(c, "SELECT id FROM employees WHERE lower(email)=? AND deleted_at IS NULL", (emp["email"].lower(),)):
                return J({"error": "Another employee already uses this email"}, 409)
            joiner = None
            if data.get("onboarding_id"):  # a hired candidate: bank and emergency details come from their own joining form
                joiner = one(c, "SELECT o.*,a.status stage,a.app_id FROM onboardings o JOIN applications a ON a.id=o.application_id WHERE o.id=?", (data["onboarding_id"],))
                if not joiner or joiner["stage"] != "Hired": return J({"error": "The candidate has not accepted the offer yet"}, 409)
                if joiner["employee_id"]: return J({"error": "This candidate already has an employee record"}, 409)
                form = json.loads(joiner["form"] or "{}")
                contact = " ".join(str(form.get(k) or "").strip() for k in ("emergency_name", "emergency_phone")).strip()
                emp = {**clean_employee({k: v for k, v in {"bank_name": form.get("bank_name"), "bank_account": form.get("bank_account"), "emergency": contact}.items() if v}), **emp}
            cur = c.execute(f"INSERT INTO employees({','.join(emp)}) VALUES({','.join('?' * len(emp))})", list(emp.values()))
            if joiner: c.execute("UPDATE onboardings SET employee_id=? WHERE id=?", (cur.lastrowid, joiner["id"]))
            audit(c,u["email"],"employee.create",f"{data['name']} {joiner['app_id'] if joiner else ''}".strip()); c.commit(); return J({"id":cur.lastrowid})
        m = re.match(r"^/api/staff/employees/(\d+)(/id-card)?$", path)
        if m:
            e = c.execute("SELECT * FROM employees WHERE id=?",(m.group(1),)).fetchone()
            if not e: return J({"error":"Not found"},404)
            e = dict(e)
            if not HR and not (me and me["id"] == e["id"]) and not (role == "Dept Head" and e["department"] == dept):
                return J({"error":"You can open only your own department's records"},403)
            if m.group(2):
                body = f"""<div style="display:flex;gap:20px"><div class="photo">Photo</div><table>
                <tr><th>Name</th><td>{esc(e['name'])}</td></tr><tr><th>Designation</th><td>{esc(e['designation'])}</td></tr>
                <tr><th>Department</th><td>{esc(e['department'])}</td></tr><tr><th>Company</th><td>{esc(e['company'])}</td></tr>
                <tr><th>Employee ID</th><td>TN-EMP-{e['id']:04d}</td></tr><tr><th>Joined</th><td>{esc(e['joined'])}</td></tr></table></div>
                <div class="qr" data-qr="TN-EMP-{e['id']:04d}">QR</div>"""
                self.send_text(print_doc("Employee ID Card", f"TN-EMP-{e['id']:04d}", body, e["company"])); return True
            if method in ("PUT","POST"):
                if not HR: return J({"error":"HR only"},403)
                changes = clean_employee(data)
                for k, v in changes.items(): c.execute(f"UPDATE employees SET {k}=? WHERE id=?", (v, e["id"]))
                audit(c,u["email"],"employee.update",f"{e['name']}: {', '.join(changes)}"); c.commit()
                return J(dict(c.execute("SELECT * FROM employees WHERE id=?",(e["id"],)).fetchone()))
            return J(employee_view(u, e))
        # ----- attendance / auto attendance -----
        if path == "/api/staff/attendance" and method == "GET":
            day = check_date(qs.get("date")) or today
            only = dept if role == "Dept Head" else None
            roster = rows(c,"SELECT e.id employee_id,e.name,e.department,a.day,a.check_in,a.check_out,a.status,a.source,a.late_min,a.overtime_min,a.early_leave_min,a.flags,a.geofence_ok FROM employees e LEFT JOIN attendance a ON a.employee_id=e.id AND a.day=? WHERE COALESCE(e.status,'Active')='Active' AND e.deleted_at IS NULL AND (? IS NULL OR e.department=?) ORDER BY e.name",(day,only,only))
            leave = {r["employee_id"]: r["kind"] for r in rows(c,"SELECT employee_id,kind FROM leaves WHERE status='Approved' AND start<=? AND end>=?",(day,day))}
            for r in roster: r["on_leave"] = leave.get(r["employee_id"])
            return J({"date":day,"roster":roster,"holiday":self.holidays(c).get(day),
                      "counts":{"present":sum(1 for r in roster if r["check_in"]),"late":sum(1 for r in roster if (r["late_min"] or 0)>0),
                                "absent":sum(1 for r in roster if r["status"]=="Absent")},
                      "on_leave":sum(1 for r in roster if r["on_leave"])})
        if path == "/api/staff/attendance/mark" and method == "POST":
            if not HR: return J({"error":"HR only"},403)
            e = one(c,"SELECT * FROM employees WHERE id=? AND deleted_at IS NULL",(data["employee_id"],))
            if not e: return J({"error":"Employee not found"},404)
            r = self.record_attendance(c,e,data.get("day",today),data.get("action","in"),data.get("time"),"hr-correction")
            audit(c,u["email"],"attendance.correction",e["name"]); c.commit(); return J(r)
        if path == "/api/staff/attendance/qr" and method == "GET":
            if not HR: return J({"error":"HR display only"},403)
            company = qs.get("company","True North Digital")
            tok = qr_attendance_token(company,today,get_setting(c,"qr_secret"))
            return J({"company":company,"date":today,"token":tok,"payload":f"TNHR-ATTEND|{company}|{today}|{tok}",
                      "note":"Rotates daily. Display this QR/token at office; employees scan or enter it."})
        if path == "/api/staff/attendance/qr-scan" and method == "POST":
            if rate_limited("qr:"+u["email"],60): return J({"error":"Too many attempts"},429)
            emp = me
            if not emp and data.get("employee_id") and HR:
                emp = one(c,"SELECT * FROM employees WHERE id=? AND deleted_at IS NULL",(data["employee_id"],))
            if not emp: return J({"error":"No employee record linked to your account"},400)
            company = emp["company"]
            if not verify_qr_token(str(data.get("token","")).split("|")[-1],company,today,get_setting(c,"qr_secret")):
                return J({"error":"This QR code is old. It changes every day, so scan today's code at the office."},403)
            geo = geofence_check(data.get("lat"),data.get("lng"),float(get_setting(c,"office_lat")),
                                 float(get_setting(c,"office_lng")),float(get_setting(c,"geofence_radius_m")))
            if not geo["ok"] and not data.get("override_reason"):
                return J({"error":"Outside office geofence","geofence":geo,
                          "hint":"Enable location, or submit override_reason for HR approval."},403)
            if not geo["ok"] and data.get("override_reason"):
                cur=c.execute("INSERT INTO attendance_corrections(employee_id,day,reason,created) VALUES(?,?,?,?)",
                              (emp["id"],today,"Geofence override: "+data["override_reason"],datetime.now().isoformat(timespec="seconds")))
                c.commit(); return J({"status":"override-requested","correction_id":cur.lastrowid,"geofence":geo},202)
            action, day = self.next_punch(c, emp)
            r = self.record_attendance(c,emp,day,action,source="qr",lat=data.get("lat"),lng=data.get("lng"),geo=geo)
            c.commit(); return J({"action":action,"attendance":r,"geofence":geo})
        if path == "/api/staff/attendance/import" and method == "POST":
            if not HR: return J({"error":"HR only"},403)
            imported = skipped = 0
            for line in (data.get("csv") or "").strip().splitlines():
                parts=[x.strip() for x in line.split(",")]
                if len(parts)<3 or parts[0].lower()=="employee_id": continue
                emp_id, ts, typ = parts[0], parts[1], parts[2].lower()
                e = c.execute("SELECT * FROM employees WHERE id=? AND deleted_at IS NULL",(emp_id,)).fetchone()
                if not e: skipped+=1; continue
                try: when = datetime.fromisoformat(ts)
                except ValueError: skipped+=1; continue
                day, tm = when.date().isoformat(), when.strftime("%H:%M:%S")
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
            only = dept if role == "Dept Head" else None
            recs = rows(c,"SELECT a.*,e.name FROM attendance a JOIN employees e ON e.id=a.employee_id WHERE a.day LIKE ? AND (? IS NULL OR e.department=?) ORDER BY e.name,a.day",(month+"-%",only,only))
            if qs.get("format")=="csv" or path.endswith(".csv"):
                self.send_text(to_csv(recs,["name","day","check_in","check_out","status","late_min","overtime_min","source"]),"text/csv"); return True
            if qs.get("format")=="print":
                trs="".join(f"<tr><td>{esc(r['name'])}</td><td>{r['day']}</td><td>{r['check_in'] or ''}</td><td>{r['check_out'] or ''}</td><td>{r['status']}</td><td>{r['late_min']}</td><td>{r['overtime_min']}</td></tr>" for r in recs)
                self.send_text(print_doc("Attendance Register",f"TN-ATT-{month}",f"<table><tr><th>Employee</th><th>Date</th><th>In</th><th>Out</th><th>Status</th><th>Late (m)</th><th>OT (m)</th></tr>{trs}</table>")); return True
            summary={}
            for r in recs:
                s=summary.setdefault(r["name"],{"present":0,"absent":0,"late":0,"overtime_min":0})
                s["present"]+=1 if r["check_in"] else 0; s["absent"]+=1 if r["status"]=="Absent" else 0
                s["late"]+=1 if r["late_min"] else 0; s["overtime_min"]+=r["overtime_min"] or 0
            return J({"month":month,"records":recs,"summary":summary})
        if path == "/api/staff/attendance/corrections" and method=="POST":
            emp_id = int(data.get("employee_id") or (me["id"] if me else 0))
            if not emp_id: return J({"error":"employee_id required"},400)
            if not HR and (not me or me["id"] != emp_id): return J({"error":"Self only"},403)
            day = check_date(data.get("day")) or today
            if day > today: return J({"error":"The date is in the future"},400)
            if not str(data.get("reason") or "").strip(): return J({"error":"Give a reason for the correction"},400)
            for k in ("requested_in","requested_out"):
                if data.get(k) and not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d(:[0-5]\d)?", str(data[k])): return J({"error":"Enter the time like 09:05"},400)
            cur=c.execute("INSERT INTO attendance_corrections(employee_id,day,requested_in,requested_out,reason,created) VALUES(?,?,?,?,?,?)",
                          (emp_id,day,data.get("requested_in") or None,data.get("requested_out") or None,data.get("reason",""),datetime.now().isoformat(timespec="seconds")))
            c.commit(); return J({"id":cur.lastrowid,"status":"Pending"})
        if path == "/api/staff/attendance/corrections" and method=="GET":
            return J(rows(c,"SELECT ac.*,e.name FROM attendance_corrections ac JOIN employees e ON e.id=ac.employee_id WHERE (? OR e.id=? OR (?='Dept Head' AND e.department=?)) ORDER BY ac.id DESC LIMIT 300",(HR,me["id"] if me else 0,role,dept)))
        m=re.match(r"^/api/staff/attendance/corrections/(\d+)/(approve|reject)$",path)
        if m and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            corr=c.execute("SELECT * FROM attendance_corrections WHERE id=?",(m.group(1),)).fetchone()
            if not corr: return J({"error":"Not found"},404)
            if corr["status"]!="Pending": return J({"error":f"This request is already {corr['status']}"},409)
            if me and me["id"]==corr["employee_id"] and role!="Super Admin": return J({"error":"You cannot approve your own request"},403)
            status="Approved" if m.group(2)=="approve" else "Rejected"
            c.execute("UPDATE attendance_corrections SET status=?,decided_by=? WHERE id=?",(status,u["email"],corr["id"]))
            if status=="Approved":
                e=dict(c.execute("SELECT * FROM employees WHERE id=?",(corr["employee_id"],)).fetchone())
                if corr["requested_in"]: self.record_attendance(c,e,corr["day"],"in",corr["requested_in"],"correction-approved")
                if corr["requested_out"]: self.record_attendance(c,e,corr["day"],"out",corr["requested_out"],"correction-approved")
                if not corr["requested_in"] and not corr["requested_out"]:
                    self.record_attendance(c,e,corr["day"],"in",(corr["created"] or "")[11:19] or None,"geofence-override-approved")
            audit(c,u["email"],"attendance.correction."+m.group(2),str(corr["id"])); c.commit()
            return J({"ok":True,"status":status})
        if path == "/api/staff/shifts":
            if method=="POST":
                if not HR: return J({"error":"HR only"},403)
                for k in ("start","end"):
                    if data.get(k) and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d",str(data[k])): return J({"error":"Enter the time like 09:00"},400)
                cur=c.execute("INSERT INTO shifts(name,start,end,grace_min,weekly_off) VALUES(?,?,?,?,?)",
                              (data["name"],data.get("start","09:00"),data.get("end","18:00"),int(data.get("grace_min",15)),data.get("weekly_off","Friday")))
                audit(c,u["email"],"shift.create",data["name"]); c.commit(); return J({"id":cur.lastrowid})
            return J(rows(c,"SELECT s.*,(SELECT COUNT(*) FROM employees e WHERE e.shift_id=s.id AND e.deleted_at IS NULL) people FROM shifts s"))
        if path == "/api/staff/shifts/assign" and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            if not one(c,"SELECT id FROM shifts WHERE id=?",(data["shift_id"],)): return J({"error":"Shift not found"},404)
            audit(c,u["email"],"shift.assign",json.dumps(data)[:200])
            if data.get("department"):
                c.execute("UPDATE employees SET shift_id=? WHERE department=?",(data["shift_id"],data["department"]))
            else:
                c.execute("UPDATE employees SET shift_id=? WHERE id=?",(data["shift_id"],data["employee_id"]))
            c.commit(); return J({"ok":True})
        # ----- leave -----
        if path == "/api/staff/leaves" and method == "GET":
            out = rows(c,"SELECT l.*,e.name,e.department FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE (? OR e.id=? OR (?='Dept Head' AND e.department=?)) ORDER BY l.id DESC LIMIT 500",
                       (HR, me["id"] if me else 0, role, dept))
            return J({"leaves":out,"balances":self.leave_balances(c,me["id"]) if me else [],"can_decide":HR or role=="Dept Head","my_employee_id":me["id"] if me else None,
                      "calendar":[{"date":x["start"],"end":x["end"],"name":x["name"],"kind":x["kind"]} for x in out if x["status"]=="Approved"]})
        if path == "/api/staff/leaves" and method == "POST":
            res = self.apply_leave(c, u, data); c.commit(); return J(res)
        m=re.match(r"^/api/staff/leaves/(\d+)/(approve|reject)$",path)
        if m and method=="POST":
            res = self.decide_leave(c, u, int(m.group(1)), m.group(2)); c.commit(); return J(res)
        m=re.match(r"^/api/staff/leaves/balance/(\d+)$",path)
        if m:
            e = one(c,"SELECT id,department FROM employees WHERE id=?",(m.group(1),))
            if not e: return J({"error":"Not found"},404)
            if not HR and not (me and me["id"]==e["id"]) and not (role=="Dept Head" and e["department"]==dept): return J({"error":"Self only"},403)
            return J(self.leave_balances(c,e["id"]))
        # ----- payroll -----
        if path == "/api/staff/payroll" and method=="GET":
            return J({**self.payroll_view(c, month), "settings": self.payroll_settings(c)})
        if path == "/api/staff/payroll/run" and method=="POST":
            res = self.run_payroll(c, data.get("month") or today[:7], u["email"]); c.commit(); return J(res)
        if path == "/api/staff/payroll/preview":
            e = one(c, "SELECT * FROM employees WHERE id=? AND deleted_at IS NULL", (qs.get("employee_id"),))
            if not e: return J({"error":"Employee not found"},404)
            i = self.payroll_inputs(c, e["id"], month)
            return J(compute_pay(e, month, self.payroll_settings(c), i["absent_days"], i["overtime_min"], sum(x[1] for x in i["loans"]), i["unpaid_leave_days"]).as_dict())
        if path == "/api/staff/payroll/disbursement":
            ready, missing = disbursement_rows([i for i in self.payroll_view(c, month)["items"] if i["status"] != "Paid"])
            if qs.get("format") == "csv":
                audit(c, u["email"], "payroll.disbursement_export", f"{month} {len(ready)} rows"); c.commit()
                self.send_text(to_csv(ready, ["employee_id","name","channel","provider","branch","routing","account","amount"]), "text/csv",
                               headers={"Content-Disposition": f'attachment; filename="disbursement-{month}.csv"'}); return True
            return J({"month": month, "ready": ready, "missing": missing, "total": round(sum(r["amount"] for r in ready), 2),
                      "note": "Generic layout. Match it to your bank's or wallet's own upload template before sending."})
        if path == "/api/staff/payroll/pay" and method == "POST":
            n = self.pay_items(c, data.get("ids") or [], u["email"]); c.commit(); return J({"ok": True, "paid": n})
        m=re.match(r"^/api/staff/payroll/items/(\d+)/(pay|payslip)$",path)
        if m:
            item=one(c,"SELECT pi.*,e.name,e.designation,e.department,e.company,r.month FROM payroll_items pi JOIN employees e ON e.id=pi.employee_id JOIN payroll_runs r ON r.id=pi.run_id WHERE pi.id=?",(m.group(1),))
            if not item: return J({"error":"Not found"},404)
            if role not in PAY_ROLES and not (me and me["id"]==item["employee_id"]): return J({"error":"You can open only your own payslip"},403)
            if m.group(2)=="pay":
                if method!="POST": return J({"error":"Use POST"},405)
                self.pay_items(c,[item["id"]],u["email"]); c.commit(); return J({"ok":True,"status":"Paid"})
            item["lines"]=json.loads(item["lines"] or "null")
            self.send_text(payslip_doc({**item,"id":item["employee_id"]},item,item["month"])); return True
        # ----- pipeline / merit / CRM -----
        if path == "/api/staff/pipeline":
            apps=rows(c,"SELECT a.*,j.title job_title,j.company,j.department,j.requirements,u.name candidate,u.email FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE a.deleted_at IS NULL AND (?<>'Dept Head' OR j.department=?) ORDER BY a.id DESC",(role,dept))
            board={}
            for st in PIPELINE:
                board[st]=[]
            for a in apps:
                cv=json.loads(a["cv"] or "{}")
                a["profile_score"]=profile_strength({**cv,"email":a["email"]})["score"]
                a["match"]=match_score(cv,{"title":a["job_title"],"requirements":a["requirements"]})
                for k in ("cv","cv_snapshot"): a.pop(k,None)
                board.setdefault(a["status"],[]).append(a)
            if qs.get("rank")=="profile":
                for st in board: board[st].sort(key=lambda x:-x["profile_score"])
            return J({"board":board,"counts":{k:len(v) for k,v in board.items()}})
        if path == "/api/staff/pipeline/move" and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            res=self.move_applications(c,u["email"],[data["application_id"]],data.get("stage"),data.get("reason",""),correction=bool(data.get("correction")))
            if not res["changed"]: return J({"error":res["skipped"][0]["reason"]},409)
            c.commit(); return J({"ok":True,"stage":data["stage"]})
        m=re.match(r"^/api/staff/applicants/(\d+)/history$",path)
        if m:
            if not HR: return J({"error":"HR only"},403)
            return J(rows(c,"SELECT from_status,to_status,actor,reason,created FROM application_events WHERE application_id=? ORDER BY id",(m.group(1),)))
        if path == "/api/staff/merit":
            if not HR: return J({"error":"HR only"},403)
            weights={"profile":float(qs.get("w_profile",.2)),"mcq":float(qs.get("w_mcq",.3)),
                     "written":float(qs.get("w_written",.3)),"viva":float(qs.get("w_viva",.2))}
            out=[]
            for a in rows(c,"SELECT a.*,j.title job_title,u.name candidate,u.email FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE a.deleted_at IS NULL AND a.status<>'Rejected' AND (?='' OR a.job_id=?)",(qs.get("job_id",""),qs.get("job_id",""))):
                cv=json.loads(a["cv"] or "{}"); prof=profile_strength({**cv,"email":a["email"]})["score"]
                att=one(c,"SELECT t.*,e.questions,(SELECT AVG(marks) FROM examiner_marks WHERE attempt_id=t.id) exam_avg FROM attempts t JOIN exams e ON e.id=t.exam_id WHERE t.application_id=? AND t.status='Submitted' ORDER BY t.id DESC",(a["id"],))
                mcq=(100*att["mcq_score"]/att["mcq_total"]) if att and att["mcq_total"] else 0
                raw=(att["written_marks"] if att["written_marks"] is not None else att["exam_avg"]) if att else None
                full=exam_sections(json.loads(att["questions"]))["written_marks"] if att else 0
                written=100*raw/full if raw is not None and full else 0
                viva_r=c.execute("SELECT AVG(score) s FROM viva_sessions WHERE application_id=? AND score IS NOT NULL",(a["id"],)).fetchone()
                viva=viva_r["s"] or 0
                out.append({"application_id":a["id"],"app_id":a["app_id"],"candidate":a["candidate"],"job":a["job_title"],
                            "profile":prof,"mcq_percent":round(mcq,1),"written":round(written,1),"viva":round(viva,1),"missing":[k for k,v in (("exam",att),("written",raw is not None or not full),("viva",viva_r["s"] is not None)) if not v],
                            "merit":merit_score(prof,mcq,written,viva,weights)})
            out.sort(key=lambda x:-x["merit"])
            for i,x in enumerate(out): x["rank"]=i+1
            return J({"weights":weights,"merit_list":out})
        if path == "/api/staff/crm" and not HR: return J({"error":"HR only"},403)
        if path == "/api/staff/crm" and method=="POST":
            cur=c.execute("INSERT INTO hr_records(kind,employee_id,title,data,status,created) VALUES('crm_note',?,?,?,?,?)",
                          (data.get("application_id"),data.get("title","Note"),
                           json.dumps({"note":data.get("note",""),"tags":data.get("tags",[]),"by":u["email"]}),"Open",datetime.now().isoformat(timespec="seconds")))
            c.commit(); return J({"id":cur.lastrowid})
        if path == "/api/staff/crm":
            return J(rows(c,"SELECT * FROM hr_records WHERE kind='crm_note' AND deleted_at IS NULL ORDER BY id DESC"))
        # ----- exams / viva / examiners -----
        if path == "/api/staff/exams":
            return J({"exams":rows(c,"SELECT id,title,duration_min,set_name,status,starts_at,venue,revised,company,selection_only,pass_marks,results_published,job_id,(SELECT COUNT(*) FROM attempts t WHERE t.exam_id=exams.id) attempts,(SELECT COUNT(*) FROM attempts t WHERE t.exam_id=exams.id AND t.status='Submitted') submitted FROM exams WHERE deleted_at IS NULL ORDER BY id DESC"),
                      "checkins":rows(c,"SELECT k.*,e.title exam,t.state attempt_state,t.leave_count FROM checkins k JOIN exams e ON e.id=k.exam_id LEFT JOIN attempts t ON t.application_id=k.application_id AND t.exam_id=k.exam_id ORDER BY k.id DESC LIMIT 100"),
                      "proctor_events":rows(c,"SELECT * FROM proctor_events ORDER BY id DESC LIMIT 100")})
        m=re.match(r"^/api/staff/exams/(\d+)/(hall-pin|publish-results|selection-only)$",path)
        if m and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            if m.group(2)=="hall-pin":
                if data.get("pin") and len(str(data["pin"]).strip())<6: return J({"error":"The Hall PIN must have at least 6 characters"},400)
                pin=str(data.get("pin") or "").strip() or ("TN-"+secrets.token_hex(3).upper())
                c.execute("UPDATE exams SET hall_pin=? WHERE id=?",(hash_password(pin),m.group(1)))
                audit(c,u["email"],"exam.hall_pin_rotate",m.group(1)); c.commit()
                return J({"hall_pin":pin,"note":"Shown once — share with candidates via HR channel."})
            if m.group(2)=="publish-results":
                on=1 if data.get("published",True) else 0
                c.execute("UPDATE exams SET results_published=? WHERE id=?",(on,m.group(1))); audit(c,u["email"],"exam.publish_results",f"{m.group(1)}={on}"); c.commit()
                return J({"ok":True,"results_published":bool(on)})
            val=1 if data.get("selection_only",True) else 0
            c.execute("UPDATE exams SET selection_only=? WHERE id=?",(val,m.group(1))); audit(c,u["email"],"exam.selection_only",f"{m.group(1)}={val}"); c.commit()
            return J({"ok":True,"selection_only":bool(val)})
        if path in ("/api/staff/viva","/api/staff/examiners"):
            return J({"panelists":rows(c,"SELECT id,code,name FROM panelists WHERE deleted_at IS NULL"),
                      "examiners":rows(c,"SELECT id,code,name FROM examiners WHERE deleted_at IS NULL"),
                      "viva_sessions":rows(c,"SELECT v.*,a.app_id,u.name candidate,p.name panelist FROM viva_sessions v JOIN applications a ON a.id=v.application_id JOIN users u ON u.id=a.user_id LEFT JOIN panelists p ON p.id=v.panelist_id ORDER BY v.id DESC"),
                      "examiner_marks":rows(c,"SELECT * FROM examiner_marks ORDER BY id DESC"),
                      "assignments":rows(c,"SELECT * FROM examiner_assignments ORDER BY id DESC"),
                      "scripts":rows(c,"SELECT t.id attempt_id,e.title exam,t.submitted,t.written_marks FROM attempts t JOIN exams e ON e.id=t.exam_id WHERE t.status='Submitted' ORDER BY t.id DESC LIMIT 200")})
        if path == "/api/staff/examiners/assign" and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            if not one(c,"SELECT id FROM attempts WHERE id=? AND status='Submitted'",(data["attempt_id"],)) or not one(c,"SELECT id FROM examiners WHERE id=? AND deleted_at IS NULL",(data["examiner_id"],)):
                return J({"error":"Choose a submitted script and an active examiner"},404)
            try:
                cur=c.execute("INSERT INTO examiner_assignments(attempt_id,examiner_id,created) VALUES(?,?,?)",
                              (data["attempt_id"],data["examiner_id"],datetime.now().isoformat(timespec="seconds")))
                audit(c,u["email"],"examiner.assign",f"{data['attempt_id']}->{data['examiner_id']}"); c.commit(); return J({"id":cur.lastrowid})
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
            ex=one(c,"SELECT * FROM examiners WHERE code=?",(data["code"],)) if data.get("code") else None
            if data.get("code") and not ex: return J({"error":"Examiner not found"},404)
            # the server counts the copies; a total sent by the browser is never trusted
            copies=one(c,"SELECT COUNT(*) n FROM examiner_marks WHERE (? IS NULL OR examiner_id=?)",(ex["id"] if ex else None,ex["id"] if ex else None))["n"]
            record={"month":check_month(data["month"]) if data.get("month") else today[:7],"code":ex["code"] if ex else "all",**examiner_payment(copies,float(get_setting(c,"examiner_rate_per_copy",50))),"approved_by":u["email"]}
            cur=c.execute("INSERT INTO hr_records(kind,title,data,status,created) VALUES('examiner_settlement',?,?,?,?)",
                          (f"Examiner settlement {record['month']}: {ex['name'] if ex else 'all examiners'}",json.dumps(record),"Approved",datetime.now().isoformat(timespec="seconds")))
            audit(c,u["email"],"examiner.settlement.approve",json.dumps(record)); c.commit(); return J({"id":cur.lastrowid,"status":"Approved","settlement":record})
        # ----- onboarding / notices -----
        if path == "/api/staff/onboarding":
            out=[]
            for o in rows(c,"""SELECT o.*,a.app_id,a.status stage,u.name candidate,u.email,COALESCE(NULLIF(json_extract(a.cv_snapshot,'$.phone'),''),u.mobile) phone,
                             j.title job_title,j.department,j.company,f.salary,f.joining FROM onboardings o JOIN applications a ON a.id=o.application_id JOIN users u ON u.id=a.user_id
                             JOIN jobs j ON j.id=a.job_id LEFT JOIN offers f ON f.id=(SELECT MAX(id) FROM offers WHERE application_id=a.id) ORDER BY o.id DESC"""):
                form=json.loads(o["form"] or "{}"); ok,missing=onboarding_complete(form)
                out.append({**o,"paperwork_complete":ok,"missing":missing,"can_create_employee":o["stage"]=="Hired" and not o["employee_id"]})
            return J(out)
        if path == "/api/staff/notices":
            if method=="POST":
                if not HR: return J({"error":"HR only"},403)
                if not str(data.get("title") or "").strip(): return J({"error":"Enter a title"},400)
                if data.get("audience","All") not in ("All","Staff","Candidates"): return J({"error":"Unknown audience"},400)
                cur=c.execute("INSERT INTO notices(title,body,audience,target_company,target_department,created) VALUES(?,?,?,?,?,?)",
                              (data["title"],data.get("body",""),data.get("audience","All"),data.get("company") or None,data.get("department") or None,datetime.now().isoformat(timespec="seconds")))
                audit(c,u["email"],"notice.create",data["title"]); c.commit(); return J({"id":cur.lastrowid})
            return J(self.staff_notices(c,u,200))
        # ----- reports / month pack -----
        if path == "/api/staff/reports":
            if role=="Dept Head": return J({"error":"HR or Finance only"},403)
            return J({"headcount_by_company":rows(c,"SELECT company,COUNT(*) n FROM employees WHERE deleted_at IS NULL AND COALESCE(status,'Active')<>'Exited' GROUP BY company"),
                      "headcount_by_department":rows(c,"SELECT department,COUNT(*) n FROM employees WHERE deleted_at IS NULL AND COALESCE(status,'Active')<>'Exited' GROUP BY department"),
                      "attendance_trend":rows(c,"SELECT substr(day,1,7) month,COUNT(*) present,SUM(late_min>0) late FROM attendance WHERE check_in IS NOT NULL GROUP BY month"),
                      "leave_trend":rows(c,"SELECT substr(start,1,7) month,SUM(days) days FROM leaves WHERE status='Approved' GROUP BY month"),
                      "recruitment_funnel":{r["status"]:r["n"] for r in rows(c,"SELECT status,COUNT(*) n FROM applications WHERE deleted_at IS NULL GROUP BY status")},
                      "attrition":{"exited":c.execute("SELECT COUNT(*) FROM employees WHERE status='Exited' AND deleted_at IS NULL").fetchone()[0],
                                   "active":c.execute("SELECT COUNT(*) FROM employees WHERE COALESCE(status,'Active')='Active' AND deleted_at IS NULL").fetchone()[0]}})
        m=re.match(r"^/api/staff/reports/(\w+)\.csv$",path)
        if m:
            kind=m.group(1)
            if not HR and not (role=="Finance" and kind=="payroll"): return J({"error":"You cannot export this report"},403)
            audit(c,u["email"],"report.export",kind); c.commit()
            data_rows={"employees":rows(c,"SELECT id,name,email,department,designation,company,status FROM employees WHERE deleted_at IS NULL"),
                       "payroll":rows(c,"SELECT r.month,e.name,i.basic,i.allowances,i.deductions,i.net,i.status FROM payroll_items i JOIN payroll_runs r ON r.id=i.run_id JOIN employees e ON e.id=i.employee_id ORDER BY r.month DESC,e.name"),
                       "attendance":rows(c,"SELECT a.day,e.name,a.check_in,a.check_out,a.status,a.late_min FROM attendance a JOIN employees e ON e.id=a.employee_id"),
                       "leaves":rows(c,"SELECT l.*,e.name FROM leaves l JOIN employees e ON e.id=l.employee_id"),
                       "applications":rows(c,"SELECT a.app_id,a.status,u.name,u.email FROM applications a JOIN users u ON u.id=a.user_id WHERE a.deleted_at IS NULL")}.get(kind)
            if data_rows is None: return J({"error":"Unknown report"},404)
            fields=list(data_rows[0].keys()) if data_rows else ["empty"]
            self.send_text(to_csv(data_rows,fields),"text/csv"); return True
        if seg == "month-pack" and role not in PAY_ROLES: return J({"error":"HR or Finance only"},403)
        if path == "/api/staff/month-pack" and method=="GET":
            pack=c.execute("SELECT * FROM month_packs WHERE month=?",(month,)).fetchone()
            data=json.loads(pack["data"]) if pack else self.month_pack_data(c,month)
            prev=(date.fromisoformat(month+"-01")-timedelta(days=1)).strftime("%Y-%m")
            prev_pack=c.execute("SELECT * FROM month_packs WHERE month=?",(prev,)).fetchone()
            prev_data=json.loads(prev_pack["data"]) if prev_pack else self.month_pack_data(c,prev)
            deltas={k:round(data[k]-prev_data[k],2) for k in ("headcount","attendance_percent","late_total","leave_taken_days","payroll_total","hires") if isinstance(data.get(k),(int,float))}
            if qs.get("format")=="print":
                show=lambda k,v: v if v == "" or not isinstance(v,(int,float)) else f"BDT {v:,.2f}" if k.startswith(("payroll","loans","expenses")) else f"{v:g}{'%' if k.endswith('percent') else ''}"
                trs="".join(f"<tr><td>{k.replace('_',' ').title()}</td><td class='num'>{show(k,v)}</td><td class='num'>{show(k,deltas.get(k,''))}</td></tr>" for k,v in data.items() if not isinstance(v,(dict,list)))
                funnel="".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k,v in data["recruitment_funnel"].items())
                self.send_text(print_doc(f"Month-End Report Pack — {month}",f"TN-MONTH-{month}",
                    f"<h3>Executive Summary</h3><table><tr><th>Metric</th><th>Value</th><th>Change</th></tr>{trs}</table>"
                    f"<h3>Recruitment Funnel</h3><table>{funnel}</table>")); return True
            if qs.get("format")=="csv":
                flat={k:v for k,v in data.items() if not isinstance(v,(dict,list))}
                self.send_text(to_csv([flat],list(flat.keys())),"text/csv"); return True
            return J({"pack":data,"previous_month":prev,"deltas":deltas,
                      "archive":[r["month"] for r in rows(c,"SELECT month FROM month_packs ORDER BY month DESC")]})
        if path == "/api/staff/month-pack/generate" and method=="POST":
            month=check_month(data.get("month",today[:7])); pack=self.month_pack_data(c,month)
            c.execute("INSERT INTO month_packs(month,data,created,created_by) VALUES(?,?,?,?) ON CONFLICT(month) DO UPDATE SET data=excluded.data,created=excluded.created",
                      (month,json.dumps(pack),datetime.now().isoformat(timespec="seconds"),u["email"]))
            audit(c,u["email"],"month_pack.generate",month); c.commit(); return J({"month":month,"pack":pack})
        # ----- settings / users / org CRUD -----
        if path == "/api/staff/settings":
            if method in ("PUT","POST"):
                if role!="Super Admin": return J({"error":"Super Admin only"},403)
                for k,v in (data.get("settings") or data).items():
                    check_setting(k, v)
                    c.execute("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",(k,str(v)))
                audit(c,u["email"],"settings.update",str(list(data.keys()))); c.commit()
            return J({r["k"]:r["v"] for r in rows(c,"SELECT * FROM settings") if r["k"]!="qr_secret"})
        if path == "/api/staff/users":
            if method=="POST":
                if role!="Super Admin": return J({"error":"Super Admin only"},403)
                if data.get("role") not in STAFF_ROLES: return J({"error":"Bad role"},400)
                if not valid_email(data.get("email","")) or not str(data.get("name") or "").strip(): return J({"error":"Enter a name and a valid email"},400)
                if data.get("password") and len(data["password"])<8: return J({"error":"The password must have at least 8 characters"},400)
                temp=data.get("password") or secrets.token_urlsafe(9)
                try:
                    cur=c.execute("INSERT INTO users(name,email,pw,role,profile,username,department,status,must_change_password) VALUES(?,?,?,?,?,?,?,'Active',1)",
                                  (data["name"],data["email"].lower(),hash_password(temp),data["role"],"{}",
                                   data["email"].split("@")[0],data.get("department","")))
                    audit(c,u["email"],"user.create",f"{data['email']} {data['role']}"); c.commit()
                    return J({"id":cur.lastrowid,"temporary_password":None if data.get("password") else temp,"note":"The user must set a new password at first sign-in."})
                except sqlite3.IntegrityError: return J({"error":"Email exists"},409)
            return J(rows(c,"SELECT id,name,email,username,role,department,status,requested_role FROM users WHERE deleted_at IS NULL ORDER BY id"))
        m=re.match(r"^/api/staff/users/(\d+)/(activate|deactivate|role)$",path)
        if m and method=="POST":
            if role!="Super Admin": return J({"error":"Super Admin only"},403)
            if m.group(2)=="role":
                if data.get("role") not in ROLES: return J({"error":"Bad role"},400)
                self.set_role(c,u,int(m.group(1)),data["role"])
            elif m.group(2)=="activate":
                t=one(c,"SELECT * FROM users WHERE id=?",(m.group(1),))
                if not t: return J({"error":"User not found"},404)
                new=t["requested_role"] if t["status"]=="Pending Activation" and t["requested_role"] in STAFF_ROLES else t["role"]
                c.execute("UPDATE users SET status='Active',role=? WHERE id=?",(new,t["id"]))
            else:
                self.keep_one_super_admin(c,int(m.group(1)))
                c.execute("UPDATE users SET status='Inactive' WHERE id=?",(m.group(1),))
                c.execute("DELETE FROM sessions WHERE user_id=?",(m.group(1),))
            audit(c,u["email"],"user."+m.group(2),m.group(1)); c.commit(); return J({"ok":True})
        m=re.match(r"^/api/staff/org/(companies|departments)(?:/(\d+))?$",path)
        if m:
            table=m.group(1)
            if method=="GET": return J(rows(c,f"SELECT * FROM {table} WHERE deleted_at IS NULL"))
            if role!="Super Admin" and not HR: return J({"error":"HR only"},403)
            if method=="POST":
                if table=="companies": cur=c.execute("INSERT INTO companies(name,code,category) VALUES(?,?,?)",(data["name"],data.get("code",""),data.get("category","")))
                else: cur=c.execute("INSERT INTO departments(name,company) VALUES(?,?)",(data["name"],data.get("company","")))
                audit(c,u["email"],f"org.{table}.create",data["name"]); c.commit(); return J({"id":cur.lastrowid})
            if method in ("PUT",) and m.group(2):
                for f in CRUD_EDITABLE[table]:
                    if f in data: c.execute(f"UPDATE {table} SET {f}=? WHERE id=?",(data[f],m.group(2)))
                audit(c,u["email"],f"org.{table}.update",m.group(2)); c.commit(); return J({"ok":True})
            if method=="DELETE" and m.group(2):
                c.execute(f"UPDATE {table} SET deleted_at=? WHERE id=?",(datetime.now().isoformat(timespec="seconds"),m.group(2))); audit(c,u["email"],f"org.{table}.delete",m.group(2)); c.commit(); return J({"ok":True})
        if path == "/api/staff/audit":
            q=f"%{qs.get('q','')}%"; limit,offset=min(300,max(1,int(qs.get("limit",300)))),max(0,int(qs.get("offset",0)))
            return J(rows(c,"SELECT * FROM audit WHERE actor LIKE ? OR action LIKE ? OR detail LIKE ? ORDER BY id DESC LIMIT ? OFFSET ?",(q,q,q,limit,offset)))
        # ----- HRMS records modules -----
        HRMS_KINDS={"appraisal","training","asset","document","expense","loan","ticket","disciplinary",
                    "promotion","resignation","holiday","letter","profile_update","certificate"}
        if path == "/api/staff/hrms" and method=="GET":
            kind=qs.get("kind","")
            out=rows(c,"SELECT r.*,e.name employee_name,e.department FROM hr_records r LEFT JOIN employees e ON e.id=r.employee_id WHERE r.deleted_at IS NULL AND r.kind NOT IN ('api_key','webhook','crm_note') AND (?='' OR r.kind=?) ORDER BY r.id DESC LIMIT 1000",(kind,kind))
            for r in out: r["data"]=json.loads(r["data"] or "{}"); r["can_decide"]=self.can_decide_record(u,me,r,r["department"])
            mine_id=me["id"] if me else 0
            out=[x for x in out if HR or x["kind"]=="holiday" or x["employee_id"]==mine_id
                 or (role=="Dept Head" and x["department"] and x["department"]==dept and x["kind"]!="loan") or (role=="Finance" and x["kind"] in FINANCE_KINDS)]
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
            emp_id=int(data.get("employee_id") or (me["id"] if me else 0)) or None
            own=bool(me and emp_id==me["id"])
            target=one(c,"SELECT * FROM employees WHERE id=? AND deleted_at IS NULL",(emp_id,)) if emp_id else None
            if emp_id and not target: return J({"error":"Employee not found"},404)
            if not HR:
                team=role=="Dept Head" and target and target["department"]==dept and kind in ("appraisal","training","disciplinary","promotion")
                if not team and not (own and kind in SELF_KINDS): return J({"error":"You can create this only for yourself, or ask HR"},403)
            if not emp_id and kind not in ("holiday","asset"): return J({"error":"Choose an employee"},400)
            d=dict(data.get("data") or {})
            if len(json.dumps(d))>50000: return J({"error":"The record is too large"},413)
            if kind in ("expense","loan"):
                if not 0<float(d.get("amount") or 0)<1e9: return J({"error":"Enter an amount above zero"},400)
                if kind=="loan" and not 1<=int(d.get("months") or 1)<=120: return J({"error":"Loan months must be 1 to 120"},400)
            for k in ("date","expiry","last_day"):
                if d.get(k): d[k]=check_date(d[k],k)
            if kind=="holiday" and not d.get("date"): return J({"error":"Enter the holiday date"},400)
            if kind=="loan": d["emi_schedule"]=emi_schedule(d.get("amount",0),d.get("months",1))
            if kind=="resignation":
                d["final_settlement"]=final_settlement(target["basic"] or 0,int(d.get("notice_days",30)),
                                                      int(d.get("served_days",0)),int(d.get("leave_remaining",0)))
                d["settlement_note"]="Estimate only. Service benefit, gratuity and provident fund are not included; confirm under the Labour Act before payment."
                d["clearance"]=(d.get("clearance") if HR else None) or {"assets_returned":False,"handover_done":False,"finance_cleared":False,"it_access_revoked":False}
            if kind=="training": d.setdefault("certificate",None)
            default="Pending" if kind in NEEDS_APPROVAL else "Open"
            # only HR may set a starting status, and approval always goes through the approval step
            status=data["status"] if HR and data.get("status") in ("Open","Pending","Closed","Completed") and kind not in NEEDS_APPROVAL else default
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
            if rec["deleted_at"] or rec["kind"] not in HRMS_KINDS|{"examiner_settlement"}: return J({"error":"Not found"},404)
            if act=="print":
                if not (HR or (me and rec["employee_id"]==me["id"]) or self.can_decide_record(u,None,rec,rec["department"])): return J({"error":"You cannot open this record"},403)
                body=f"<p><b>{esc(rec.get('employee_name'))}</b> · {esc(rec.get('designation'))} · {esc(rec.get('department'))}</p><p>{esc(d.get('body') or rec['title'])}</p><table>"+"".join(f"<tr><td>{esc(k.replace('_',' ').title())}</td><td>{esc(v)}</td></tr>" for k,v in d.items() if not isinstance(v,(dict,list)))+"</table>"
                self.send_text(print_doc(rec["title"],f"TN-HR-{rec['id']:05d}",body,rec.get("company") or "True North Digital")); return True
            if method!="POST": return J({"error":"Use POST"},405)
            if me and rec["employee_id"]==me["id"] and role!="Super Admin": return J({"error":"You cannot approve your own request"},403)
            if not self.can_decide_record(u,me,rec,rec["department"]): return J({"error":"Approver only"},403)
            if act in ("approve","reject") and rec["status"] not in ("Pending","Open") and not (rec["kind"]=="expense" and rec["status"]=="Approved" and data.get("reimburse")):
                return J({"error":f"This record is already {rec['status']}"},409)
            status={"approve":"Approved","reject":"Rejected","complete":"Completed","return":"Returned","close":"Closed"}[act]
            if rec["kind"]=="expense" and act=="approve" and data.get("reimburse"): status="Reimbursed"
            if rec["kind"]=="training" and act=="complete": d["certificate"]=f"TN-CERT-{rec['id']:05d}"
            if rec["kind"]=="asset" and act=="return": d["returned_at"]=today
            if rec["kind"]=="appraisal" and data.get("rating") is not None: d["manager_rating"]=data["rating"]
            if data.get("note"): d["decision_note"]=str(data["note"])[:500]
            d["decided_by"]=u["email"]
            c.execute("UPDATE hr_records SET status=?,data=?,updated=? WHERE id=?",(status,json.dumps(d),datetime.now().isoformat(timespec="seconds"),rec["id"]))
            audit(c,u["email"],f"hrms.{rec['kind']}.{act}",str(rec["id"])); c.commit()
            return J({"ok":True,"status":status,"data":d})
        if path == "/api/staff/approvals":
            items=self.pending_approvals(c,u)
            return J({"pending":items,"count":len(items)})
        # ----- automation -----
        if path == "/api/staff/automation":
            return J({"jobs":rows(c,"SELECT * FROM automation_jobs ORDER BY id"),
                      "rules":rows(c,"SELECT * FROM automation_rules ORDER BY id"),
                      "logs":rows(c,"SELECT * FROM automation_logs ORDER BY id DESC LIMIT 100"),
                      "outbox":rows(c,"SELECT * FROM outbox ORDER BY id DESC LIMIT 100"),
                      "email_configured":smtp_configured(),"scheduler_running":os.environ.get("TNHR_AUTOMATION")=="1",
                      "note":"Emails wait in the outbox until TNHR_SMTP_HOST is set. SMS has no provider adapter yet. Webhooks are sent as soon as they are added."})
        m=re.match(r"^/api/staff/automation/jobs/([\w-]+)/(run|toggle)$",path)
        if m and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            if m.group(2)=="toggle":
                c.execute("UPDATE automation_jobs SET enabled=1-enabled WHERE name=?",(m.group(1),)); audit(c,u["email"],"automation.job_toggle",m.group(1)); c.commit()
                return J(dict(c.execute("SELECT * FROM automation_jobs WHERE name=?",(m.group(1),)).fetchone()))
            res=self.run_automation_job(c,m.group(1),u["email"])
            return J(res or {"error":"Unknown job"},200 if res else 404)
        m=re.match(r"^/api/staff/automation/rules/(\d+)/toggle$",path)
        if m and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            c.execute("UPDATE automation_rules SET enabled=1-enabled WHERE id=?",(m.group(1),)); audit(c,u["email"],"automation.rule_toggle",m.group(1)); c.commit()
            return J(dict(c.execute("SELECT * FROM automation_rules WHERE id=?",(m.group(1),)).fetchone()))
        if path == "/api/staff/automation/outbox/send" and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            c.commit(); res=deliver_outbox()
            return J({"processed":res["sent"],**res,"dry_run":not smtp_configured(),"note":"Set TNHR_SMTP_HOST to send email." if not smtp_configured() else "Email is set up."})
        # ----- search / backup / keys / webhooks / sessions / totp -----
        if path == "/api/staff/search":
            return J(self.search(c,u,qs.get("q","")))
        if path == "/api/staff/backup":
            if role!="Super Admin": return J({"error":"Super Admin only"},403)
            if method=="POST":
                res=self.restore_backup(c,data.get("backup") or {}); audit(c,u["email"],"backup.restore",json.dumps(res)[:200]); c.commit(); return J(res)
            audit(c,u["email"],"backup.export"); c.commit()
            return J(self.export_backup(c))
        if path in ("/api/staff/api-keys","/api/staff/webhooks"):
            if role!="Super Admin": return J({"error":"Super Admin only"},403)
            kind="api_key" if path.endswith("api-keys") else "webhook"
            if method=="DELETE":
                c.execute("UPDATE hr_records SET status='Revoked',deleted_at=? WHERE id=? AND kind=?",(datetime.now().isoformat(timespec="seconds"),data["id"],kind))
                audit(c,u["email"],kind+".revoke",str(data["id"])); c.commit(); return J({"ok":True})
            if method=="POST":
                secret=("tnk_" if kind=="api_key" else "whsec_")+secrets.token_urlsafe(24)
                if kind=="api_key":
                    scopes=[s for s in data.get("scopes") or ["jobs","employees"] if s in API_SCOPES]
                    if not scopes: return J({"error":"Choose at least one permission"},400)
                    rec={"secret_hash":hashlib.sha256(secret.encode()).hexdigest(),"scopes":scopes}
                else:
                    bad=check_webhook_url(data.get("url",""))
                    if bad: return J({"error":bad},400)
                    rec={"url":data["url"],"events":[e for e in data.get("events",[]) if e in WEBHOOK_EVENTS],"secret":secret}
                cur=c.execute("INSERT INTO hr_records(kind,title,data,status,created) VALUES(?,?,?,?,?)",
                              (kind,str(data.get("name") or kind)[:80],json.dumps(rec),"Active",datetime.now().isoformat(timespec="seconds")))
                audit(c,u["email"],kind+".create",str(data.get("name") or kind)); c.commit()
                return J({"id":cur.lastrowid,"api_key" if kind=="api_key" else "signing_secret":secret,"note":"Shown once."})
            out=[]
            for r in rows(c,"SELECT id,kind,title,status,created,data FROM hr_records WHERE kind=? AND deleted_at IS NULL",(kind,)):
                d=json.loads(r.pop("data") or "{}"); out.append({**r,**{k:d.get(k) for k in ("scopes","events","url") if k in d}})
            return J(out)
        if path == "/api/staff/sessions":
            sid=lambda t: hashlib.sha256(t.encode()).hexdigest()[:16]  # noqa: E731 - full tokens never leave the server
            mine=rows(c,"SELECT token,created FROM sessions WHERE user_id=? AND created>=? ORDER BY created DESC",(u["id"],time.time()-SESSION_TTL))
            if method=="POST":
                for s in mine:
                    if sid(s["token"])==data.get("revoke_id") or (data.get("revoke_others") and s["token"]!=self.bearer()):
                        c.execute("DELETE FROM sessions WHERE token=?",(s["token"],))
                audit(c,u["email"],"session.revoke"); c.commit(); return J({"ok":True})
            return J([{"id":sid(s["token"]),"created":s["created"],"current":s["token"]==self.bearer()} for s in mine])
        if path == "/api/staff/totp/enable" and method=="POST":
            secret=totp_secret()
            prof=json.loads(u["profile"] or "{}")
            if prof.get("totp_enabled"): return J({"error":"Two-step sign-in is already on. Turn it off first."},409)
            prof["totp_secret"]=secret
            c.execute("UPDATE users SET profile=? WHERE id=?",(json.dumps(prof),u["id"])); c.commit()
            return J({"secret":secret,"otpauth":f"otpauth://totp/TrueNorthHR:{u['email']}?secret={secret}&issuer=TrueNorthHR"})
        if path == "/api/staff/totp/verify" and method=="POST":
            prof=json.loads(u["profile"] or "{}")
            if rate_limited("totp:"+u["email"],10): return J({"error":"Too many attempts. Wait five minutes."},429)
            ok=bool(prof.get("totp_secret")) and verify_totp(prof["totp_secret"],data.get("code",""))
            if ok:
                prof["totp_enabled"]=True; c.execute("UPDATE users SET profile=? WHERE id=?",(json.dumps(prof),u["id"])); audit(c,u["email"],"totp.enable"); c.commit()
            return J({"ok":ok} if ok else {"ok":False,"error":"That code is not correct or has expired"},200 if ok else 403)
        if path == "/api/staff/totp/disable" and method=="POST":
            prof=json.loads(u["profile"] or "{}")
            if rate_limited("totp:"+u["email"],10): return J({"error":"Too many attempts. Wait five minutes."},429)
            if prof.get("totp_enabled") and not verify_totp(prof.get("totp_secret",""),data.get("code","")): return J({"error":"That code is not correct or has expired"},403)
            prof.pop("totp_enabled",None); prof.pop("totp_secret",None)
            c.execute("UPDATE users SET profile=? WHERE id=?",(json.dumps(prof),u["id"])); audit(c,u["email"],"totp.disable"); c.commit(); return J({"ok":True})
        # ----- Admin AI Assistant -----
        if path == "/api/staff/ai/chat" and method == "POST":
            if role not in ("Super Admin","HR Admin","HR"): return J({"error":"Admin AI is Super Admin/HR Admin only"},403)
            if data.get("confirm") and data.get("action"):
                res = self.ai_execute(c, u, data["action"])
                if res is None: return J({"error":"Nothing to execute"},400)
                ans = f"Done: {str(data['action'].get('label','Action'))[:300]}"
                c.execute("INSERT INTO ai_chats(user_id,question,answer,intent,created) VALUES(?,?,?,?,?)",
                          (u["id"],"[confirmed] "+str(data["action"].get("label","")),ans,"action-executed",datetime.now().isoformat(timespec="seconds")))
                c.commit(); return J({"answer":ans,"executed":res,"needs_confirmation":False})
            out = self.ai_answer(c, u, data.get("message",""))
            out["engine"] = "Offline rules engine. It reads this database only and sends nothing outside."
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
            for a in rows(c,"SELECT a.*,u.name,u.email,COALESCE(NULLIF(json_extract(a.cv_snapshot,'$.phone'),''),u.mobile) mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.job_id=? AND a.deleted_at IS NULL",(m.group(1),)):
                d=dict(a); cv=json.loads(a.get("cv_snapshot") or "{}"); d["profile_score"]=profile_strength({**cv,"email":a["email"]})["score"]
                d["match"]=match_score(cv,job); apps.append(d)
            return J({"job":job,"applicants":apps})
        if path=="/api/staff/applicants/shortlist" and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            ids=data.get("ids") or []
            res=self.move_applications(c,u["email"],ids,"Shortlisted",data.get("reason","")); c.commit()
            # people already past this stage count as shortlisted; nobody is moved backwards
            past=[s for s in res["skipped"] if (one(c,"SELECT status FROM applications WHERE id=?",(s["id"],)) or {}).get("status") in PIPELINE[2:7]]
            return J({"ok":True,"shortlisted":len(res["changed"])+len(past),"moved":res["changed"],"skipped":res["skipped"]})
        m=re.match(r"^/api/staff/jobs/(\d+)/auto-shortlist$",path)
        if m and method=="POST":
            if not HR: return J({"error":"HR only"},403)
            job=one(c,"SELECT * FROM jobs WHERE id=?",(m.group(1),))
            if not job: return J({"error":"Job not found"},404)
            min_p=float(data.get("min_profile") or 0); min_m=float(data.get("min_match") or 0)
            picked=[]
            for a in rows(c,"SELECT a.*,u.name,u.email,COALESCE(NULLIF(json_extract(a.cv_snapshot,'$.phone'),''),u.mobile) mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.job_id=? AND a.deleted_at IS NULL AND (? OR a.status IN ('Applied','Screening'))",(m.group(1),not data.get("apply"))):
                ms=match_score(json.loads(a.get("cv_snapshot") or "{}"),job)["score"]
                ps=profile_strength({**json.loads(a.get("cv_snapshot") or "{}"),"email":a["email"]})["score"]
                if ps>=min_p and ms>=min_m:
                    picked.append({"id":a["id"],"name":a["name"],"stage":a["status"],"profile_score":ps,"match":ms,
                                   "will_move":a["status"] in ("Applied","Screening"),"reason":f"Profile {ps} (needs {min_p:g}), match {ms}% (needs {min_m:g}%)"})
            if data.get("apply"):
                moved=sum(len(self.move_applications(c,u["email"],[x["id"]],"Shortlisted","Auto-shortlist confirmed by HR: "+x["reason"])["changed"]) for x in picked if x["will_move"])
                c.commit()
                return J({"preview":picked,"applied":True,"count":moved})
            return J({"preview":picked,"applied":False,"count":len(picked)})
        m=re.match(r"^/api/staff/jobs/(\d+)/shortlisted\.(csv|xls|html)$",path)
        if m and method=="GET":
            if not HR: return J({"error":"HR only"},403)
            job=one(c,"SELECT * FROM jobs WHERE id=?",(m.group(1),))
            apps=rows(c,"SELECT a.*,u.name,u.email,COALESCE(NULLIF(json_extract(a.cv_snapshot,'$.phone'),''),u.mobile) mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.job_id=? AND a.status IN ('Shortlisted','Exam','Interview','Offer','Hired') AND a.deleted_at IS NULL",(m.group(1),))
            recs=[{"name":a["name"],"mobile":a["mobile"],"email":a["email"],"profile_score":profile_strength({**json.loads(a.get("cv_snapshot") or "{}"),"email":a["email"]})["score"],
                   "match":match_score(json.loads(a.get("cv_snapshot") or "{}"),job)["score"],"stage":a["status"],"code":a["app_id"]} for a in apps]
            if m.group(2) in ("csv","xls"):
                self.send_text(to_csv(recs,["name","mobile","email","profile_score","match","stage","code"]),"text/csv"); return True
            body=f"<h3>{esc(job['title'])} — {esc(job['company'])}</h3>"+table_html(recs,["name","mobile","email","profile_score","match","stage"])
            self.send_text(print_doc("Shortlisted Candidates","TN-SHORTLIST-"+m.group(1),body)); return True
        m=re.match(r"^/api/staff/applicants/(\d+)/cv$",path)
        if m and method=="GET":
            if not HR: return J({"error":"HR only"},403)
            a=one(c,"SELECT a.*,u.name,u.email,COALESCE(NULLIF(json_extract(a.cv_snapshot,'$.phone'),''),u.mobile) mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.id=?",(m.group(1),))
            if not a: return J({"error":"Not found"},404)
            cv=json.loads(a.get("cv_snapshot") or "{}")
            self.send_text(print_doc("Candidate CV","TN-CV-"+m.group(1),cv_html(a,cv))); return True
        if path=="/api/staff/applicants/cv-pack" and method=="GET":
            if not HR: return J({"error":"HR only"},403)
            ids=[i for i in qs.get("ids","").split(",") if i.isdigit()]
            parts=[]
            for i in ids:
                a=one(c,"SELECT a.*,u.name,u.email,COALESCE(NULLIF(json_extract(a.cv_snapshot,'$.phone'),''),u.mobile) mobile FROM applications a JOIN users u ON u.id=a.user_id WHERE a.id=?",(i,))
                if a: parts.append(f"<section style='break-after:page'>{cv_html(a,json.loads(a.get('cv_snapshot') or '{}'))}</section>")
            self.send_text(print_doc("Bulk CV Pack","TN-CVPACK","".join(parts) or "<p>No CVs selected.</p>")); return True
        # ----- universal CRUD (edit/delete/select/bulk/trash) -----
        CRUD_TABLES = {"employees","jobs","applications","departments","companies","notices","exams",
                       "panelists","examiners","hr_records","users","automation_rules"}
        if path == "/api/staff/trash":
            if not HR: return J({"error":"HR only"},403)
            out=[]
            for t in sorted(CRUD_TABLES):
                if not may_crud(u,t): continue
                for r in rows(c,f"SELECT * FROM {t} WHERE deleted_at IS NOT NULL"):
                    if t=="hr_records" and r["kind"] in ("api_key","webhook"): continue
                    out.append({"table":t,"id":r["id"],"title":r.get("title") or r.get("name") or r.get("app_id") or r.get("trigger_name"),"deleted_at":r["deleted_at"]})
            return J({"trash":out})
        m=re.match(r"^/api/staff/crud/(\w+)(?:/(\d+)/(restore))?$",path)
        if m and m.group(1) in CRUD_TABLES:
            table=m.group(1)
            if not may_crud(u,table): return J({"error":"Permission denied"},403)
            guard=" AND kind NOT IN ('api_key','webhook')" if table=="hr_records" else ""
            editable=CRUD_EDITABLE[table]
            def set_field(i, field, value):
                """One validated change. Stages, roles and exam papers keep their own rules."""
                if table=="applications":
                    res=self.move_applications(c,u["email"],[i],value,data.get("reason",""))
                    if not res["changed"]: raise FriendlyError(res["skipped"][0]["reason"],409)
                    return
                if table=="employees": value=clean_employee({field:value})[field]
                if table=="jobs": check_job({field:value})
                if table=="users" and field=="status":
                    if value not in ("Active","Inactive"): raise FriendlyError("Unknown status")
                    if value=="Inactive": self.keep_one_super_admin(c,int(i)); c.execute("DELETE FROM sessions WHERE user_id=?",(i,))
                if table=="hr_records":
                    rec=one(c,"SELECT * FROM hr_records WHERE id=?",(i,))
                    if rec and field=="status" and rec["kind"] in NEEDS_APPROVAL: raise FriendlyError("Use Approve or Reject for this record",409)
                    if isinstance(value,(dict,list)): value=json.dumps(value)
                    elif field=="data": json.loads(value)
                if table=="exams" and field in ("duration_min","starts_at","pass_marks") and one(c,"SELECT id FROM attempts WHERE exam_id=? AND state<>'waiting'",(i,)):
                    raise FriendlyError("This exam has started, so its rules can no longer change",409)
                c.execute(f"UPDATE {table} SET {field}=? WHERE id=?{guard}",(value,i))
            def remove(i):
                if table=="users": self.keep_one_super_admin(c,int(i)); c.execute("DELETE FROM sessions WHERE user_id=?",(i,))
                c.execute(f"UPDATE {table} SET deleted_at=? WHERE id=?{guard}",(datetime.now().isoformat(timespec="seconds"),i))
            if m.group(3)=="restore" and method=="POST":
                c.execute(f"UPDATE {table} SET deleted_at=NULL WHERE id=?{guard}",(m.group(2),))
                audit(c,u["email"],f"crud.{table}.restore",m.group(2)); c.commit(); return J({"ok":True,"restored":True})
            if method=="GET":
                cols=[r[1] for r in c.execute(f"PRAGMA table_info({table})") if r[1] not in CRUD_HIDDEN]
                return J(rows(c,f"SELECT {','.join(cols)} FROM {table} WHERE deleted_at IS NULL{guard} ORDER BY id DESC"))
            if method=="POST" and data.get("bulk"):
                ids=data.get("ids") or []; act=data.get("action")
                if act=="delete":
                    for i in ids: remove(i)
                elif act=="restore":
                    for i in ids: c.execute(f"UPDATE {table} SET deleted_at=NULL WHERE id=?{guard}",(i,))
                elif act=="status" and data.get("status") and "status" in editable:
                    for i in ids: set_field(i,"status",data["status"])
                elif act in ("approve","reject") and table=="hr_records":
                    for i in ids:
                        rec=one(c,"SELECT r.*,e.department FROM hr_records r LEFT JOIN employees e ON e.id=r.employee_id WHERE r.id=?"+guard,(i,))
                        if not rec or rec["status"]!="Pending" or not self.can_decide_record(u,me,rec,rec["department"]): raise FriendlyError(f"Record {i} cannot be decided here",409)
                        c.execute("UPDATE hr_records SET status=?,updated=? WHERE id=?",("Approved" if act=="approve" else "Rejected",datetime.now().isoformat(timespec="seconds"),i))
                elif act=="export":
                    recs=[one(c,f"SELECT * FROM {table} WHERE id=?{guard}",(i,)) for i in ids]
                    recs=[{k:v for k,v in r.items() if k not in CRUD_HIDDEN} for r in recs if r]
                    self.send_text(to_csv(recs,list(recs[0].keys()) if recs else ["id"]),"text/csv"); return True
                else: return J({"error":"This action is not available here"},400)
                audit(c,u["email"],f"crud.{table}.bulk.{act}",str(ids)[:500]); c.commit()
                return J({"ok":True,"action":act,"count":len(ids)})
            if method in ("PUT","POST") and data.get("id"):
                fields=[k for k in data if k in editable]
                refused=[k for k in data if k not in editable and k not in ("id","reason")]
                if refused: return J({"error":"These fields cannot be changed here: "+", ".join(refused)[:200]},400)
                for k in fields: set_field(data["id"],k,data[k])
                audit(c,u["email"],f"crud.{table}.edit",str(data["id"])); c.commit()
                return J({"ok":True,"id":data["id"]})
            if method=="DELETE" and data.get("id"):
                remove(data["id"])
                audit(c,u["email"],f"crud.{table}.delete",str(data["id"])); c.commit()
                return J({"ok":True,"soft_deleted":True,"id":data["id"]})
        # ----- self service -----
        if path == "/api/staff/me":
            emp=me
            return J({"user":public_user(u),"employee":emp,
                      "attendance":rows(c,"SELECT * FROM attendance WHERE employee_id=? ORDER BY day DESC LIMIT 31",(emp["id"],)) if emp else [],
                      "leaves":rows(c,"SELECT * FROM leaves WHERE employee_id=? ORDER BY id DESC",(emp["id"],)) if emp else [],
                      "balances":self.leave_balances(c,emp["id"]) if emp else [],
                      "corrections":rows(c,"SELECT * FROM attendance_corrections WHERE employee_id=? ORDER BY id DESC LIMIT 20",(emp["id"],)) if emp else [],
                      "payslips":rows(c,"SELECT pi.*,pr.month FROM payroll_items pi JOIN payroll_runs pr ON pr.id=pi.run_id WHERE pi.employee_id=? ORDER BY pr.month DESC",(emp["id"],)) if emp else []})
        return J({"error":"Not found: "+path},404)
