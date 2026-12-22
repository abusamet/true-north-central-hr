"""v0.7: security, exam integrity, payroll, attendance, leave, integrations and platform behaviour."""
import hashlib, hmac, http.server, json, os, sqlite3, sys, tempfile, threading, time, unittest, urllib.request, urllib.error
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("TNHR_DB", os.path.join(tempfile.mkdtemp(), "test.sqlite3"))
import app
from tnhr import integrations, storage
from tnhr.services import Services
from http.server import ThreadingHTTPServer

PIN = "TN-HALL-2026"
PASSWORDS = {"admin": "Admin@123", "hr": "Hr@12345", "head": "Head@123", "finance": "Finance@123",
             "hradmin": "HrAdmin@123", "employee": "Employee@123"}


class Live(unittest.TestCase):
    """Each class gets its own fresh database and server."""
    @classmethod
    def setUpClass(cls):
        cls.old_path = storage.DB_PATH
        storage.DB_PATH = Path(tempfile.mkdtemp()) / "v07.sqlite3"
        app._RATE.clear(); app.init_db(); cls.tokens = {}
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler); cls.srv.daemon_threads = True
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); storage.DB_PATH = cls.old_path; app._RATE.clear()

    def raw(self, path, method="GET", body=None, token=None, headers=None):
        data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method, data=data,
                                     headers={**({"Authorization": "Bearer " + token} if token else {}), **(headers or {})})
        try:
            with urllib.request.urlopen(req) as r: return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e: return e.code, e.read(), e.headers

    def call(self, *a, **k):
        s, b, _ = self.raw(*a, **k)
        try: return s, json.loads(b)
        except ValueError: return s, b.decode("utf-8", "replace")

    def tok(self, who):
        if who not in self.tokens:
            s, d = self.call("/api/auth/login", "POST", {"username": who, "password": PASSWORDS[who]}); self.assertEqual(s, 200, d)
            self.tokens[who] = d["token"]
        return self.tokens[who]

    def sql(self, q, *a):
        c = storage.db()
        try:
            out = [dict(r) for r in c.execute(q, a).fetchall()]; c.commit(); return out
        finally: c.close()

    def candidate(self, name, job=1, phone=None, **cv):
        phone = phone or f"017{abs(hash(name)) % 10**8:08d}"
        s, d = self.call("/api/auth/register", "POST", {"name": name, "email": f"{name.lower()}@example.com", "password": "Test@12345"}); self.assertEqual(s, 200, d)
        tok = d["token"]; s, d = self.call("/api/apply", "POST", {"job_id": job, "cv": {"phone": phone, **cv}}, tok); self.assertEqual(s, 200, d)
        return tok, self.sql("SELECT * FROM applications WHERE app_id=?", d["app_id"])[0], phone

    def live_exam(self, job=1, minutes=30, ago=2, **kw):
        body = {"title": "Live exam", "job_id": job, "duration_min": minutes, "hall_pin": PIN,
                "starts_at": (datetime.now() - timedelta(minutes=ago)).isoformat(timespec="seconds"),
                "questions": [{"type": "mcq", "q": "1", "options": ["A", "B"], "answer": "A", "marks": 10}, {"type": "written", "q": "2", "marks": 20}], **kw}
        s, d = self.call("/api/exams", "POST", body, self.tok("hr")); self.assertEqual(s, 200, d); return d["id"]

    def to_exam(self, app_row):
        s, d = self.call("/api/admin/applications/status", "POST", {"ids": [app_row["id"]], "status": "Exam"}, self.tok("hr")); self.assertEqual(d["changed"], 1)
        return self.sql("SELECT * FROM applications WHERE id=?", app_row["id"])[0]

    def enter(self, row, phone, exam, **kw):
        return self.call("/api/exam/entry", "POST", {"exam_id": exam, "hall_pin": PIN, "full_name": "X", "mobile": phone, "roll_id": row["roll"], "declaration": True, **kw})


class SecurityTests(Live):
    def test_private_endpoints_need_sign_in(self):
        for path in ("/api/employees", "/api/attendance", "/api/leaves", "/api/payroll", "/api/payroll/1/payslip", "/api/employees/1/history", "/api/staff/home"):
            self.assertEqual(self.call(path)[0], 401, path)

    def test_token_in_url_is_refused(self):
        self.assertEqual(self.call("/api/staff/employees?token=" + self.tok("hr"))[0], 401)

    def test_employee_sees_only_own_records(self):
        t = self.tok("employee")
        self.assertEqual(self.call("/api/payroll/2/payslip", token=t)[0], 403)
        self.assertEqual(self.call("/api/payroll/1/payslip", token=t)[0], 200)
        self.assertEqual(self.call("/api/employees/2/history", token=t)[0], 403)
        self.assertEqual(self.call("/api/staff/leaves/balance/2", token=t)[0], 403)
        self.assertEqual(self.call("/api/staff/leaves", "POST", {"employee_id": 2, "start": "2027-03-01", "end": "2027-03-01"}, t)[0], 403)
        self.assertEqual(self.call("/api/staff/attendance/corrections", "POST", {"employee_id": 2, "reason": "x"}, t)[0], 403)
        d = self.call("/api/staff/dashboard", token=t)[1]
        self.assertNotIn("month_end_summary", d); self.assertNotIn("recent_activity", d)
        self.assertEqual(self.call("/api/staff/approvals", token=t)[1]["count"], 0)
        self.assertEqual(self.call("/api/staff/search?q=demo", token=t)[1]["candidates"], [])

    def test_dept_head_has_no_pay_data_and_no_hr_powers(self):
        t = self.tok("head"); people = self.call("/api/staff/employees", token=t)[1]
        self.assertTrue(people); self.assertTrue(all(p["department"] == "Marketing" and "basic" not in p and "bank_account" not in p for p in people))
        self.assertEqual(self.call("/api/staff/employees/2", token=t)[0], 403)
        for path, body in (("/api/exams", {"title": "x"}), ("/api/admin/offers", {"application_id": 1, "salary": 1}), ("/api/staff/pipeline/move", {"application_id": 1, "stage": "Hired"})):
            self.assertEqual(self.call(path, "POST", body, t)[0], 403, path)
        self.assertEqual(self.call("/api/staff/month-pack", token=t)[0], 403)
        self.assertFalse(any(k.startswith("payroll") for k in self.call("/api/staff/dashboard", token=t)[1]["month_end_summary"]))

    def test_hr_cannot_create_or_become_admin(self):
        t = self.tok("hr")
        self.assertEqual(self.call("/api/admin/staff-accounts", "POST", {"name": "A", "email": "a@x.com", "mobile": "01711111111", "role": "Super Admin"}, t)[0], 403)
        self.assertEqual(self.call("/api/staff/crud/users", "PUT", {"id": 2, "name": "x"}, t)[0], 403)
        s, d = self.call("/api/staff/crud/users", "PUT", {"id": 2, "role": "Super Admin"}, self.tok("admin")); self.assertEqual(s, 400)

    def test_last_super_admin_is_protected(self):
        self.assertEqual(self.call("/api/staff/users/1/deactivate", "POST", {}, self.tok("admin"))[0], 409)
        self.assertEqual(self.call("/api/admin/users/role", "POST", {"user_id": 1, "role": "HR"}, self.tok("admin"))[0], 409)

    def test_deactivation_ends_session_at_once(self):
        s, d = self.call("/api/staff/users", "POST", {"name": "Temp", "email": "temp@example.com", "role": "Finance"}, self.tok("admin"))
        self.assertTrue(d["temporary_password"]); uid = d["id"]
        s, d = self.call("/api/auth/login", "POST", {"email": "temp@example.com", "password": d["temporary_password"]}); t = d["token"]
        self.assertTrue(d["must_change_password"]); self.assertEqual(self.call("/api/staff/payroll", token=t)[0], 403)  # must set a password first
        self.call(f"/api/staff/users/{uid}/deactivate", "POST", {}, self.tok("admin"))
        self.assertEqual(self.call("/api/auth/me", token=t)[0], 401)

    def test_expired_session(self):
        s, d = self.call("/api/auth/login", "POST", {"username": "hradmin", "password": PASSWORDS["hradmin"]})
        self.sql("UPDATE sessions SET created=? WHERE token=?", time.time() - 13 * 3600, d["token"])
        self.assertEqual(self.call("/api/auth/me", token=d["token"])[0], 401)

    def test_sign_in_throttle_blocks_even_the_right_password(self):
        for _ in range(10): self.call("/api/auth/login", "POST", {"username": "finance", "password": "nope"})
        s, d = self.call("/api/auth/login", "POST", {"username": "finance", "password": PASSWORDS["finance"]}); self.assertEqual(s, 429)
        app._RATE.clear()

    def test_guest_mobile_guessing_is_throttled(self):
        for n in range(10): self.call("/api/guest/login", "POST", {"code": "TN-2026-0001", "mobile": f"0190000000{n}"})
        self.assertEqual(self.call("/api/guest/login", "POST", {"code": "TN-2026-0001", "mobile": "01700000000"})[0], 429)
        app._RATE.clear()

    def test_ambiguous_username_is_not_guessed(self):
        self.call("/api/auth/register", "POST", {"name": "Fake", "email": "hr@evil.example", "password": "Test@12345"})
        self.assertEqual(self.call("/api/auth/login", "POST", {"username": "hr", "password": "Test@12345"})[0], 401)
        self.assertEqual(self.call("/api/auth/login", "POST", {"username": "hr", "password": PASSWORDS["hr"]})[0], 200)

    def test_public_profile_cannot_set_role_or_2fa(self):
        s, d = self.call("/api/auth/register", "POST", {"name": "Sly", "email": "sly@example.com", "password": "Test@12345", "role": "Super Admin", "profile": {"totp_enabled": True}})
        self.assertEqual(d["user"]["role"], "Candidate"); self.assertNotIn("totp_enabled", d["user"]["profile"])

    def test_script_in_names_is_escaped_in_documents(self):
        evil = "<script>alert(1)</script>"
        s, d = self.call("/api/staff/employees", "POST", {"name": evil, "department": evil, "basic": 1000}, self.tok("hr")); eid = d["id"]
        for path in (f"/api/staff/employees/{eid}/id-card", f"/api/payroll/{eid}/payslip"):
            self.assertNotIn(evil, self.call(path, token=self.tok("hr"))[1], path)
        jid = self.call("/api/jobs", "POST", {"title": evil, "description": evil, "status": "Published"}, self.tok("hr"))[1]["id"]
        self.assertNotIn(evil, self.call(f"/job/{jid}")[1])
        self.call("/api/notices", "POST", {"title": evil, "body": evil}, self.tok("hr"))
        self.assertNotIn(evil, self.call("/notices-page")[1])
        self.call("/api/staff/crud/employees", "DELETE", {"id": eid}, self.tok("hr"))

    def test_headers_errors_and_limits(self):
        s, b, h = self.raw("/"); self.assertIn("script-src 'self'", h["Content-Security-Policy"]); self.assertEqual(h["X-Frame-Options"], "DENY")
        self.assertEqual(self.raw("/static/../app.py")[0], 404); self.assertEqual(self.raw("/static/%2e%2e/app.py")[0], 404)
        self.assertEqual(self.call("/api/auth/login", "POST", b"{bad")[0], 400)
        s, d = self.call("/api/admin/interviews", "POST", {}, self.tok("hr")); self.assertEqual(s, 400); self.assertIn("application_id", d["error"])
        s, b, h = self.raw("/api/jobs", headers={"Accept-Encoding": "gzip"}); self.assertEqual(h["Content-Encoding"], "gzip")
        s, b, h = self.raw("/static/js/print.js"); self.assertEqual(self.raw("/static/js/print.js", headers={"If-None-Match": h["ETag"]})[0], 304)

    def test_photo_must_be_an_image(self):
        s, d = self.call("/api/auth/register", "POST", {"name": "Pic", "email": "pic@example.com", "password": "Test@12345"})
        s, d = self.call("/api/apply", "POST", {"job_id": 1, "cv": {"photo": "data:text/html;base64,PHNjcmlwdD4="}}, d["token"]); self.assertEqual(s, 400)

    def test_csv_formula_is_neutralised(self):
        self.assertIn("'=1+1", app.to_csv([{"a": "=1+1"}], ["a"]))
        self.assertIn("-5", app.to_csv([{"a": -5}], ["a"])); self.assertNotIn("'-5", app.to_csv([{"a": -5}], ["a"]))

    def test_sessions_list_hides_tokens(self):
        t = self.tok("hr"); s, d = self.call("/api/staff/sessions", token=t); self.assertNotIn(t, json.dumps(d)); self.assertTrue(any(x["current"] for x in d))

    def test_settings_are_validated_and_secret_hidden(self):
        t = self.tok("admin")
        self.assertNotIn("qr_secret", self.call("/api/staff/settings", token=t)[1])
        self.assertEqual(self.call("/api/staff/settings", "PUT", {"settings": {"grace_min": "many"}}, t)[0], 400)
        self.assertEqual(self.call("/api/staff/settings", "PUT", {"settings": {"made_up": "1"}}, t)[0], 400)
        self.assertNotEqual(self.sql("SELECT v FROM settings WHERE k='qr_secret'")[0]["v"], "tn-qr-demo-secret-change-me")

    def test_backup_is_atomic_and_has_no_credentials(self):
        t = self.tok("admin"); d = self.call("/api/staff/backup", token=t)[1]
        self.assertNotIn("users", d["backup"]); self.assertNotIn("sessions", d["backup"])
        before = self.sql("SELECT COUNT(*) n FROM companies")[0]["n"]
        bad = {"companies": [{"id": 900, "name": "New"}], "employees": [{"id": {"x": 1}}]}
        self.assertEqual(self.call("/api/staff/backup", "POST", {"backup": bad}, t)[0], 400)
        self.assertEqual(self.sql("SELECT COUNT(*) n FROM companies")[0]["n"], before)
        self.assertEqual(self.call("/api/staff/backup", "POST", {"backup": {"users": []}}, t)[0], 400)

    def test_full_backup_copy(self):
        target = Path(tempfile.mkdtemp()) / "copy.sqlite3"; app.backup_database(str(target))
        self.assertGreater(sqlite3.connect(target).execute("SELECT COUNT(*) FROM users").fetchone()[0], 3)
        with self.assertRaises(SystemExit): app.backup_database(str(target))


class GoogleTests(Live):
    ENV = {"GOOGLE_CLIENT_ID": "cid", "GOOGLE_CLIENT_SECRET": "sec", "TNHR_PUBLIC_URL": "https://hr.example.com"}

    def exchange(self, **over):
        import base64, io
        claims = {"aud": "cid", "iss": "https://accounts.google.com", "exp": time.time() + 60, "email": "hr@truenorthdigital.tech", "email_verified": True, **over}
        tok = "h." + base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=") + ".s"
        with mock.patch.dict(os.environ, self.ENV), mock.patch.object(integrations.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps({"id_token": tok}).encode())):
            return integrations.google_exchange("code")

    def test_not_configured_is_honest(self):
        self.assertEqual(self.call("/api/auth/google", "POST", {})[0], 501)
        with mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "cid"}): self.assertFalse(app.google_oauth_config()["configured"])

    def test_token_claims_are_checked(self):
        self.assertEqual(self.exchange()["email"], "hr@truenorthdigital.tech")
        for bad in ({"aud": "other"}, {"iss": "https://evil"}, {"exp": 1}, {"email_verified": False}):
            with self.assertRaises(ValueError): self.exchange(**bad)

    def test_flow_needs_matching_state_and_existing_account(self):
        import http.client
        with mock.patch.dict(os.environ, self.ENV), mock.patch("tnhr.routes_public.google_exchange", side_effect=lambda code: {"email": code}):
            s, b, h = self.raw("/api/auth/google", "POST", {}); self.assertIn("accounts.google.com", json.loads(b)["url"])
            state = h["Set-Cookie"].split("tnhr_gstate=")[1].split(";")[0]
            def back(code, st, cookie):
                c = http.client.HTTPConnection("127.0.0.1", self.port); c.request("GET", f"/api/auth/google/callback?code={code}&state={st}", headers={"Cookie": f"tnhr_gstate={cookie}"})
                r = c.getresponse(); r.read(); c.close(); return r.getheader("Location")
            self.assertIn("google_error", back("hr@truenorthdigital.tech", state, "other"))
            self.assertIn("no_account", back("stranger@example.com", state, state))
            ticket = back("hr@truenorthdigital.tech", state, state).split("google=")[1]
        s, d = self.call("/api/auth/google/finish", "POST", {"ticket": ticket}); self.assertEqual(d["user"]["role"], "HR")
        self.assertEqual(self.call("/api/auth/google/finish", "POST", {"ticket": ticket})[0], 401)  # single use


class ExamIntegrityTests(Live):
    def test_no_side_door(self):
        t, row, phone = self.candidate("Sidedoor"); eid = self.live_exam()
        self.assertEqual(self.call(f"/api/exams/{eid}/start", "POST", {}, t)[0], 400)
        self.assertEqual(self.call(f"/api/exams/{eid}/start", "POST", {"declaration": True, "hall_pin": "WRONG"}, t)[0], 401)
        self.assertEqual(self.call(f"/api/exams/{eid}/start", "POST", {"declaration": True, "hall_pin": PIN}, t)[0], 403)  # no roll yet
        self.to_exam(row)
        self.assertEqual(self.call("/api/exams/1/start", "POST", {"declaration": True, "hall_pin": PIN}, t)[0], 403)  # upcoming: waiting only
        self.assertEqual(self.call(f"/api/exams/{eid}/start", "POST", {"declaration": True, "hall_pin": PIN}, t)[0], 200)

    def test_wrong_post_and_rejected(self):
        t, row, phone = self.candidate("Otherpost", job=3); row = self.to_exam(row); eid = self.live_exam(job=1)
        self.assertEqual(self.enter(row, phone, eid)[0], 403)
        self.call("/api/admin/applications/status", "POST", {"ids": [row["id"]], "status": "Rejected", "reason": "test"}, self.tok("hr"))
        self.assertEqual(self.enter(row, phone, self.live_exam(job=3))[0], 403)

    def test_guest_can_submit_and_marks_never_leak(self):
        t, row, phone = self.candidate("Guestsub"); row = self.to_exam(row); eid = self.live_exam()
        s, e = self.enter(row, phone, eid); tok = e["entry_token"]
        s, p = self.call("/api/exam/paper", "POST", {"entry_token": tok}); self.assertNotIn('"answer"', json.dumps(p["questions"]))
        s, r = self.call(f"/api/exams/{eid}/submit", "POST", {"entry_token": tok, "answers": {"0": "A", "1": "text"}}); self.assertEqual(s, 200)
        self.assertNotIn("score", json.dumps(r))
        self.assertEqual(self.call(f"/api/exams/{eid}/submit", "POST", {"entry_token": tok, "answers": {"0": "A"}})[0], 409)
        self.assertEqual(self.enter(row, phone, eid)[0], 409)
        for path in ("/api/guest/written-status", "/api/guest/selection-status", "/api/guest/written-portal"):
            self.assertNotIn("mcq_score", json.dumps(self.call(path, "POST", {"code": row["app_id"], "mobile": phone})[1]), path)

    def test_two_tabs_share_one_attempt(self):
        t, row, phone = self.candidate("Twotabs"); row = self.to_exam(row); eid = self.live_exam()
        ids, threads = [], []
        for _ in range(6): threads.append(threading.Thread(target=lambda: ids.append(self.enter(row, phone, eid)[1]["attempt_id"])))
        [x.start() for x in threads]; [x.join() for x in threads]; self.assertEqual(len(ids), 6); self.assertEqual(len(set(ids)), 1)

    def test_late_answers_do_not_count_but_saved_ones_do(self):
        t, row, phone = self.candidate("Latecomer"); row = self.to_exam(row); eid = self.live_exam()
        tok = self.enter(row, phone, eid)[1]["entry_token"]
        self.assertTrue(self.call("/api/exam/save", "POST", {"entry_token": tok, "answers": {"0": "B"}})[1]["saved"])
        self.assertEqual(self.call("/api/exam/paper", "POST", {"entry_token": tok})[1]["answers"], {"0": "B"})  # survives a refresh
        self.sql("UPDATE attempts SET started=? WHERE application_id=?", time.time() - 40 * 60, row["id"])
        self.assertEqual(self.call("/api/exam/save", "POST", {"entry_token": tok, "answers": {"0": "A"}})[0], 409)
        s, r = self.call(f"/api/exams/{eid}/submit", "POST", {"entry_token": tok, "answers": {"0": "A"}}); self.assertTrue(r["auto_submitted"])
        self.assertEqual(self.sql("SELECT mcq_score FROM attempts WHERE application_id=?", row["id"])[0]["mcq_score"], 0)

    def test_monitor_closes_abandoned_papers(self):
        t, row, phone = self.candidate("Abandon"); row = self.to_exam(row); eid = self.live_exam()
        tok = self.enter(row, phone, eid)[1]["entry_token"]; self.call("/api/exam/save", "POST", {"entry_token": tok, "answers": {"0": "A"}})
        past = datetime.now() - timedelta(hours=2)
        self.sql("UPDATE exams SET starts_at=? WHERE id=?", past.isoformat(timespec="seconds"), eid); self.sql("UPDATE attempts SET started=? WHERE exam_id=?", past.timestamp(), eid)
        self.call("/api/staff/automation/jobs/exam-window-monitor/run", "POST", {}, self.tok("hr"))
        a = self.sql("SELECT * FROM attempts WHERE exam_id=?", eid)[0]; self.assertEqual((a["state"], a["mcq_score"]), ("auto-submitted", 10))

    def test_paper_locked_once_started(self):
        t, row, phone = self.candidate("Locker"); row = self.to_exam(row); eid = self.live_exam(); self.enter(row, phone, eid)
        self.assertEqual(self.call("/api/staff/crud/exams", "PUT", {"id": eid, "duration_min": 99}, self.tok("hr"))[0], 409)
        self.assertEqual(self.call("/api/staff/crud/exams", "PUT", {"id": eid, "questions": "[]"}, self.tok("hr"))[0], 400)

    def test_exam_questions_are_checked(self):
        for q in ([{"type": "mcq", "q": "x", "options": ["a", "b"], "answer": "c"}], [{"type": "written", "q": ""}], [{"type": "mcq", "q": "x", "options": ["a"], "answer": "a"}]):
            self.assertEqual(self.call("/api/exams", "POST", {"title": "t", "questions": q}, self.tok("hr"))[0], 400)

    def test_assigned_script_is_hidden_from_other_examiners(self):
        hr = self.tok("hr"); t, row, phone = self.candidate("Blind"); row = self.to_exam(row); eid = self.live_exam()
        e = self.enter(row, phone, eid)[1]; self.call(f"/api/exams/{eid}/submit", "POST", {"entry_token": e["entry_token"], "answers": {"1": "essay"}})
        other = self.call("/api/admin/examiners", "POST", {"name": "Second"}, hr)[1]; self.assertGreaterEqual(len(other["passcode"]), 8)
        self.assertEqual(self.call("/api/staff/examiners/assign", "POST", {"attempt_id": e["attempt_id"], "examiner_id": other["id"]}, hr)[0], 200)
        first = self.call("/api/examiner/login", "POST", {"code": "EXAMINER-001", "passcode": "Examiner@123"})[1]["token"]
        self.assertNotIn(e["attempt_id"], [q["attempt_id"] for q in self.call("/api/examiner/queue", token=first)[1]])
        self.assertEqual(self.call(f"/api/examiner/attempts/{e['attempt_id']}/mark", "POST", {"marks": 5}, first)[0], 403)
        second = self.call("/api/examiner/login", "POST", {"code": other["code"], "passcode": other["passcode"]})[1]["token"]
        queue = self.call("/api/examiner/queue", token=second)[1]; self.assertIn(e["attempt_id"], [q["attempt_id"] for q in queue]); self.assertNotIn("Blind", json.dumps(queue))
        self.assertEqual(self.call(f"/api/examiner/attempts/{e['attempt_id']}/mark", "POST", {"marks": 10}, second)[0], 200)
        merit = next(m for m in self.call("/api/staff/merit", token=hr)[1]["merit_list"] if m["application_id"] == row["id"]); self.assertEqual(merit["written"], 50.0)


class HiringTests(Live):
    def test_whole_journey_apply_to_payroll(self):
        hr = self.tok("hr"); t, row, phone = self.candidate("Journey", job=1, skills="Bangla English communication BBA HRM")
        apps = self.call("/api/staff/jobs/1/applicants", token=hr)[1]["applicants"]; self.assertGreater(next(a for a in apps if a["id"] == row["id"])["match"]["score"], 30)
        self.assertEqual(self.call("/api/staff/applicants/shortlist", "POST", {"ids": [row["id"]]}, hr)[1]["shortlisted"], 1)
        row = self.to_exam(row); eid = self.live_exam(); e = self.enter(row, phone, eid)[1]
        self.assertEqual(self.call(f"/api/exams/{eid}/submit", "POST", {"entry_token": e["entry_token"], "answers": {"0": "A", "1": "x"}})[0], 200)
        who = {"code": row["app_id"], "mobile": phone}
        self.assertEqual(self.call("/api/joining/offer-decision", "POST", {**who, "decision": "accept"})[0], 409)  # nothing to accept yet
        self.assertEqual(self.call("/api/admin/interviews", "POST", {"application_id": row["id"], "at": "2027-01-05 11:00"}, hr)[0], 200)
        self.assertEqual(self.call("/api/admin/offers", "POST", {"application_id": row["id"], "salary": 40000, "joining": date.today().isoformat()}, hr)[0], 200)
        self.assertEqual(self.call("/api/joining/offer-decision", "POST", {**who, "decision": "accept"})[0], 200)
        self.assertEqual(self.sql("SELECT status FROM applications WHERE id=?", row["id"])[0]["status"], "Hired")
        steps = [h["to_status"] for h in self.call(f"/api/staff/applicants/{row['id']}/history", token=hr)[1]]
        self.assertEqual(steps, ["Applied", "Shortlisted", "Exam", "Interview", "Offer", "Hired"])
        self.assertEqual(self.call("/api/admin/offers", "POST", {"application_id": row["id"], "salary": 1}, hr)[0], 409)

    def test_rules_corrections_and_duplicates(self):
        hr = self.tok("hr"); t, row, _ = self.candidate("Stepper"); move = lambda **k: self.call("/api/staff/pipeline/move", "POST", {"application_id": row["id"], **k}, hr)
        self.assertEqual(move(stage="Interview")[0], 200); self.assertEqual(move(stage="Applied")[0], 409)
        self.assertEqual(move(stage="Applied", correction=True)[0], 400); self.assertEqual(move(stage="Applied", correction=True, reason="Moved by mistake")[0], 200)
        self.assertEqual(self.call("/api/staff/crud/applications", "PUT", {"id": row["id"], "status": "Nonsense"}, hr)[0], 400)

    def test_auto_shortlist_gives_reasons_and_never_moves_back(self):
        hr = self.tok("hr"); t, row, _ = self.candidate("Autopick", job=4); self.call("/api/staff/pipeline/move", "POST", {"application_id": row["id"], "stage": "Interview"}, hr)
        s, d = self.call("/api/staff/jobs/4/auto-shortlist", "POST", {"apply": True}, hr); self.assertEqual(self.sql("SELECT status FROM applications WHERE id=?", row["id"])[0]["status"], "Interview")
        self.assertTrue(all(x["reason"] for x in d["preview"]))

    def test_concurrent_applications_get_unique_ids(self):
        toks = [self.call("/api/auth/register", "POST", {"name": f"C{n}", "email": f"c{n}@example.com", "password": "Test@12345"})[1]["token"] for n in range(8)]
        out = []; th = [threading.Thread(target=lambda t=t: out.append(self.call("/api/apply", "POST", {"job_id": 2, "cv": {}}, t))) for t in toks]
        [x.start() for x in th]; [x.join() for x in th]
        self.assertTrue(all(s == 200 for s, _ in out), out); self.assertEqual(len({d["app_id"] for _, d in out}), 8)

    def test_deleted_job_disappears_and_history_stays(self):
        hr = self.tok("hr"); jid = self.call("/api/jobs", "POST", {"title": "Gone", "status": "Published"}, hr)[1]["id"]
        self.call(f"/api/jobs/{jid}", "DELETE", {}, hr); self.assertEqual(self.call(f"/api/jobs/{jid}")[0], 404)
        self.assertNotIn("Gone", [j["title"] for j in self.call("/api/jobs")[1]])
        self.assertTrue(any(x["table"] == "jobs" and x["title"] == "Gone" for x in self.call("/api/staff/trash", token=hr)[1]["trash"]))


class PayrollMath(unittest.TestCase):
    EMP = {"basic": 30000, "allowances": 10000, "joined": "2020-01-01"}

    def pay(self, month="2026-12", s=None, **k): return app.compute_pay({**self.EMP, **k.pop("emp", {})}, month, s or {}, **k)
    def line(self, p, code): return next((x.amount for x in p.lines if x.code == code), None)

    def test_defaults_only_warn(self):
        p = self.pay(absent_days=2, overtime_min=120); self.assertEqual(p.net, 40000); self.assertEqual(len(p.warnings), 2)
    def test_absence_overtime_when_on(self):
        p = self.pay(s={"payroll_deduct_absence": "1", "payroll_overtime": "1"}, absent_days=2, overtime_min=120)
        self.assertEqual(self.line(p, "absence"), -2000); self.assertEqual(self.line(p, "overtime"), round(30000 / 208 * 2 * 2, 2))
    def test_joining_month_is_prorated(self):
        p = self.pay(emp={"joined": "2026-12-17"}); self.assertEqual(p.basic, round(30000 * 15 / 31, 2)); self.assertFalse(self.pay("2026-11", emp={"joined": "2026-12-17"}).eligible)
    def test_festival_needs_a_year_and_is_capped(self):
        s = {"payroll_festival_months": "2027-03", "payroll_festival_percent": "100"}
        self.assertEqual(self.line(self.pay("2027-03", s), "festival"), 30000); self.assertIsNone(self.line(self.pay("2027-03", s, emp={"joined": "2026-09-01"}), "festival"))
    def test_tax_slabs_finance_act_2026(self):
        t = app.tax_table_for("2026-12"); self.assertEqual(app.tax_year("2025-07"), "2026-27"); self.assertEqual(app.tax_year("2026-06"), "2026-27"); self.assertEqual(app.tax_year("2026-12"), "2027-28")
        self.assertEqual(app.income_tax(400000, t), 0); self.assertEqual(app.income_tax(410000, t), 5000)  # minimum tax
        self.assertEqual(app.income_tax(1200000, t), 300000 * .10 + 400000 * .15 + 100000 * .20)
        self.assertEqual(app.income_tax(450000, t, "women_or_65plus"), 0)
    def test_loan_ends_exactly(self):
        paid = 0
        for _ in range(12):
            x = app.loan_installment(10000, 3, paid); paid = round(paid + x, 2)
            if not x: break
        self.assertEqual(paid, 10000); self.assertEqual(app.loan_installment(10000, 3, 10000), 0)
    def test_wage_deadline_skips_friday_and_holidays(self):
        self.assertEqual(app.wage_deadline("2026-11"), "2026-12-08"); self.assertEqual(app.wage_deadline("2026-11", holidays={"2026-12-02"}), "2026-12-09")
    def test_disbursement_never_guesses(self):
        base = {"employee_id": 1, "name": "A", "net": 100}
        ready, missing = app.disbursement_rows([{**base, "bank_name": "B", "bank_account": "001", "bank_routing": "123456789"}, {**base, "wallet_provider": "bKash", "wallet_number": "+8801711111111"},
                                                base, {**base, "net": -5}, {**base, "bank_name": "B", "bank_account": "1", "bank_routing": "12"}])
        self.assertEqual([r["account"] for r in ready], ["001", "01711111111"]); self.assertEqual(len(missing), 3)


class PayrollApi(Live):
    def test_run_loan_lock_and_export(self):
        fin, hr = self.tok("finance"), self.tok("hr")
        s, loan = self.call("/api/staff/hrms", "POST", {"kind": "loan", "title": "Advance", "employee_id": 2, "status": "Approved", "data": {"amount": 1000, "months": 2}}, hr)
        self.assertEqual(loan["status"], "Pending")  # a loan can never be created already approved
        self.assertEqual(self.call(f"/api/staff/hrms/{loan['id']}/approve", "POST", {}, fin)[0], 200)
        net = {}
        for m in ("2026-12", "2026-12", "2027-01", "2027-02"):  # running a month twice must not take two instalments
            s, r = self.call("/api/staff/payroll/run", "POST", {"month": m}, fin); self.assertEqual(s, 200, r)
            net[m] = next(i for i in self.call(f"/api/staff/payroll?month={m}", token=fin)[1]["items"] if i["employee_id"] == 2)
        self.assertEqual([net[m]["net"] for m in ("2026-12", "2027-01", "2027-02")], [76500, 76500, 77000])
        self.assertEqual(self.call(f"/api/staff/payroll/items/{net['2026-12']['id']}/pay", "POST", {}, fin)[0], 200)
        self.call("/api/staff/employees/2", "PUT", {"basic": 99999, "bank_name": "Example Bank", "bank_account": "=0123"}, hr)
        self.call("/api/staff/payroll/run", "POST", {"month": "2026-12"}, fin)
        again = next(i for i in self.call("/api/staff/payroll?month=2026-12", token=fin)[1]["items"] if i["employee_id"] == 2); self.assertEqual((again["net"], again["status"]), (76500, "Paid"))
        d = self.call("/api/staff/payroll/disbursement?month=2027-02", token=fin)[1]; self.assertEqual(len(d["ready"]), 1); self.assertEqual(len(d["missing"]), 2)
        self.assertIn("'=0123", self.call("/api/staff/payroll/disbursement?month=2027-02&format=csv", token=fin)[1])
        slip = self.call(f"/api/staff/payroll/items/{again['id']}/payslip", token=fin)[1]; self.assertIn("Loan instalment", slip)
        self.assertEqual(self.call(f"/api/staff/payroll/items/{again['id']}/payslip", token=self.tok("employee"))[0], 403)
        self.assertEqual(self.call("/api/staff/payroll/run", "POST", {"month": "2026-13"}, fin)[0], 400)

    def test_self_approval_is_blocked(self):
        t = self.tok("employee"); s, d = self.call("/api/staff/hrms", "POST", {"kind": "expense", "title": "Taxi", "status": "Approved", "data": {"amount": 500}}, t); self.assertEqual(d["status"], "Pending")
        self.assertEqual(self.call(f"/api/staff/hrms/{d['id']}/approve", "POST", {}, t)[0], 403)
        self.assertEqual(self.call("/api/staff/hrms", "POST", {"kind": "promotion", "title": "Me"}, t)[0], 403)
        self.assertEqual(self.call("/api/staff/crud/hr_records", "PUT", {"id": d["id"], "status": "Approved"}, self.tok("hr"))[0], 409)
        self.assertEqual(self.call(f"/api/staff/hrms/{d['id']}/approve", "POST", {}, self.tok("finance"))[0], 200)
        self.assertEqual(self.call(f"/api/staff/hrms/{d['id']}/approve", "POST", {}, self.tok("finance"))[0], 409)


class AttendanceTests(Live):
    def run_job(self, name, actor, now):
        class Fixed(datetime):
            @classmethod
            def now(cls, tz=None): return cls.fromisoformat(now)
        class Day(date):
            @classmethod
            def today(cls): return cls.fromisoformat(now[:10])
        c = storage.db()
        try:
            with mock.patch("tnhr.services.datetime", Fixed), mock.patch("tnhr.services.date", Day): return Services().run_automation_job(c, name, actor)
        finally: c.close()

    def test_absent_job_waits_and_skips_holidays(self):
        self.assertIn("waiting", self.run_job("auto-absent", "scheduler", "2027-02-02 08:00:00"))
        self.sql("INSERT INTO hr_records(kind,title,data) VALUES('holiday','Test day','{\"date\":\"2027-02-03\"}')")
        self.run_job("auto-absent", "scheduler", "2027-02-03 12:00:00"); self.assertEqual(self.sql("SELECT * FROM attendance WHERE day='2027-02-03'"), [])
        self.run_job("auto-absent", "scheduler", "2027-02-02 12:00:00"); self.assertEqual(len(self.sql("SELECT * FROM attendance WHERE day='2027-02-02' AND status='Absent'")), 3)
        self.run_job("auto-absent", "scheduler", "2027-02-05 12:00:00"); self.assertEqual(self.sql("SELECT * FROM attendance WHERE day='2027-02-05'"), [])  # Friday

    def test_approved_leave_clears_automatic_absence(self):
        self.sql("INSERT INTO attendance(employee_id,day,status,source) VALUES(1,'2027-04-05','Absent','auto')"); hr = self.tok("hr")
        lid = self.call("/api/staff/leaves", "POST", {"employee_id": 1, "kind": "Sick", "start": "2027-04-05", "end": "2027-04-05"}, hr)[1]["id"]
        self.call(f"/api/staff/leaves/{lid}/approve", "POST", {}, hr); self.assertEqual(self.sql("SELECT * FROM attendance WHERE day='2027-04-05'"), [])
        self.assertEqual(self.call(f"/api/staff/leaves/{lid}/reject", "POST", {}, hr)[0], 409)

    def test_auto_checkout_makes_no_overtime(self):
        self.sql("INSERT INTO attendance(employee_id,day,check_in,status,source) VALUES(2,'2027-02-01','09:00:00','Present','qr')")
        self.run_job("auto-checkout", "scheduler", "2027-02-01 18:30:00"); self.assertIsNone(self.sql("SELECT * FROM attendance WHERE day='2027-02-01'")[0]["check_out"])
        self.run_job("auto-checkout", "scheduler", "2027-02-01 19:30:00"); r = self.sql("SELECT * FROM attendance WHERE day='2027-02-01'")[0]
        self.assertEqual((r["check_out"], r["overtime_min"]), ("18:00:00", 0)); self.assertIn("auto-checkout", r["flags"])

    def test_accrual_once_a_month(self):
        for _ in range(3): self.run_job("leave-accrual", "x", "2027-05-01 01:00:00")
        self.assertEqual(self.sql("SELECT v FROM settings WHERE k='leave_accrual_extra'")[0]["v"], "1")

    def test_night_shift(self):
        f = app.attendance_flags("22:05", "06:30", "22:00", "06:00"); self.assertEqual((f["late_min"], f["overtime_min"], f["worked_min"]), (0, 30, 505))

    def test_leave_overlap_and_balance(self):
        t = self.tok("employee"); ask = lambda a, b, k="Casual": self.call("/api/staff/leaves", "POST", {"kind": k, "start": a, "end": b}, t)
        self.assertEqual(ask("2027-06-01", "2027-06-04")[0], 200); self.assertEqual(ask("2027-06-04", "2027-06-05")[0], 409)
        s, d = ask("2027-07-01", "2027-07-09"); self.assertEqual(s, 409); self.assertIn("6 Casual", d["error"])
        self.assertEqual(ask("2027-07-09", "2027-07-01")[0], 400); self.assertEqual(ask("2027-07-01", "2027-07-09", "Unpaid")[0], 200)

    def test_geo_clock(self):
        t = self.tok("employee"); self.assertEqual(self.call("/api/staff/me/clock", "POST", {}, t)[0], 403)
        self.assertEqual(self.call("/api/staff/me/clock", "POST", {"lat": 24, "lng": 91}, t)[0], 403)
        s, d = self.call("/api/staff/me/clock", "POST", {"lat": 23.8103, "lng": 90.4125}, t); self.assertEqual((s, d["action"]), (200, "in"))
        self.assertEqual(self.call("/api/staff/me/clock", "POST", {"lat": 23.8103, "lng": 90.4125}, t)[0], 409)  # double tap

    def test_device_push(self):
        log = b"7\t2027-02-10 09:01:00\t0\t1\n7\t2027-02-10 18:20:00\t1\t1\n99\t2027-02-10 09:00:00\t0\t1\nnonsense\n"; hr = self.tok("hr")
        push = lambda: self.call("/iclock/cdata?SN=TEST12345&table=ATTLOG", "POST", log)
        self.assertEqual(push()[0], 403)
        dev = self.call("/api/staff/devices", token=hr)[1]["devices"][0]; self.assertEqual(dev["status"], "Pending")
        self.call(f"/api/staff/devices/{dev['id']}/approve", "POST", {}, hr); self.call("/api/staff/employees/2", "PUT", {"device_pin": "7"}, hr)
        self.assertIn("ATTLOGStamp", self.call("/iclock/cdata?SN=TEST12345&options=all")[1])
        self.assertEqual(push()[1], "OK: 3"); self.assertEqual(push()[1], "OK: 3")  # resend is harmless
        r = self.sql("SELECT * FROM attendance WHERE employee_id=2 AND day='2027-02-10'"); self.assertEqual(len(r), 1); self.assertEqual((r[0]["check_in"], r[0]["check_out"]), ("09:01:00", "18:20:00"))
        self.assertEqual(self.sql("SELECT COUNT(*) n FROM punches")[0]["n"], 3); self.assertEqual(self.call("/api/staff/devices", token=hr)[1]["unmatched_pins"][0]["pin"], "99")

    def test_correction_overwrites_and_needs_reason(self):
        t, hr = self.tok("employee"), self.tok("hr"); self.assertEqual(self.call("/api/staff/attendance/corrections", "POST", {"day": "2026-12-01"}, t)[0], 400)
        self.sql("INSERT INTO attendance(employee_id,day,status,source) VALUES(1,'2026-12-01','Absent','auto')")
        cid = self.call("/api/staff/attendance/corrections", "POST", {"day": "2026-12-01", "requested_in": "09:00", "requested_out": "18:00", "reason": "Forgot"}, t)[1]["id"]
        self.call(f"/api/staff/attendance/corrections/{cid}/approve", "POST", {}, hr); r = self.sql("SELECT * FROM attendance WHERE day='2026-12-01'")[0]
        self.assertEqual((r["status"], r["check_in"]), ("Present", "09:00")); self.assertEqual(self.call(f"/api/staff/attendance/corrections/{cid}/approve", "POST", {}, hr)[0], 409)


class IntegrationTests(Live):
    def test_api_keys_are_scoped_and_read_only(self):
        t = self.tok("admin"); k = self.call("/api/staff/api-keys", "POST", {"name": "BI", "scopes": ["employees"]}, t)[1]; h = {"X-API-Key": k["api_key"]}
        s, d = self.call("/api/v1/employees?limit=2", headers=h); self.assertEqual((s, len(d["data"]), d["total"]), (200, 2, 3)); self.assertNotIn("basic", d["data"][0])
        self.assertEqual(self.call("/api/v1/leaves", headers=h)[0], 403); self.assertEqual(self.call("/api/v1/employees", "POST", {}, headers=h)[0], 405); self.assertEqual(self.call("/api/v1/employees")[0], 401)
        self.call("/api/staff/api-keys", "DELETE", {"id": k["id"]}, t); self.assertEqual(self.call("/api/v1/employees", headers=h)[0], 401)
        self.assertNotIn("secret_hash", json.dumps(self.call("/api/staff/crud/hr_records", token=t)[1]))

    def test_webhook_blocks_private_addresses(self):
        for url in ("http://example.com", "https://127.0.0.1/x", "https://169.254.169.254/latest", "https://localhost", "ftp://x", "https://u:p@example.com"):
            self.assertIsNotNone(integrations.check_webhook_url(url), url)

    def test_webhook_is_signed_and_delivered(self):
        got = []
        class Sink(http.server.BaseHTTPRequestHandler):
            def do_POST(self): got.append((self.headers, self.rfile.read(int(self.headers["Content-Length"])))); self.send_response(204); self.end_headers()
            def log_message(self, *a): pass
        sink = ThreadingHTTPServer(("127.0.0.1", 0), Sink); threading.Thread(target=sink.serve_forever, daemon=True).start()
        with mock.patch.dict(os.environ, {"TNHR_WEBHOOK_ALLOW_PRIVATE": "1"}):
            k = self.call("/api/staff/webhooks", "POST", {"name": "x", "url": f"http://127.0.0.1:{sink.server_address[1]}/", "events": ["application.created"]}, self.tok("admin"))[1]
            self.candidate("Hooked")
            for _ in range(60):
                if got and self.sql("SELECT id FROM outbox WHERE channel='webhook' AND status='Sent'"): break
                time.sleep(0.05)
        sink.shutdown(); headers, body = got[0]; self.assertEqual(len(got), 1)
        self.assertEqual(headers["X-TNHR-Signature"], "sha256=" + hmac.new(k["signing_secret"].encode(), body, hashlib.sha256).hexdigest())
        self.assertEqual(json.loads(body)["event"], "application.created")

    def test_outbox_never_claims_unsent_mail(self):
        self.sql("INSERT INTO outbox(channel,recipient,subject,body) VALUES('email','a@example.com','s','b')")
        d = self.call("/api/staff/automation/outbox/send", "POST", {}, self.tok("hr"))[1]; self.assertTrue(d["dry_run"]); self.assertEqual(d["sent"], 0)
        with mock.patch.dict(os.environ, {"TNHR_SMTP_HOST": "x"}), mock.patch("tnhr.integrations.smtplib.SMTP", side_effect=OSError("down")): self.assertEqual(integrations.deliver_outbox()["sent"], 0)
        self.assertFalse(self.sql("SELECT id FROM outbox WHERE status='Sent' AND channel='email'")); self.assertIn("down", self.sql("SELECT last_error FROM outbox WHERE recipient='a@example.com'")[0]["last_error"])

    def test_repeating_jobs_do_not_repeat_mail(self):
        self.sql("INSERT INTO hr_records(kind,title,data) VALUES('document','Passport',?)", json.dumps({"expiry": (date.today() + timedelta(days=5)).isoformat()}))
        for _ in range(3):
            for j in ("document-expiry-alerts", "payroll-reminder", "probation-alerts"): self.call(f"/api/staff/automation/jobs/{j}/run", "POST", {}, self.tok("hr"))
        subjects = [r["subject"] for r in self.sql("SELECT subject FROM outbox WHERE channel='email'")]; self.assertEqual(len([s for s in subjects if "Document" in s]), 1); self.assertEqual(subjects.count("Payroll reminder"), 1)


class WorkspaceTests(Live):
    def test_home_calendar_notifications_analytics(self):
        emp, hr = self.tok("employee"), self.tok("hr"); h = self.call("/api/staff/home", token=emp)[1]
        self.assertEqual(h["employee"]["name"], "Demo Employee One"); self.assertEqual(len(h["leave_balances"]), 3); self.assertTrue(h["checklist"])
        lid = self.call("/api/staff/leaves", "POST", {"kind": "Casual", "start": "2027-01-04", "end": "2027-01-05"}, emp)[1]["id"]
        self.assertTrue(any(a["id"] == lid for a in self.call("/api/staff/approvals", token=self.tok("head"))[1]["pending"]))
        self.assertEqual(self.call(f"/api/staff/leaves/{lid}/approve", "POST", {}, self.tok("head"))[0], 200)
        n = self.call("/api/staff/notifications", token=emp)[1]; self.assertTrue(any(i["type"] == "leave" and i["unread"] for i in n["items"]))
        self.assertEqual(self.call("/api/staff/notifications", "POST", {}, emp)[1]["unread"], 0)
        ev = self.call("/api/staff/calendar?month=2027-01", token=emp)[1]["events"]; self.assertEqual({e["type"] for e in ev}, {"leave", "holiday"})
        self.assertIn("deadline", {e["type"] for e in self.call("/api/staff/calendar?month=2027-01", token=hr)[1]["events"]})
        a = self.call("/api/staff/analytics", token=hr)[1]; self.assertTrue(all(m["lineage"] for m in a["metrics"])); self.assertEqual(self.call("/api/staff/analytics", token=emp)[0], 403)
        self.assertEqual({m["key"] for m in self.call("/api/staff/analytics", token=self.tok("finance"))[1]["metrics"]}, {"payroll"})
        self.assertEqual(self.call("/api/staff/calendar?month=bad", token=emp)[0], 400)

    def test_bulk_delete_can_be_undone(self):
        hr = self.tok("hr"); act = lambda a: self.call("/api/staff/crud/notices", "POST", {"bulk": True, "ids": [1], "action": a}, hr)
        act("delete"); self.assertEqual(self.sql("SELECT deleted_at IS NULL v FROM notices WHERE id=1")[0]["v"], 0); act("restore"); self.assertEqual(self.sql("SELECT deleted_at IS NULL v FROM notices WHERE id=1")[0]["v"], 1)
        self.assertEqual(act("explode")[0], 400)

    def test_assistant_words(self):
        ask = lambda q: self.call("/api/staff/ai/chat", "POST", {"message": q}, self.tok("hr"))[1]
        self.assertEqual(ask("can you translate this")["intent"], "help"); d = ask("publish notice: Office closes at 3 PM"); self.assertEqual(d["action"]["text"], "Office closes at 3 PM")
        self.assertFalse(ask("approve leave")["needs_confirmation"]); self.assertEqual(ask("অনুপস্থিত কে")["intent"], "absent")

    def test_hired_candidate_becomes_an_employee_once(self):
        hr = self.tok("hr"); add = lambda oid: self.call("/api/staff/employees", "POST", {"name": "Demo Candidate", "email": "new.joiner@example.com", "basic": 30000, "onboarding_id": oid}, hr)  # noqa: E731
        self.sql("INSERT INTO onboardings(application_id,token,form) VALUES(1,'TN-ONB-TEST01',?)", json.dumps({"bank_name": "Test Bank", "bank_account": "123456789", "emergency_name": "Kin", "emergency_phone": "01711111111"}))
        oid = self.sql("SELECT id FROM onboardings WHERE token='TN-ONB-TEST01'")[0]["id"]; before = self.sql("SELECT status v FROM applications WHERE id=1")[0]["v"]
        self.assertEqual(add(oid)[0], 409)  # no accepted offer yet
        self.sql("UPDATE applications SET status='Hired' WHERE id=1"); s, d = add(oid); self.assertEqual(s, 200)
        e = self.sql("SELECT * FROM employees WHERE id=?", d["id"])[0]; self.assertEqual((e["bank_name"], e["bank_account"], e["emergency"]), ("Test Bank", "123456789", "Kin 01711111111"))
        self.assertEqual(add(oid)[0], 409); self.assertFalse(self.call("/api/staff/onboarding", token=hr)[1][0]["can_create_employee"])
        self.sql("DELETE FROM employees WHERE id=?", d["id"]); self.sql("DELETE FROM onboardings WHERE id=?", oid); self.sql("UPDATE applications SET status=? WHERE id=1", before)

    def test_admit_card_is_the_a4_card_with_the_exam_details(self):
        s, h = self.call("/api/guest/admit-card-print", "POST", {"code": "TN-2026-0001", "mobile": "01700000000", "stage": "MCQ"}); self.assertEqual(s, 200)
        for x in ("data-qr=", "Exam Roll ID", "60 min", "letterhead", "Demo workspace. Sample data"): self.assertIn(x, h)
        self.assertTrue(self.call("/api/health")[1]["sandbox"])
        self.sql("UPDATE users SET status='Inactive' WHERE email IN ('candidate@example.com','employee@truenorthdigital.tech')")
        try:
            self.assertFalse(self.call("/api/health")[1]["sandbox"])
            self.assertNotIn("Demo workspace", self.call("/api/guest/admit-card-print", "POST", {"code": "TN-2026-0001", "mobile": "01700000000", "stage": "MCQ"})[1])
        finally: self.sql("UPDATE users SET status='Active' WHERE email IN ('candidate@example.com','employee@truenorthdigital.tech')")

    def test_employee_opens_only_their_own_id_card(self):
        me = self.sql("SELECT id FROM employees WHERE lower(email)='employee@truenorthdigital.tech' OR user_id=(SELECT id FROM users WHERE email='employee@truenorthdigital.tech')")[0]["id"]
        other = self.sql("SELECT id FROM employees WHERE id<>? LIMIT 1", me)[0]["id"]; tok = self.tok("employee")
        self.assertEqual(self.call(f"/api/staff/employees/{me}/id-card", token=tok)[0], 200); self.assertEqual(self.call(f"/api/staff/employees/{other}/id-card", token=tok)[0], 403)
        self.assertEqual(self.call(f"/api/staff/employees/{me}", token=tok)[0], 403)

    def test_roster_rows_carry_the_employee_id(self):
        r = self.call("/api/staff/attendance", token=self.tok("hr"))[1]; people = r.get("roster") or r.get("employees")
        self.assertTrue(people); self.assertTrue(all(p["employee_id"] for p in people))

    def test_results_can_be_published_and_hidden_again(self):
        for want in (True, False):
            self.assertEqual(self.call("/api/staff/exams/1/publish-results", "POST", {"published": want}, self.tok("hr"))[1]["results_published"], want)
            self.assertEqual(bool(self.sql("SELECT results_published v FROM exams WHERE id=1")[0]["v"]), want)

    def test_examiner_total_from_the_browser_is_ignored(self):
        s, d = self.call("/api/staff/examiner-payments/approve", "POST", {"code": "EXAMINER-001", "copies": 999, "total": 999999, "month": "2027-01"}, self.tok("hradmin"))
        self.assertEqual(s, 200); self.assertEqual(d["settlement"]["copies"], 0); self.assertEqual(d["settlement"]["total"], 0)
        self.assertEqual(self.call("/api/staff/examiner-payments/approve", "POST", {"code": "NOBODY"}, self.tok("hradmin"))[0], 404)


class UpgradeTests(unittest.TestCase):
    def test_old_database_is_migrated_without_losing_rows(self):
        old = storage.DB_PATH; storage.DB_PATH = Path(tempfile.mkdtemp()) / "old.sqlite3"
        try:
            c = sqlite3.connect(storage.DB_PATH)
            for t in ("users", "employees", "applications", "leaves", "payroll_items", "outbox"): c.execute(f"CREATE TABLE {t} ({storage.TABLES[t]})")
            c.execute("INSERT INTO users(name,email,pw,role) VALUES('Old','old@example.com','x','HR')"); c.execute("INSERT INTO employees(name,email,basic) VALUES('Kept','k@example.com',5)"); c.commit(); c.close()
            app.init_db(); app.init_db(); c = storage.db()
            self.assertEqual(c.execute("SELECT name,bank_account FROM employees").fetchall()[0][0], "Kept"); self.assertEqual(c.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1); c.close()
        finally: storage.DB_PATH = old


if __name__ == "__main__":
    unittest.main()
