"""Business operations shared by routes, the scheduler and the AI assistant."""
from __future__ import annotations
import csv, hashlib, hmac, io, json, os, re, secrets, sqlite3, time
from datetime import date, datetime, timedelta

from .core import *       # noqa: F401,F403
from .core import _mins
from .web import FriendlyError
from .printing import *   # noqa: F401,F403
from .storage import *    # noqa: F401,F403
from .growth import rotation_shift
from .queries import *    # noqa: F401,F403
from .payroll import *    # noqa: F401,F403
from .security import *   # noqa: F401,F403
from .integrations import *  # noqa: F401,F403


class Services:
    """Mixin: needs only a database connection, never the HTTP request."""

    # ---------- people ----------
    def my_employee(self, c, u):
        return one(c, "SELECT * FROM employees WHERE deleted_at IS NULL AND (user_id=? OR (user_id IS NULL AND lower(email)=?))"
                      " ORDER BY user_id IS NULL LIMIT 1", (u["id"], u["email"].lower()))

    def shift_for(self, c, emp, day=None):
        """The person's shift on ``day`` (today by default): rotation first, then their own shift, then the first one."""
        turn = one(c, "SELECT * FROM shift_rotations WHERE id=?", (emp["rotation_id"],)) if emp and emp.get("rotation_id") else None
        if turn:
            r = one(c, "SELECT * FROM shifts WHERE id=?", (rotation_shift(turn, day or date.today().isoformat()),))
            if r: return r
        r = one(c, "SELECT * FROM shifts WHERE id=?", (emp["shift_id"],)) if emp and emp.get("shift_id") else None
        r = r or one(c, "SELECT * FROM shifts ORDER BY id LIMIT 1")
        return r or {"start": get_setting(c, "shift_start"), "end": get_setting(c, "shift_end"),
                     "grace_min": int(get_setting(c, "grace_min", 15)), "weekly_off": get_setting(c, "weekly_off")}

    def work_day(self, c, emp, day, at) -> str:
        """The working day a clock time belongs to. After midnight it can still be last night's shift."""
        before = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        s = self.shift_for(c, emp, before)
        return before if _mins(s["end"]) <= _mins(s["start"]) and _mins(at) < _mins(s["start"]) - 720 else day

    def holidays(self, c) -> dict:
        """{date: title} of company holidays."""
        out = {}
        for r in rows(c, "SELECT title,data FROM hr_records WHERE kind='holiday' AND deleted_at IS NULL"):
            d = json.loads(r["data"] or "{}").get("date")
            if d: out[d] = r["title"]
        return out

    def queue_once(self, c, recipient, subject, body) -> bool:
        """Queue an email unless the same one was already queued. Repeating jobs must not repeat mail."""
        if not recipient or one(c, "SELECT id FROM outbox WHERE recipient=? AND subject=? AND body=?", (recipient, subject, body)):
            return False
        queue_outbox(c, "email", recipient, subject, body)
        return True

    def emit_later(self, c, event, payload) -> None:
        """Queue a webhook event; it is delivered after the current request has committed."""
        if emit(c, event, payload): self._deliver = True

    # ---------- recruitment ----------
    def move_applications(self, c, actor, ids, nxt, reason="", exam_at=None, correction=False) -> dict:
        """The only way an application changes stage: checks the rule, records who/why, notifies.

        ``correction`` lets HR step back from a mistake; it needs a reason and never reopens a hire.
        """
        if nxt not in PIPELINE: raise FriendlyError("Unknown stage")
        if correction and not str(reason or "").strip(): raise FriendlyError("Give a reason for the correction")
        now, changed, skipped = datetime.now().isoformat(timespec="seconds"), [], []
        for i in ids:
            a = one(c, "SELECT a.*,u.email,j.title job_title FROM applications a JOIN users u ON u.id=a.user_id"
                       " JOIN jobs j ON j.id=a.job_id WHERE a.id=? AND a.deleted_at IS NULL", (i,))
            if not a: skipped.append({"id": i, "reason": "Not found"}); continue
            ok = can_transition(a["status"], nxt) or (correction and a["status"] not in ("Hired", nxt))
            if not ok:
                skipped.append({"id": i, "reason": "Already at this stage" if a["status"] == nxt else f"{a['status']} cannot move to {nxt}"}); continue
            roll = a["roll"]
            if not roll and (nxt == "Exam" or (nxt == "Shortlisted" and rule_enabled(c, "application.shortlisted", "issue_admit_card"))):
                roll = make_roll(a["id"])
            c.execute("UPDATE applications SET status=?,roll=?,exam_at=COALESCE(?,exam_at) WHERE id=?", (nxt, roll, exam_at, a["id"]))
            c.execute("INSERT INTO application_events(application_id,from_status,to_status,actor,reason,created) VALUES(?,?,?,?,?,?)",
                      (a["id"], a["status"], nxt, actor, str(reason or "")[:500], now))
            audit(c, actor, "application.stage", f"{a['app_id']} {a['status']}->{nxt} {reason or ''}".strip())
            text = {"Shortlisted": ("You are shortlisted", "Congratulations, you have been shortlisted."),
                    "Exam": ("Your exam admit card is ready", f"Roll: {roll}. Exam time: {exam_at or a['exam_at'] or 'to be announced'}. Open your dashboard to print the admit card."),
                    "Interview": ("You are invited to an interview", "Open your dashboard for the date and place."),
                    "Rejected": ("Update on your application", "Thank you for your interest. You were not selected for this post.")}.get(nxt)
            if text and not correction: queue_outbox(c, "email", a["email"], f"{text[0]} — {a['job_title']}", f"Application {a['app_id']}. {text[1]}")
            self.emit_later(c, "application.stage_changed", {"app_id": a["app_id"], "from": a["status"], "to": nxt})
            changed.append(a["id"])
        return {"changed": changed, "skipped": skipped}

    def finish_attempt(self, c, att, exam, answers, auto, reason=None) -> str:
        """Score and close an attempt exactly once. Marks are stored, never returned to the candidate."""
        got, total = score_mcq(json.loads(exam["questions"] or "[]"), answers)
        state = "auto-submitted" if auto else "submitted"
        cur = c.execute("UPDATE attempts SET answers=?,mcq_score=?,mcq_total=?,submitted=?,status='Submitted',state=?,auto_reason=?"
                        " WHERE id=? AND status<>'Submitted'",
                        (json.dumps(answers), got, total, datetime.now().isoformat(timespec="seconds"), state, reason if auto else None, att["id"]))
        if not cur.rowcount: raise FriendlyError("Already submitted", 409)
        c.execute("UPDATE checkins SET state=? WHERE application_id=? AND exam_id=?", (state, att["application_id"], exam["id"]))
        self.emit_later(c, "exam.submitted", {"exam_id": exam["id"], "attempt_id": att["id"], "auto": bool(auto)})
        return state

    # ---------- attendance ----------
    def record_attendance(self, c, emp, day, action, when=None, source="manual", lat=None, lng=None, geo=None):
        """Record an in/out time. Device imports keep the first in and last out; corrections overwrite."""
        now_t = when or datetime.now().strftime("%H:%M:%S")
        if _mins(now_t) is None or not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d(:[0-5]\d)?", now_t): raise FriendlyError("Enter the time like 09:05")
        date.fromisoformat(day)
        fix = source in ("hr-correction", "correction-approved", "geofence-override-approved")
        r = one(c, "SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], day))
        if not r:
            c.execute("INSERT INTO attendance(employee_id,day,status,source) VALUES(?,?,'Present',?)", (emp["id"], day, source))
            r = one(c, "SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], day))
        batch = source == "biometric-import"
        if action == "out":
            if fix or not batch or not r["check_out"] or now_t > r["check_out"]:
                c.execute("UPDATE attendance SET check_out=?,source=?,status='Present' WHERE id=?", (now_t, source, r["id"]))
        elif fix or not r["check_in"] or (batch and now_t < r["check_in"]):
            c.execute("UPDATE attendance SET check_in=?,source=?,status='Present',lat=?,lng=?,geofence_ok=? WHERE id=?",
                      (now_t, source, lat, lng, (1 if geo and geo["ok"] else 0 if geo else None), r["id"]))
        return self.refresh_flags(c, emp, day)

    def refresh_flags(self, c, emp, day) -> dict:
        """Recalculate late, early and overtime from the stored times and the employee's shift."""
        shift = self.shift_for(c, emp, day)
        r = one(c, "SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], day))
        f = attendance_flags(r.get("check_in"), r.get("check_out"), shift["start"], shift["end"], int(shift["grace_min"]))
        flags = ",".join(k for k, v in [("late", f["is_late"]), ("early-leave", f["early_leave_min"] > 0 and bool(r.get("check_out"))),
                                        ("overtime", f["overtime_min"] > 0)] if v)
        c.execute("UPDATE attendance SET late_min=?,overtime_min=?,early_leave_min=?,flags=? WHERE id=?",
                  (f["late_min"], f["overtime_min"], f["early_leave_min"], flags, r["id"]))
        return {**r, **f, "flags": flags}

    def store_punches(self, c, sn, punches) -> dict:
        """Keep every raw device punch once, then rebuild the affected days from first in / last out."""
        out, touched = {"received": len(punches), "stored": 0, "unmatched": 0}, {}
        now = datetime.now().isoformat(timespec="seconds")
        for p in punches:
            emp = one(c, "SELECT * FROM employees WHERE device_pin=? AND deleted_at IS NULL", (p["pin"],))
            cur = c.execute("INSERT OR IGNORE INTO punches(sn,pin,at,state,employee_id,created) VALUES(?,?,?,?,?,?)",
                            (sn, p["pin"], p["at"], p["state"], emp["id"] if emp else None, now))
            if not cur.rowcount: continue
            out["stored"] += 1
            if not emp: out["unmatched"] += 1; continue
            day = self.work_day(c, emp, p["at"][:10], p["at"][11:])
            touched.setdefault((emp["id"], day), []).append(p["at"])
        for (emp_id, day), stamps in touched.items():
            emp = one(c, "SELECT * FROM employees WHERE id=?", (emp_id,))
            r = one(c, "SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp_id, day))
            if r and r["source"] in ("hr-correction", "correction-approved"): continue  # a person already decided this day
            have = [day + " " + r[k] for k in ("check_in", "check_out") if r and r["source"] == "device" and r[k]]
            if r and r["source"] == "device" and r["check_out"] and r["check_in"] and r["check_out"] < r["check_in"]:
                have[1] = (date.fromisoformat(day) + timedelta(days=1)).isoformat() + " " + r["check_out"]
            first, last = min(stamps + have), max(stamps + have)
            gap = (datetime.fromisoformat(last) - datetime.fromisoformat(first)).total_seconds()
            if not r: c.execute("INSERT INTO attendance(employee_id,day) VALUES(?,?)", (emp_id, day))
            c.execute("UPDATE attendance SET check_in=?,check_out=?,status='Present',source='device' WHERE employee_id=? AND day=?",
                      (first[11:], last[11:] if gap >= 300 else None, emp_id, day))  # double taps are not a check-out
            self.refresh_flags(c, emp, day)
        return out

    # ---------- leave ----------
    def leave_used(self, c, emp_id, kind, year, statuses=("Approved",)) -> int:
        used = 0
        for r in rows(c, f"SELECT start,end FROM leaves WHERE employee_id=? AND kind=? AND status IN ({','.join('?' * len(statuses))})"
                         " AND start<=? AND end>=?", (emp_id, kind, *statuses, f"{year}-12-31", f"{year}-01-01")):
            used += leave_days(max(r["start"], f"{year}-01-01"), min(r["end"], f"{year}-12-31"))
        return used

    def leave_balances(self, c, emp_id, year=None) -> list:
        year, extra = year or date.today().year, int(get_setting(c, "leave_accrual_extra", 0) or 0)
        out = []
        for kind in ("Casual", "Sick", "Annual"):
            b = leave_balance(kind, self.leave_used(c, emp_id, kind, year), extra if kind == "Annual" and year == date.today().year else 0)
            out.append({**b, "year": year, "pending": self.leave_used(c, emp_id, kind, year, ("Pending",))})
        return out

    def apply_leave(self, c, u, data) -> dict:
        mine = self.my_employee(c, u)
        emp_id = int(data.get("employee_id") or (mine["id"] if mine else 0))
        if not emp_id: raise FriendlyError("No employee record is linked to your account")
        emp = one(c, "SELECT * FROM employees WHERE id=? AND deleted_at IS NULL", (emp_id,))
        own = bool(mine and mine["id"] == emp_id)
        if not emp: raise FriendlyError("Employee not found", 404)
        if not own and not is_hr(u) and not (u["role"] == "Dept Head" and emp["department"] == u.get("department")):
            raise FriendlyError("You can request leave only for yourself", 403)
        kind = data.get("kind") or "Casual"
        if kind not in LEAVE_KINDS and kind not in LEAVE_ENTITLEMENT: raise FriendlyError("Unknown leave type")
        try: days = leave_days(data["start"], data["end"])
        except ValueError: raise FriendlyError("Check the dates: the last day must not be before the first day")
        if days > 366: raise FriendlyError("A leave request can cover at most one year")
        clash = one(c, "SELECT * FROM leaves WHERE employee_id=? AND status IN ('Pending','Approved') AND start<=? AND end>=?",
                    (emp_id, data["end"], data["start"]))
        if clash: raise FriendlyError(f"These dates overlap leave #{clash['id']} ({clash['start']} to {clash['end']})", 409)
        if kind in ("Casual", "Sick", "Annual"):
            year = int(data["start"][:4])
            b = next(x for x in self.leave_balances(c, emp_id, year) if x["kind"] == kind)
            if days > b["remaining"] - b["pending"] and not (is_hr(u) and data.get("override")):
                raise FriendlyError(f"Only {max(0, b['remaining'] - b['pending'])} {kind} day(s) left in {year}. Choose Unpaid leave or ask HR.", 409)
        cur = c.execute("INSERT INTO leaves(employee_id,kind,start,end,days,reason,created) VALUES(?,?,?,?,?,?,?)",
                        (emp_id, kind, data["start"], data["end"], days, str(data.get("reason") or "")[:1000], datetime.now().isoformat(timespec="seconds")))
        audit(c, u["email"], "leave.request", f"#{cur.lastrowid} {emp['name']} {kind} {data['start']}..{data['end']}")
        return {"id": cur.lastrowid, "days": days, "status": "Pending"}

    def decide_leave(self, c, u, leave_id, act) -> dict:
        lv = one(c, "SELECT l.*,e.department,e.name,e.email FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE l.id=?", (leave_id,))
        if not lv: raise FriendlyError("Not found", 404)
        self.check_decider(c, u, lv["employee_id"], lv["department"])
        if lv["status"] != "Pending": raise FriendlyError(f"This request is already {lv['status']}", 409)
        status = "Approved" if act == "approve" else "Rejected"
        c.execute("UPDATE leaves SET status=?,decided_by=?,decided_at=? WHERE id=?",
                  (status, u["email"], datetime.now().isoformat(timespec="seconds"), lv["id"]))
        if status == "Approved":  # days marked absent automatically were in fact leave
            c.execute("DELETE FROM attendance WHERE employee_id=? AND day BETWEEN ? AND ? AND source='auto' AND check_in IS NULL",
                      (lv["employee_id"], lv["start"], lv["end"]))
        queue_outbox(c, "email", lv["email"], f"Leave {status.lower()}", f"{lv['kind']} leave {lv['start']} to {lv['end']}: {status}.")
        self.emit_later(c, "leave.decided", {"leave_id": lv["id"], "employee_id": lv["employee_id"], "status": status})
        audit(c, u["email"], "leave." + act, str(lv["id"]))
        return {"ok": True, "status": status}

    def check_decider(self, c, u, emp_id, department) -> None:
        """HR decides for everyone, a department head for their own team, nobody for themselves."""
        mine = self.my_employee(c, u)
        if mine and emp_id == mine["id"] and u["role"] != "Super Admin":
            raise FriendlyError("You cannot approve your own request", 403)
        if not is_hr(u) and not (u["role"] == "Dept Head" and department and department == u.get("department")):
            raise FriendlyError("Only HR or the employee's own department head can decide this", 403)

    # ---------- payroll ----------
    def payroll_settings(self, c) -> dict:
        return {k: get_setting(c, k, v) for k, v in PAYROLL_SETTINGS.items()}

    def payroll_inputs(self, c, emp_id, month) -> dict:
        """Absence, overtime, unpaid leave and loan instalments for one employee and month."""
        att = one(c, "SELECT COALESCE(SUM(status='Absent'),0) absent,COALESCE(SUM(overtime_min),0) ot FROM attendance"
                     " WHERE employee_id=? AND day LIKE ?", (emp_id, month + "-%"))
        last = f"{month}-31"
        unpaid = 0
        for r in rows(c, "SELECT start,end FROM leaves WHERE employee_id=? AND kind='Unpaid' AND status='Approved' AND start<=? AND end>=?",
                      (emp_id, last, month + "-01")):
            stop = min(date.fromisoformat(r["end"]), (date.fromisoformat(month + "-01") + timedelta(days=32)).replace(day=1) - timedelta(days=1))
            unpaid += (stop - max(date.fromisoformat(r["start"]), date.fromisoformat(month + "-01"))).days + 1
        loans = []
        for lr in rows(c, "SELECT * FROM hr_records WHERE kind='loan' AND employee_id=? AND status='Approved' AND deleted_at IS NULL", (emp_id,)):
            d = json.loads(lr["data"] or "{}")
            paid = one(c, "SELECT COALESCE(SUM(amount),0) s FROM loan_payments WHERE loan_id=? AND month<>?", (lr["id"], month))["s"]
            amount = loan_installment(d.get("amount", 0), d.get("months", 1), paid) if (lr["created"] or "")[:7] <= month else 0
            if amount: loans.append((lr["id"], amount))
        return {"absent_days": att["absent"], "overtime_min": att["ot"], "unpaid_leave_days": unpaid, "loans": loans}

    def run_payroll(self, c, month, actor) -> dict:
        """Generate or refresh a month. Items already paid are never changed."""
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(month or "")): raise FriendlyError("Enter the month like 2027-01")
        now, settings = datetime.now().isoformat(timespec="seconds"), self.payroll_settings(c)
        c.execute("INSERT OR IGNORE INTO payroll_runs(month,created,created_by) VALUES(?,?,?)", (month, now, actor))
        run = one(c, "SELECT * FROM payroll_runs WHERE month=?", (month,))
        paid = {r["employee_id"] for r in rows(c, "SELECT employee_id FROM payroll_items WHERE run_id=? AND status='Paid'", (run["id"],))}
        c.execute("DELETE FROM payroll_items WHERE run_id=? AND status<>'Paid'", (run["id"],))
        for e in rows(c, "SELECT * FROM employees WHERE COALESCE(status,'Active')<>'Exited' AND COALESCE(status,'Active')<>'Inactive' AND deleted_at IS NULL"):
            if e["id"] in paid: continue
            info = self.payroll_inputs(c, e["id"], month)
            c.execute("DELETE FROM loan_payments WHERE month=? AND loan_id IN (SELECT id FROM hr_records WHERE kind='loan' AND employee_id=?)", (month, e["id"]))
            pay = compute_pay(e, month, settings, info["absent_days"], info["overtime_min"], sum(x[1] for x in info["loans"]), info["unpaid_leave_days"])
            if not pay.eligible: continue
            for loan_id, amount in info["loans"]:
                c.execute("INSERT INTO loan_payments(loan_id,month,amount,created) VALUES(?,?,?,?)", (loan_id, month, amount, now))
            c.execute("INSERT INTO payroll_items(run_id,employee_id,basic,allowances,deductions,net,lines,warnings) VALUES(?,?,?,?,?,?,?,?)",
                      (run["id"], e["id"], pay.basic, pay.allowances, pay.deductions, pay.net,
                       json.dumps(pay.as_dict()["lines"]), json.dumps(pay.warnings)))
            if rule_enabled(c, "payroll.run_generated", "generate_payslips"):
                self.queue_once(c, e["email"], f"Payslip {month} ready", "Sign in to True North Central HR to view it.")
        t = one(c, "SELECT COALESCE(SUM(net),0) total,COUNT(*) n FROM payroll_items WHERE run_id=?", (run["id"],))
        c.execute("UPDATE payroll_runs SET total=?,status='Generated' WHERE id=?", (round(t["total"], 2), run["id"]))
        self.emit_later(c, "payroll.generated", {"month": month, "employees": t["n"]})
        audit(c, actor, "payroll.run", f"{month} employees={t['n']} total={t['total']:.2f}")
        return {"run_id": run["id"], "month": month, "total": round(t["total"], 2), "employees": t["n"], "locked_paid": len(paid)}

    def payroll_view(self, c, month) -> dict:
        run = one(c, "SELECT * FROM payroll_runs WHERE month=?", (month,))
        items = rows(c, "SELECT pi.*,e.name,e.department,e.bank_name,e.bank_account,e.bank_branch,e.bank_routing,e.wallet_provider,e.wallet_number"
                        " FROM payroll_items pi JOIN employees e ON e.id=pi.employee_id WHERE pi.run_id=? ORDER BY e.name", (run["id"],)) if run else []
        for i in items:
            i["lines"], i["warnings"] = json.loads(i["lines"] or "[]"), json.loads(i["warnings"] or "[]")
        return {"month": month, "run": run, "items": items,
                "wage_deadline": wage_deadline(month, get_setting(c, "weekly_off", "Friday"), set(self.holidays(c))),
                "totals": {"total": round(sum(i["net"] for i in items), 2),
                           "paid": round(sum(i["net"] for i in items if i["status"] == "Paid"), 2),
                           "unpaid": round(sum(i["net"] for i in items if i["status"] != "Paid"), 2)}}

    def pay_items(self, c, ids, actor) -> int:
        now, n = datetime.now().isoformat(timespec="seconds"), 0
        for i in ids:
            item = one(c, "SELECT pi.*,e.name,e.email,r.month FROM payroll_items pi JOIN employees e ON e.id=pi.employee_id"
                          " JOIN payroll_runs r ON r.id=pi.run_id WHERE pi.id=?", (i,))
            if not item: raise FriendlyError("Not found", 404)
            if item["status"] == "Paid": continue
            if item["net"] <= 0: raise FriendlyError(f"{item['name']}: net pay is not above zero, so it cannot be marked paid", 409)
            c.execute("UPDATE payroll_items SET status='Paid',paid_at=?,paid_by=? WHERE id=?", (now, actor, i))
            for loan in rows(c, "SELECT r.id,r.data,(SELECT SUM(amount) FROM loan_payments WHERE loan_id=r.id) s FROM hr_records r"
                                " WHERE r.kind='loan' AND r.employee_id=? AND r.status='Approved'", (item["employee_id"],)):
                if (loan["s"] or 0) + 0.005 >= float(json.loads(loan["data"] or "{}").get("amount") or 0):
                    c.execute("UPDATE hr_records SET status='Completed',updated=? WHERE id=?", (now, loan["id"]))
            audit(c, actor, "payroll.paid", f"{item['name']} {item['month']} BDT {item['net']:.2f}")
            n += 1
        return n

    def month_pack_data(self, c, month):
        like = month + "%"
        def one(sql, a=(like,)):
            r = c.execute(sql, a).fetchone(); return r[0] if r and r[0] is not None else 0
        headcount = c.execute("SELECT COUNT(*) FROM employees WHERE COALESCE(status,'Active')='Active' AND deleted_at IS NULL").fetchone()[0]
        joined = one("SELECT COUNT(*) FROM employees WHERE joined LIKE ? AND deleted_at IS NULL")
        exited = c.execute("SELECT COUNT(*) FROM employees WHERE status='Exited' AND deleted_at IS NULL").fetchone()[0]
        present = one("SELECT COUNT(*) FROM attendance WHERE day LIKE ? AND check_in IS NOT NULL")
        absent = one("SELECT COUNT(*) FROM attendance WHERE day LIKE ? AND status='Absent'")
        late = one("SELECT COUNT(*) FROM attendance WHERE day LIKE ? AND late_min>0")
        workdays = max(1, present + absent)  # recorded days only; 0% when nothing is recorded yet
        leave_taken = one("SELECT COALESCE(SUM(days),0) FROM leaves WHERE status='Approved' AND start LIKE ?")
        run = c.execute("SELECT * FROM payroll_runs WHERE month=?", (month,)).fetchone()
        pay_total = paid = unpaid = 0
        if run:
            pay_total = run["total"]
            paid = c.execute("SELECT COALESCE(SUM(net),0) FROM payroll_items WHERE run_id=? AND status='Paid'", (run["id"],)).fetchone()[0]
            unpaid = c.execute("SELECT COALESCE(SUM(net),0) FROM payroll_items WHERE run_id=? AND status!='Paid'", (run["id"],)).fetchone()[0]
        funnel = {r["status"]: r["n"] for r in rows(c, "SELECT status,COUNT(*) n FROM applications WHERE deleted_at IS NULL GROUP BY status")}
        exams = one("SELECT COUNT(*) FROM attempts WHERE submitted LIKE ?")
        viva = c.execute("SELECT COUNT(*) FROM viva_sessions WHERE score IS NOT NULL AND submitted_at LIKE ?", (like,)).fetchone()[0]
        expenses = c.execute("SELECT COALESCE(SUM(CAST(json_extract(data,'$.amount') AS REAL)),0) FROM hr_records WHERE kind='expense' AND status IN ('Approved','Reimbursed') AND deleted_at IS NULL AND created LIKE ?", (like,)).fetchone()[0]
        loans = c.execute("SELECT COALESCE(SUM(CAST(json_extract(data,'$.amount') AS REAL)),0) FROM hr_records WHERE kind='loan' AND status IN ('Approved','Completed') AND deleted_at IS NULL AND created LIKE ?", (like,)).fetchone()[0]
        nxt = (date.fromisoformat(month+"-01") + timedelta(days=32)).replace(day=1)
        expiries = []
        for r in rows(c, "SELECT * FROM hr_records WHERE kind='document' AND deleted_at IS NULL"):
            d = json.loads(r["data"] or "{}")
            if d.get("expiry") and month <= d["expiry"][:7] <= nxt.isoformat()[:7]:
                expiries.append({"title": r["title"], "expiry": d["expiry"], "employee_id": r["employee_id"]})
        auto = one("SELECT COUNT(*) FROM automation_logs WHERE created LIKE ?")
        return {"month": month, "headcount": headcount, "joined": joined, "exited": exited,
                "attendance_present": present, "attendance_absent": absent, "late_total": late,
                "attendance_percent": round(100*present/workdays, 1), "leave_taken_days": leave_taken,
                "payroll_total": pay_total, "payroll_paid": paid, "payroll_unpaid": unpaid,
                "recruitment_funnel": funnel, "hires": one("SELECT COUNT(DISTINCT application_id) FROM application_events WHERE to_status='Hired' AND created LIKE ?"),
                "exam_attempts": exams, "viva_scored": viva, "expenses_approved": expenses,
                "loans_approved": loans, "document_expiries": expiries, "automation_actions": auto}
    def run_automation_job(self, c, name, actor="automation"):
        today = date.today(); now = datetime.now(); detail = []
        hr_mail, fin_mail = get_setting(c, "notify_hr_email"), get_setting(c, "notify_finance_email")
        def log(action, d=""):
            auto_log(c, name, action, d); detail.append(f"{action}: {d}")
        if name == "auto-absent":
            # the scheduler waits for the cutoff; a person pressing "Run" has decided to mark now
            if actor in ("scheduler", "cron") and now.strftime("%H:%M") < get_setting(c, "absent_cutoff", "11:00"):
                return {"job": name, "actions": [], "waiting": "Before the absent cutoff"}
            day = today.isoformat()
            if day in self.holidays(c): log("holiday", self.holidays(c)[day])
            else:
                for e in rows(c, "SELECT * FROM employees WHERE COALESCE(status,'Active')='Active' AND deleted_at IS NULL AND COALESCE(joined,'')<=?"
                                 " AND id NOT IN (SELECT employee_id FROM attendance WHERE day=?)"
                                 " AND id NOT IN (SELECT employee_id FROM leaves WHERE status='Approved' AND start<=? AND end>=?)", (day, day, day, day)):
                    shift = self.shift_for(c, e)
                    if is_weekly_off(day, e.get("weekly_off") or shift.get("weekly_off") or get_setting(c, "weekly_off")): continue
                    if actor in ("scheduler", "cron") and _mins(shift["start"]) + int(shift["grace_min"]) > now.hour * 60 + now.minute: continue
                    c.execute("INSERT INTO attendance(employee_id,day,status,source,flags) VALUES(?,?,'Absent','auto','auto-absent')", (e["id"], day))
                    log("absent-marked", e["name"])
        elif name == "auto-checkout":
            buf = int(get_setting(c, "auto_checkout_buffer_min", 60))
            for a in rows(c, "SELECT a.*,e.name,e.shift_id,e.rotation_id FROM attendance a JOIN employees e ON e.id=a.employee_id WHERE a.day>=? AND a.check_in IS NOT NULL AND a.check_out IS NULL",
                          ((today - timedelta(days=7)).isoformat(),)):
                shift = self.shift_for(c, a, a["day"])
                end = datetime.fromisoformat(a["day"]) + timedelta(minutes=_mins(shift["end"]) + (1440 if _mins(shift["end"]) <= _mins(shift["start"]) else 0))
                if now < end + timedelta(minutes=buf): continue
                # closes at shift end, so a forgotten check-out never creates overtime
                c.execute("UPDATE attendance SET check_out=?,source='auto' WHERE id=?", (shift["end"] + ":00", a["id"]))
                self.refresh_flags(c, {"id": a["employee_id"], "shift_id": a["shift_id"], "rotation_id": a["rotation_id"]}, a["day"])
                c.execute("UPDATE attendance SET flags=TRIM(COALESCE(flags,'')||',auto-checkout',',') WHERE id=?", (a["id"],))
                log("auto-checkout", f"{a['name']} {a['day']}")
        elif name == "leave-accrual":
            month, last = today.strftime("%Y-%m"), get_setting(c, "leave_accrual_last", "") or ""
            if last == month: log("already-accrued", month)
            else:
                had = int(get_setting(c, "leave_accrual_extra", 0) or 0) if last[:4] in ("", month[:4]) else 0  # balances restart each year
                cur = had + int(get_setting(c, "leave_accrual_per_month", 1))
                for k, v in (("leave_accrual_extra", cur), ("leave_accrual_last", month)):
                    c.execute("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
                log("accrued", f"+{get_setting(c, 'leave_accrual_per_month')} day(s), extra={cur}")
        elif name == "document-expiry-alerts":
            for r in rows(c, "SELECT * FROM hr_records WHERE kind='document' AND deleted_at IS NULL"):
                d = json.loads(r["data"] or "{}")
                if d.get("expiry"):
                    days = (date.fromisoformat(d["expiry"]) - today).days
                    lvl = expiry_alert_level(days)
                    if lvl and days >= 0 and self.queue_once(c, hr_mail, f"Document expires within {lvl} day(s)", f"{r['title']} expires on {d['expiry']}"):
                        log("expiry-alert", f"{r['title']} {days}d")
        elif name == "birthday-anniversary":
            for e in rows(c, "SELECT * FROM employees WHERE COALESCE(status,'Active')='Active' AND deleted_at IS NULL"):
                if e.get("dob") and e["dob"][5:] == today.isoformat()[5:] and not one(c, "SELECT id FROM notices WHERE title=? AND created LIKE ?",
                                                                                    (f"Happy Birthday {e['name']}!", today.isoformat() + "%")):
                    c.execute("INSERT INTO notices(title,body,audience,created) VALUES(?,?,?,?)",
                              (f"Happy Birthday {e['name']}!", "Warm wishes from True North Central HR.", "Staff", now.isoformat(timespec="seconds")))
                    log("birthday", e["name"])
                if e.get("joined") and e["joined"][5:] == today.isoformat()[5:] and e["joined"][:4] != str(today.year):
                    if self.queue_once(c, e["email"], f"Work anniversary {today.year}", f"Congratulations {e['name']}!"): log("anniversary", e["name"])
        elif name == "exam-window-monitor":
            for e in rows(c, "SELECT * FROM exams WHERE status='Published' AND deleted_at IS NULL AND starts_at IS NOT NULL"):
                if exam_window_state(e["starts_at"], e["duration_min"] or 60)["state"] != "Window Closed": continue
                # nobody keeps an open paper after the window: whatever was saved in time is what counts
                for t in rows(c, "SELECT * FROM attempts WHERE exam_id=? AND status<>'Submitted'", (e["id"],)):
                    if not exam_expired((t["started"] or 0) + 120, e["duration_min"] or 60): continue
                    self.finish_attempt(c, t, e, json.loads(t["answers"] or "{}"), True, "window closed"); log("auto-submitted", f"attempt {t['id']}")
                if not e.get("results_published") and self.queue_once(c, hr_mail, "Publish exam results", f"{e['title']} ({e['starts_at']})"):
                    log("results-reminder", e["title"])
        elif name == "admit-card-auto-issue":
            if rule_enabled(c, "application.shortlisted", "issue_admit_card"):
                for a in rows(c, "SELECT * FROM applications WHERE status IN ('Shortlisted','Exam') AND roll IS NULL AND deleted_at IS NULL"):
                    c.execute("UPDATE applications SET roll=? WHERE id=?", (make_roll(a["id"]), a["id"])); log("admit-issued", a["app_id"])
        elif name == "onboarding-token-auto-issue":
            if rule_enabled(c, "offer.accepted", "issue_onboarding_token"):
                for a in rows(c, "SELECT a.id,a.app_id,u.email FROM applications a JOIN users u ON u.id=a.user_id LEFT JOIN onboardings o ON o.application_id=a.id"
                                 " WHERE a.status='Hired' AND a.deleted_at IS NULL AND o.id IS NULL"):
                    token = "TN-ONB-" + secrets.token_hex(4).upper()
                    c.execute("INSERT INTO onboardings(application_id,token) VALUES(?,?)", (a["id"], token))
                    queue_outbox(c, "email", a["email"], "Complete your joining form", f"Joining token: {token}. Open Joining & Onboarding and enter it with your mobile number.")
                    log("onboarding-issued", a["app_id"])  # the token itself is never logged
        elif name == "payroll-reminder":
            month = today.strftime("%Y-%m")
            if not c.execute("SELECT 1 FROM payroll_runs WHERE month=?", (month,)).fetchone():
                self.queue_once(c, fin_mail, "Payroll reminder", f"Generate the {month} payroll run"); log("payroll-reminder", month)
            else: log("payroll-ok", month)
        elif name == "late-summary":
            lates = rows(c, "SELECT e.name,e.department,a.late_min FROM attendance a JOIN employees e ON e.id=a.employee_id WHERE a.day=? AND a.late_min>0", (today.isoformat(),))
            for l in lates: log("late", f"{l['name']} ({l['department']}) {l['late_min']}m")
            for h in rows(c, "SELECT email,department FROM users WHERE role='Dept Head' AND COALESCE(status,'Active')='Active' AND deleted_at IS NULL"):
                mine = [f"{x['name']}: {x['late_min']} min" for x in lates if x["department"] == h["department"]]
                if mine: self.queue_once(c, h["email"], f"Late arrivals {today.isoformat()}", "\n".join(mine))
        elif name in ("probation-alerts", "contract-expiry-alerts"):
            col = "probation_end" if name == "probation-alerts" else "contract_end"
            what = "Probation ends" if col == "probation_end" else "Contract ends"
            for e in rows(c, f"SELECT * FROM employees WHERE COALESCE({col},'')<>'' AND deleted_at IS NULL AND COALESCE(status,'Active')<>'Exited'"):
                days = (date.fromisoformat(e[col]) - today).days
                if 0 <= days <= 30 and self.queue_once(c, hr_mail, f"{what} within 30 days", f"{e['name']}: {e[col]}"): log(col, f"{e['name']} {days}d")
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
        q = str(q or "")[:1000]; ql = q.lower(); today = date.today().isoformat(); month = today[:7]
        pack = self.month_pack_data(c, month)
        def has(*words):  # whole-word start for Latin text ("late" must not match "translate"), plain search for Bangla
            return any(re.search(r"\b" + re.escape(w), ql) if w.isascii() else w in ql for w in words)
        # actions first (confirmation handled by caller flag)
        action = None
        if has("approve leave","leave approve","chuti approve","ছুটি অনুমোদন"):
            lv = c.execute("SELECT l.id,e.name FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE l.status='Pending' AND l.id=COALESCE(?,l.id) ORDER BY l.id LIMIT 1", ((re.findall(r"#?(\d+)", ql) or [None])[0],)).fetchone()
            action = {"type":"approve_leave","leave_id":lv["id"] if lv else None,
                      "label":f"Approve leave #{lv['id']} ({lv['name']})" if lv else "No pending leave"}
        elif has("publish notice","notice dao","notice publish","নোটিশ"):
            text = re.sub(r"^\s*(please\s+)?(publish notice|notice publish|notice dao|নোটিশ( দাও| প্রকাশ করো)?)\s*[:\-–,]*\s*", "", q, flags=re.I).strip()
            if not text: return {"intent": "help", "answer": "Write the notice after the command, for example: publish notice: Office closes at 3 PM today."}
            action = {"type":"publish_notice","label":f"Publish this notice to staff: “{text}”","text":text}
        elif has("month pack","month-end","mas sesh","মাস শেষ"):
            action = {"type":"generate_month_pack","label":f"Generate month-end pack {month}","month":month}
        elif has("run automation","automation chalao","job run"):
            job = next((j["name"] for j in rows(c,"SELECT name FROM automation_jobs") if j["name"] in ql), "auto-absent")
            action = {"type":"run_job","label":f"Run automation job {job}","job":job}
        elif has("shortlist"):
            a = c.execute("SELECT id,app_id FROM applications WHERE status IN ('Applied','Screening') AND deleted_at IS NULL ORDER BY id LIMIT 1").fetchone()
            action = {"type":"shortlist","application_id":a["id"] if a else None,
                      "label":f"Shortlist {a['app_id']}" if a else "No Applied candidate"}
        if action:
            return {"intent":"action","answer":action["label"]+"." if action["label"].startswith("No ") else f"I can do this: {action['label']}. Confirm to execute (audit-logged).",
                    "action":action,"needs_confirmation":not action["label"].startswith("No ")}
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
            apps = rows(c,"SELECT a.*,j.title job_title,j.requirements,u.name candidate,u.email FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE a.deleted_at IS NULL AND a.status NOT IN ('Rejected','Hired')")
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
            self.decide_leave(c, u, int(action["leave_id"]), "approve"); result = {"approved_leave": action["leave_id"]}
        elif t == "publish_notice":
            text = action.get("text","Notice from Admin AI")
            cur = c.execute("INSERT INTO notices(title,body,audience,created) VALUES(?,?,?,?)",
                            ("Announcement", str(text)[:2000], "Staff", datetime.now().isoformat(timespec="seconds")))
            result = {"notice_id": cur.lastrowid}
        elif t == "generate_month_pack":
            month = action.get("month", date.today().strftime("%Y-%m")); pack = self.month_pack_data(c, month)
            c.execute("INSERT INTO month_packs(month,data,created,created_by) VALUES(?,?,?,?) ON CONFLICT(month) DO UPDATE SET data=excluded.data",
                      (month, json.dumps(pack), datetime.now().isoformat(timespec="seconds"), u["email"]))
            result = {"month": month}
        elif t == "run_job":
            result = self.run_automation_job(c, action.get("job","auto-absent"), u["email"]) or {}
        elif t == "shortlist" and action.get("application_id"):
            res = self.move_applications(c, u["email"], [action["application_id"]], "Shortlisted", "Confirmed in the assistant")
            if not res["changed"]: raise FriendlyError(res["skipped"][0]["reason"], 409)
            result = {"shortlisted": action["application_id"]}
        else:
            return None
        audit(c, u["email"], "ai.action." + str(t), json.dumps(result)[:200]); c.commit()
        return result
