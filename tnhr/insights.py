"""Read models for the staff workspace: home, notifications, calendar, analytics, approvals, search, backup."""
from __future__ import annotations
import calendar as _cal, json, re, statistics
from datetime import date, datetime, timedelta

from .core import *        # noqa: F401,F403
from .core import _mins
from .integrations import smtp_configured
from .security import HR_ROLES, PAY_ROLES, is_hr
from .storage import TABLES, get_setting, one, rows
from .web import FriendlyError

#: tables in the JSON backup. Accounts, sessions, keys and recruitment files need ``--backup`` (full copy).
BACKUP_TABLES = ("companies", "departments", "shifts", "jobs", "employees", "attendance", "leaves", "attendance_corrections",
                 "payroll_runs", "payroll_items", "hr_records", "loan_payments", "employee_transfers", "notices", "month_packs", "settings")
_FINANCE = ("expense", "loan", "examiner_settlement")
_TEAM = ("training", "appraisal", "ticket", "expense", "letter", "profile_update", "resignation")


def month_range(end: str, count: int) -> list[str]:
    y, m = int(end[:4]), int(end[5:7])
    out = []
    for _ in range(count):
        out.append(f"{y}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out[::-1]


class Insights:
    # ---------- who may decide ----------
    def can_decide_record(self, u, me, rec, department) -> bool:
        """May ``u`` decide this HR record? Nobody decides their own, except a Super Admin."""
        if me and rec.get("employee_id") == me["id"] and u["role"] != "Super Admin": return False
        if u["role"] in HR_ROLES: return True
        if u["role"] == "Finance": return rec["kind"] in _FINANCE
        return u["role"] == "Dept Head" and bool(department) and department == u.get("department") and rec["kind"] in _TEAM

    def pending_approvals(self, c, u) -> list:
        role, dept, me, items = u["role"], u.get("department") or "", self.my_employee(c, u), []
        team = lambda r: role in HR_ROLES or (role == "Dept Head" and r["department"] == dept and dept)  # noqa: E731
        mine = lambda r: me and r["employee_id"] == me["id"] and role != "Super Admin"  # noqa: E731
        for r in rows(c, "SELECT l.*,e.name,e.department FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE l.status='Pending' ORDER BY l.id"):
            if team(r) and not mine(r):
                items.append({"type": "leave", "id": r["id"], "title": f"{r['name']} {r['kind']} leave {r['start']}{'' if r['end'] == r['start'] else '→' + r['end']}", "who": r["name"],
                              "detail": f"{r['days']} day(s). {r['reason'] or ''}".strip(), "created": r["created"]})
        for r in rows(c, "SELECT r.*,e.name,e.department FROM hr_records r LEFT JOIN employees e ON e.id=r.employee_id WHERE r.status='Pending' AND r.deleted_at IS NULL ORDER BY r.id"):
            if self.can_decide_record(u, me, r, r["department"]):
                d = json.loads(r["data"] or "{}")
                extra = f"BDT {float(d['amount']):,.0f}" if d.get("amount") else ""
                items.append({"type": r["kind"], "id": r["id"], "title": r["title"], "who": r["name"], "detail": " · ".join(x for x in (extra, str(d.get("reason") or d.get("note") or "")) if x),
                              "created": r["created"]})
        if role in HR_ROLES:
            for r in rows(c, "SELECT x.*,e.name FROM attendance_corrections x JOIN employees e ON e.id=x.employee_id WHERE x.status='Pending' ORDER BY x.id"):
                if not mine(r):
                    times = " → ".join(t[:5] for t in (r["requested_in"], r["requested_out"]) if t)
                    items.append({"type": "attendance_correction", "id": r["id"], "title": f"{r['name']}: attendance correction {r['day']}", "who": r["name"],
                                  "detail": " · ".join(x for x in (times, r["reason"]) if x), "created": r["created"]})
        if role == "Super Admin":
            for r in rows(c, "SELECT id,name,email,requested_role FROM users WHERE status='Pending Activation' AND deleted_at IS NULL"):
                items.append({"type": "staff_activation", "id": r["id"], "title": r["email"], "who": r["name"], "detail": f"Requested role: {r['requested_role'] or 'Employee'}", "created": None})
        return items

    # ---------- attendance helper ----------
    def next_punch(self, c, emp) -> tuple[str, str]:
        """('in'|'out', day) for a clock press now. Night shifts close the previous day."""
        now, today = datetime.now(), date.today()
        shift = self.shift_for(c, emp)
        if _mins(shift["end"]) <= _mins(shift["start"]) and now.hour * 60 + now.minute < _mins(shift["start"]) - 720:
            y = (today - timedelta(days=1)).isoformat()
            r = one(c, "SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], y))
            if r and r["check_in"]: return "out", y
        r = one(c, "SELECT * FROM attendance WHERE employee_id=? AND day=?", (emp["id"], today.isoformat()))
        if not r or not r["check_in"]: return "in", today.isoformat()
        last = _mins(r["check_out"] or r["check_in"])
        if r["source"] in ("qr", "geo") and 0 <= now.hour * 60 + now.minute - last < 2: raise FriendlyError("You clocked a moment ago. Wait two minutes before clocking again.", 409)
        return "out", today.isoformat()

    # ---------- notices, notifications, home ----------
    def staff_notices(self, c, u, limit=20) -> list:
        me, all_of = self.my_employee(c, u), is_hr(u)
        company, dept = (me or {}).get("company"), (me or {}).get("department") or u.get("department")
        return [n for n in rows(c, "SELECT * FROM notices WHERE deleted_at IS NULL ORDER BY id DESC LIMIT 500")
                if all_of or (n["audience"] != "Candidates" and n["target_company"] in (None, "", company) and n["target_department"] in (None, "", dept))][:limit]

    def notifications(self, c, u) -> dict:
        seen, me, items = u.get("notifications_seen") or "", self.my_employee(c, u), []
        since = (datetime.now() - timedelta(days=30)).isoformat(timespec="seconds")
        def add(kind, title, detail, at, view): items.append({"type": kind, "title": title, "detail": detail, "at": at, "view": view, "unread": bool(at and at > seen)})
        for a in self.pending_approvals(c, u):
            add("approval", a["title"], a["detail"], a["created"] or "", "approvals")
        if me:
            for r in rows(c, "SELECT * FROM leaves WHERE employee_id=? AND decided_at>=?", (me["id"], since)):
                add("leave", f"{r['kind']} leave {r['status'].lower()}", f"{r['start']} → {r['end']}", r["decided_at"], "leave")
            for r in rows(c, "SELECT i.*,r.month FROM payroll_items i JOIN payroll_runs r ON r.id=i.run_id WHERE i.employee_id=? AND i.paid_at>=?", (me["id"], since)):
                add("payslip", f"Salary paid: {r['month']}", "Open your payslip", r["paid_at"], "self")
            for r in rows(c, "SELECT * FROM hr_records WHERE employee_id=? AND updated>=? AND status IN ('Approved','Rejected','Completed','Closed','Reimbursed') AND deleted_at IS NULL", (me["id"], since)):
                add("record", f"{r['title']}: {r['status'].lower()}", "", r["updated"], "self")
        for n in self.staff_notices(c, u, 10):
            if (n["created"] or "") >= since: add("notice", n["title"], (n["body"] or "")[:160], n["created"], "notices")
        items.sort(key=lambda x: x["at"] or "", reverse=True)
        return {"items": items[:50], "unread": sum(x["unread"] for x in items)}

    def checklist(self, c, u, me) -> list:
        """First-steps list. Every tick is computed from real data, never stored."""
        n = lambda sql: one(c, sql)["n"]  # noqa: E731
        items = [("two_step", bool(json.loads(u["profile"] or "{}").get("totp_enabled")), "security")]
        if u["role"] in ("Super Admin", "HR Admin", "HR"):
            items += [("office_location", get_setting(c, "office_lat") != "23.8103" or get_setting(c, "office_lng") != "90.4125", "settings"),
                      ("publish_job", n("SELECT COUNT(*) n FROM jobs WHERE status='Published' AND deleted_at IS NULL") > 0, "jobs"),
                      ("bank_details", n("SELECT COUNT(*) n FROM employees WHERE deleted_at IS NULL AND COALESCE(status,'Active')='Active' AND COALESCE(bank_account,'')='' AND COALESCE(wallet_number,'')=''") == 0, "employees"),
                      ("email_setup", smtp_configured(), "automation"),
                      ("demo_removed", n("SELECT COUNT(*) n FROM users WHERE email IN ('candidate@example.com','employee@truenorthdigital.tech') AND deleted_at IS NULL AND COALESCE(status,'Active')='Active'") == 0, "settings")]
        if me:
            items += [("own_phone", bool(me.get("phone")), "self"), ("own_emergency", bool(me.get("emergency")), "self"),
                      ("first_clock_in", bool(one(c, "SELECT id FROM attendance WHERE employee_id=? AND check_in IS NOT NULL LIMIT 1", (me["id"],))), "home")]
        return [{"key": k, "done": bool(d), "view": v} for k, d, v in items]

    def home_payload(self, c, u) -> dict:
        me, today = self.my_employee(c, u), date.today().isoformat()
        out = {"name": u["name"], "role": u["role"], "today": today, "employee": None, "approvals": len(self.pending_approvals(c, u)),
               "notices": self.staff_notices(c, u, 4), "checklist": self.checklist(c, u, me),
               "next_holidays": [{"date": d, "title": t} for d, t in sorted(self.holidays(c).items()) if d >= today][:3]}
        if me:
            shift = self.shift_for(c, me)
            slip = one(c, "SELECT i.id,i.net,i.status,r.month FROM payroll_items i JOIN payroll_runs r ON r.id=i.run_id WHERE i.employee_id=? ORDER BY r.month DESC LIMIT 1", (me["id"],))
            out.update({"employee": {k: me[k] for k in ("id", "name", "designation", "department", "company")},
                        "attendance_today": one(c, "SELECT check_in,check_out,status,late_min FROM attendance WHERE employee_id=? AND day=?", (me["id"], today)),
                        "shift": {k: shift[k] for k in ("start", "end", "grace_min")}, "clock_in_allowed": str(get_setting(c, "geo_clock_in", "1")) == "1",
                        "weekly_off": is_weekly_off(today, me.get("weekly_off") or "Friday"), "holiday_today": self.holidays(c).get(today),
                        "leave_balances": self.leave_balances(c, me["id"]), "latest_payslip": slip,
                        "pending_requests": one(c, "SELECT (SELECT COUNT(*) FROM leaves WHERE employee_id=? AND status='Pending')+(SELECT COUNT(*) FROM hr_records WHERE employee_id=? AND status='Pending' AND deleted_at IS NULL)"
                                                   "+(SELECT COUNT(*) FROM attendance_corrections WHERE employee_id=? AND status='Pending') n", (me["id"],) * 3)["n"]})
        return out

    # ---------- calendar ----------
    def calendar(self, c, u, month) -> dict:
        role, dept, me = u["role"], u.get("department") or "", self.my_employee(c, u)
        first = date.fromisoformat(month + "-01"); last = first.replace(day=_cal.monthrange(first.year, first.month)[1])
        lo, hi, ev = first.isoformat(), last.isoformat(), []
        def add(kind, day, title, view, end=None): ev.append({"type": kind, "date": day, "end": end or day, "title": title, "view": view})
        for d, t in self.holidays(c).items():
            if lo <= d <= hi: add("holiday", d, t, "calendar")
        for r in rows(c, "SELECT l.*,e.name,e.department FROM leaves l JOIN employees e ON e.id=l.employee_id WHERE l.status='Approved' AND l.start<=? AND l.end>=?", (hi, lo)):
            if role in HR_ROLES or (role == "Dept Head" and r["department"] == dept) or (me and r["employee_id"] == me["id"]):
                add("leave", max(r["start"], lo), f"{r['name']}: {r['kind']} leave", "leave", min(r["end"], hi))
        if role in HR_ROLES:
            for r in rows(c, "SELECT i.at,u.name FROM interviews i JOIN applications a ON a.id=i.application_id JOIN users u ON u.id=a.user_id WHERE i.at LIKE ?", (month + "%",)):
                add("interview", r["at"][:10], f"Interview: {r['name']} {r['at'][11:16]}", "pipeline")
            for r in rows(c, "SELECT v.at,u.name FROM viva_sessions v JOIN applications a ON a.id=v.application_id JOIN users u ON u.id=a.user_id WHERE v.at LIKE ?", (month + "%",)):
                add("interview", r["at"][:10], f"Viva: {r['name']} {r['at'][11:16]}", "viva")
            for r in rows(c, "SELECT starts_at,title FROM exams WHERE deleted_at IS NULL AND starts_at LIKE ?", (month + "%",)):
                add("exam", r["starts_at"][:10], f"{r['title']} {r['starts_at'][11:16]}", "exams")
            for col, what in (("probation_end", "Probation ends"), ("contract_end", "Contract ends")):
                for r in rows(c, f"SELECT name,{col} d FROM employees WHERE deleted_at IS NULL AND {col} LIKE ?", (month + "%",)):
                    add("deadline", r["d"], f"{what}: {r['name']}", "employees")
        if role in PAY_ROLES:
            due = self.payroll_view(c, (first - timedelta(days=1)).strftime("%Y-%m"))["wage_deadline"]
            if lo <= due <= hi: add("deadline", due, "Last day to pay wages (7th working day)", "payroll")
        ev.sort(key=lambda e: (e["date"], e["type"]))
        return {"month": month, "weekly_off": get_setting(c, "weekly_off", "Friday"), "events": ev}

    # ---------- analytics ----------
    def analytics(self, c, u, count) -> dict:
        """Counts from recorded data only. Each metric names the fields it reads and its limits."""
        months = month_range(date.today().strftime("%Y-%m"), count)
        by = lambda sql, *a: {r["m"]: r for r in rows(c, sql, a)}  # noqa: E731
        pay = by("SELECT r.month m,SUM(i.net) net,SUM(i.net-0)/COUNT(*) avg,COUNT(*) n FROM payroll_items i JOIN payroll_runs r ON r.id=i.run_id GROUP BY r.month")
        out = {"months": months, "metrics": [
            {"key": "payroll", "unit": "BDT", "series": [round(pay[m]["net"], 2) if m in pay else None for m in months],
             "lineage": "payroll_items.net, payroll_runs.month"}], "payroll_checks": self.payroll_checks(c)}
        if u["role"] == "Finance": return out
        att = by("SELECT substr(day,1,7) m,SUM(check_in IS NOT NULL) p,SUM(status='Absent') a,SUM(late_min>0) late,SUM(COALESCE(overtime_min,0)) ot FROM attendance GROUP BY m")
        def rate(m, part, *whole):
            r = att.get(m)
            total = sum(r[w] or 0 for w in whole) if r else 0
            return round(100 * (r[part] or 0) / total, 1) if total else None
        hires = []
        for r in rows(c, "SELECT a.created,MIN(v.created) hired FROM application_events v JOIN applications a ON a.id=v.application_id WHERE v.to_status='Hired' GROUP BY a.id"):
            hires.append((datetime.fromisoformat(r["hired"]) - datetime.fromisoformat(r["created"])).days)
        reached = {}
        for r in rows(c, "SELECT a.id,a.status,GROUP_CONCAT(v.to_status) seen FROM applications a LEFT JOIN application_events v ON v.application_id=a.id WHERE a.deleted_at IS NULL GROUP BY a.id"):
            best = max((PIPELINE.index(s) for s in [r["status"], *(r["seen"] or "").split(",")] if s in PIPELINE and s != "Rejected"), default=0)
            for i in range(best + 1): reached[PIPELINE[i]] = reached.get(PIPELINE[i], 0) + 1
        since = (date.today() - timedelta(days=30)).isoformat()
        out["metrics"] = [
            {"key": "absence_rate", "unit": "%", "series": [rate(m, "a", "p", "a") for m in months], "lineage": "attendance.status='Absent' ÷ (check-ins + absences)"},
            {"key": "late_rate", "unit": "%", "series": [rate(m, "late", "p") for m in months], "lineage": "attendance.late_min > 0 ÷ check-ins"},
            {"key": "overtime_hours", "unit": "h", "series": [round((att[m]["ot"] or 0) / 60, 1) if m in att else None for m in months], "lineage": "attendance.overtime_min"},
            *out["metrics"]]
        out["funnel"] = {"stages": [{"stage": s, "count": reached.get(s, 0)} for s in PIPELINE[:-1]], "lineage": "applications.status and application_events (stages reached)"}
        out["time_to_hire"] = {"days": statistics.median(hires) if hires else None, "hires": len(hires), "lineage": "application_events 'Hired' minus applications.created (median)"}
        out["follow_up"] = {"people": rows(c, "SELECT e.id,e.name,e.department,SUM(a.status='Absent') absences,SUM(a.late_min>0) lates FROM attendance a JOIN employees e ON e.id=a.employee_id"
                                              " WHERE a.day>=? AND e.deleted_at IS NULL AND COALESCE(e.status,'Active')='Active' GROUP BY e.id HAVING absences>=3 OR lates>=5 ORDER BY absences DESC,lates DESC", (since,)),
                            "lineage": "attendance, last 30 days: 3 or more absences, or 5 or more late days"}
        out["headcount"] = {"departments": rows(c, "SELECT COALESCE(NULLIF(department,''),'Not set') name,COUNT(*) n FROM employees WHERE deleted_at IS NULL AND COALESCE(status,'Active')<>'Exited' GROUP BY 1 ORDER BY n DESC"),
                            "lineage": "employees.department, excluding exited staff"}
        return out

    def payroll_checks(self, c) -> list:
        """Things a person should look at before paying. Rules only; nothing is blocked or changed."""
        runs = rows(c, "SELECT * FROM payroll_runs ORDER BY month DESC LIMIT 2")
        if not runs: return []
        items = lambda run: {r["employee_id"]: r for r in rows(c, "SELECT i.*,e.name,e.bank_account,e.wallet_number FROM payroll_items i JOIN employees e ON e.id=i.employee_id WHERE i.run_id=?", (run["id"],))}  # noqa: E731
        cur, prev, out, accounts = items(runs[0]), items(runs[1]) if len(runs) > 1 else {}, [], {}
        for e, r in cur.items():
            if r["net"] <= 0: out.append({"employee": r["name"], "check": "net_not_positive", "value": r["net"]})
            old = prev.get(e)
            if old and old["net"] > 0 and abs(r["net"] - old["net"]) / old["net"] > 0.3:
                out.append({"employee": r["name"], "check": "net_changed", "value": round(100 * (r["net"] - old["net"]) / old["net"])})
            acct = r["bank_account"] or r["wallet_number"]
            if acct and acct in accounts: out.append({"employee": r["name"], "check": "shared_account", "value": accounts[acct]})
            elif acct: accounts[acct] = r["name"]
        return [{**x, "month": runs[0]["month"]} for x in out]

    # ---------- search ----------
    def search(self, c, u, q) -> dict:
        q = str(q or "").strip().lower()[:80]
        out = {"employees": [], "candidates": [], "jobs": []}
        if len(q) < 2: return out
        like, role, dept = "%" + re.sub(r"([%_\\])", r"\\\1", q) + "%", u["role"], u.get("department") or ""
        if role in HR_ROLES or role == "Dept Head":
            out["employees"] = rows(c, "SELECT id,name,email,department,designation FROM employees WHERE deleted_at IS NULL AND (?<>'Dept Head' OR department=?)"
                                       " AND lower(name||' '||COALESCE(email,'')||' '||COALESCE(department,'')) LIKE ? ESCAPE '\\' ORDER BY name LIMIT 20", (role, dept, like))
        if role in HR_ROLES:
            out["candidates"] = rows(c, "SELECT a.id,a.job_id,a.app_id,a.status,u.name,u.email FROM applications a JOIN users u ON u.id=a.user_id WHERE a.deleted_at IS NULL"
                                        " AND lower(u.name||' '||u.email||' '||a.app_id) LIKE ? ESCAPE '\\' ORDER BY a.id DESC LIMIT 20", (like,))
        out["jobs"] = rows(c, "SELECT id,title,company,department,status FROM jobs WHERE deleted_at IS NULL AND (status='Published' OR ?)"
                              " AND lower(title||' '||company) LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT 20", (role in HR_ROLES, like))
        return out

    # ---------- JSON backup ----------
    def export_backup(self, c) -> dict:
        data = {t: rows(c, f"SELECT * FROM {t}") for t in BACKUP_TABLES}
        data["settings"] = [r for r in data["settings"] if r["k"] != "qr_secret"]
        data["hr_records"] = [r for r in data["hr_records"] if r["kind"] not in ("api_key", "webhook")]
        return {"backup": data, "exported_at": datetime.now().isoformat(timespec="seconds"),
                "note": "HR data only. Accounts, passwords, candidates and exam scripts are not in this file; use 'python3 app.py --backup FILE' for a full copy."}

    def restore_backup(self, c, data) -> dict:
        """All or nothing: one bad row cancels the whole restore."""
        if not isinstance(data, dict): raise FriendlyError("This is not a backup file")
        unknown = [t for t in data if t not in BACKUP_TABLES]
        if unknown: raise FriendlyError("The file has tables that cannot be restored: " + ", ".join(map(str, unknown))[:200])
        done = {}
        try:
            for table in BACKUP_TABLES:
                cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
                for n, rec in enumerate(data.get(table) or [], 1):
                    if table == "hr_records" and rec.get("kind") in ("api_key", "webhook"): raise ValueError("keys cannot be restored")
                    if table == "settings" and rec.get("k") == "qr_secret": continue
                    keys = [k for k in rec if k in cols]
                    try: c.execute(f"INSERT OR REPLACE INTO {table}({','.join(keys)}) VALUES({','.join('?' * len(keys))})", [rec[k] for k in keys])
                    except Exception as exc: raise ValueError(f"{table} row {n}: {exc}")
                    done[table] = n
        except Exception as exc:
            c.rollback()
            raise FriendlyError(f"Nothing was restored. {exc}"[:300])
        return {"restored": sum(done.values()), "tables": done}
