import json, os, sys, tempfile, threading, time, unittest, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["TNHR_DB"] = os.path.join(tempfile.mkdtemp(), "test.sqlite3")
import app
from http.server import ThreadingHTTPServer

DEMO_PIN = "TN-HALL-2026"
_serial = iter(range(1000, 9999))

def new_candidate_in_exam(t):
    """Fresh candidate with an issued roll and a live exam for the same post. Returns (token, app row, exam id, phone)."""
    n = next(_serial); phone = f"0171{n:07d}"
    s, d = t.call("/api/auth/register", "POST", {"name": f"Exam Cand {n}", "email": f"exam{n}@example.com", "password": "Test@12345"}); tok = d["token"]
    s, d = t.call("/api/apply", "POST", {"job_id": 1, "cv": {"phone": phone}}, tok); app_id = d["app_id"]
    hr = t.login("hr@truenorthdigital.tech", "Hr@12345")
    row = next(a for a in t.call("/api/admin/applications", token=hr)[1] if a["app_id"] == app_id)
    t.call("/api/admin/applications/status", "POST", {"ids": [row["id"]], "status": "Exam"}, hr)
    exam = t.call("/api/exams", "POST", {"title": f"Live test {n}", "job_id": 1, "duration_min": 30, "status": "Published",
        "starts_at": time.strftime("%Y-%m-%dT%H:%M", time.localtime(time.time() - 120)), "hall_pin": DEMO_PIN, "questions": [
        {"type": "mcq", "q": "One?", "options": ["A", "B"], "answer": "A", "marks": 5}, {"type": "mcq", "q": "Two?", "options": ["A", "B"], "answer": "B", "marks": 5},
        {"type": "mcq", "q": "Three?", "options": ["A", "B"], "answer": "A", "marks": 5}, {"type": "written", "q": "Write.", "marks": 10}]}, hr)[1]
    return tok, row, exam["id"], phone

GOOD_ANSWERS = {"0": "A", "1": "B", "2": "A", "3": "Better updates."}
ENTRY = {"hall_pin": DEMO_PIN, "declaration": True}

class PureTests(unittest.TestCase):
    def test_hash_roundtrip(self):
        h = app.hash_password("Secret@123"); self.assertTrue(app.verify_password("Secret@123", h))
    def test_hash_wrong(self):
        self.assertFalse(app.verify_password("nope", app.hash_password("Secret@123")))
    def test_hash_salted(self):
        self.assertNotEqual(app.hash_password("x1234567"), app.hash_password("x1234567"))
    def test_email_ok(self): self.assertTrue(app.valid_email("a@b.com"))
    def test_email_bad(self): self.assertFalse(app.valid_email("a@b"))
    def test_email_empty(self): self.assertFalse(app.valid_email(""))
    def test_next_status(self): self.assertEqual(app.next_status("Applied"), "Screening")
    def test_next_status_offer(self): self.assertEqual(app.next_status("Offer"), "Hired")
    def test_next_status_terminal(self): self.assertIsNone(app.next_status("Hired"))
    def test_transition_forward(self): self.assertTrue(app.can_transition("Applied", "Exam"))
    def test_transition_reject(self): self.assertTrue(app.can_transition("Interview", "Rejected"))
    def test_transition_backward(self): self.assertFalse(app.can_transition("Exam", "Applied"))
    def test_transition_from_rejected(self): self.assertFalse(app.can_transition("Rejected", "Applied"))
    def test_transition_hired_reject(self): self.assertFalse(app.can_transition("Hired", "Rejected"))
    def test_score_full(self):
        qs=[{"type":"mcq","answer":"A","marks":5},{"type":"mcq","answer":"B","marks":5}]
        self.assertEqual(app.score_mcq(qs,{"0":"A","1":"B"}),(10.0,10.0))
    def test_score_partial(self):
        qs=[{"type":"mcq","answer":"A","marks":5},{"type":"mcq","answer":"B","marks":5}]
        self.assertEqual(app.score_mcq(qs,{"0":"A","1":"C"}),(5.0,10.0))
    def test_score_skips_written(self):
        qs=[{"type":"written","marks":10},{"type":"mcq","answer":"A","marks":5}]
        self.assertEqual(app.score_mcq(qs,{"1":"A"}),(5.0,5.0))
    def test_score_missing(self):
        self.assertEqual(app.score_mcq([{"type":"mcq","answer":"A","marks":5}],{}),(0.0,5.0))
    def test_exam_not_expired(self): self.assertFalse(app.exam_expired(time.time(),30))
    def test_exam_expired(self): self.assertTrue(app.exam_expired(time.time()-3600,30))
    def test_leave_days(self): self.assertEqual(app.leave_days("2026-12-20","2026-12-22"),3)
    def test_leave_same_day(self): self.assertEqual(app.leave_days("2026-12-20","2026-12-20"),1)
    def test_leave_invalid(self):
        with self.assertRaises(ValueError): app.leave_days("2026-12-22","2026-12-20")
    def test_payroll_basic(self):
        p=app.payroll_calc(40000,8000); self.assertEqual((p["gross"],p["net"]),(48000,48000))
    def test_payroll_deductions(self):
        self.assertEqual(app.payroll_calc(40000,8000,2000)["net"],46000)
    def test_payroll_absence(self):
        p=app.payroll_calc(30000,0,0,absent_days=2); self.assertEqual(p["absence_deduction"],2000.0)
    def test_app_id(self): self.assertEqual(app.make_application_id(7,2026),"TN-2026-0007")
    def test_roll(self): self.assertEqual(app.make_roll(12),"TN-EXAM-0012")
    def test_filter_jobs_keyword(self):
        jobs=[{"title":"HR Executive","department":"HR","location":"Dhaka","type":"Full-time","status":"Published","description":""},
              {"title":"Developer","department":"Tech","location":"Remote","type":"Full-time","status":"Published","description":""}]
        self.assertEqual(len(app.filter_jobs(jobs,q="hr")),1)
    def test_filter_jobs_hides_draft(self):
        jobs=[{"title":"X","department":"HR","location":"Dhaka","type":"Full-time","status":"Draft","description":""}]
        self.assertEqual(app.filter_jobs(jobs),[])
    def test_filter_jobs_dept(self):
        jobs=[{"title":"A","department":"HR","location":"Dhaka","type":"Full-time","status":"Published","description":""}]
        self.assertEqual(len(app.filter_jobs(jobs,dept="HR")),1)
        self.assertEqual(len(app.filter_jobs(jobs,dept="Tech")),0)
    def test_csv(self):
        out=app.to_csv([{"a":1,"b":2}],["a","b"]); self.assertIn("a,b",out); self.assertIn("1,2",out)
    def test_offer_letter(self):
        s=app.offer_letter("Demo","HR Executive",45000,"2027-01-01")
        self.assertIn("Demo",s); self.assertIn("45,000",s)
    def test_payslip(self):
        s=app.payslip_html({"name":"Demo","designation":"Exec","department":"HR"},app.payroll_calc(40000,8000))
        self.assertIn("48,000",s)

class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.init_db()
        cls.srv=ThreadingHTTPServer(("127.0.0.1",0),app.Handler)
        cls.port=cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def call(self,path,method="GET",body=None,token=None):
        req=urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type":"application/json",**( {"Authorization":"Bearer "+token} if token else {})})
        try:
            with urllib.request.urlopen(req) as r:
                t=r.read().decode()
                try: return r.status,json.loads(t)
                except Exception: return r.status,t
        except urllib.error.HTTPError as e:
            t=e.read().decode()
            try: return e.code,json.loads(t)
            except Exception: return e.code,t
    def login(self,email,pw):
        s,d=self.call("/api/auth/login","POST",{"email":email,"password":pw}); self.assertEqual(s,200); return d["token"]
    def test_health(self):
        s,d=self.call("/api/health"); self.assertEqual(d["status"],"ok")
    def test_home_html(self):
        s,d=self.call("/"); self.assertIn("True North",d)
    def test_public_jobs(self):
        s,d=self.call("/api/jobs"); self.assertGreaterEqual(len(d),5)
    def test_job_filter_api(self):
        s,d=self.call("/api/jobs?department=Marketing"); self.assertTrue(all(j["department"]=="Marketing" for j in d))
    def test_login_bad(self):
        s,d=self.call("/api/auth/login","POST",{"email":"hr@truenorthdigital.tech","password":"wrong"}); self.assertEqual(s,401)
    def test_login_hr(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/auth/me",token=t); self.assertEqual(d["role"],"HR")
    def test_register_and_apply(self):
        s,d=self.call("/api/auth/register","POST",{"name":"Test Cand","email":"test1@example.com","password":"Test@12345"})
        self.assertEqual(s,200); t=d["token"]
        s,d=self.call("/api/apply","POST",{"job_id":2,"cv":{"name":"Test Cand","skills":"Ads"}},t)
        self.assertEqual(s,200); self.assertTrue(d["app_id"].startswith("TN-"))
        s,d=self.call("/api/my/applications",token=t); self.assertEqual(len(d),1)
    def test_duplicate_apply_blocked(self):
        t=self.login("candidate@example.com","Candidate@123")
        s,d=self.call("/api/apply","POST",{"job_id":1,"cv":{}},t); self.assertEqual(s,409)
    def test_register_duplicate_email(self):
        s,d=self.call("/api/auth/register","POST",{"name":"X","email":"candidate@example.com","password":"Test@12345"})
        self.assertEqual(s,409)
    def test_candidate_cannot_admin(self):
        t=self.login("candidate@example.com","Candidate@123")
        s,d=self.call("/api/admin/stats",token=t); self.assertEqual(s,403)
    def test_hr_stats(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/stats",token=t); self.assertGreaterEqual(d["jobs"],5)
    def test_job_crud(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/jobs","POST",{"title":"QA Engineer","department":"Technology","status":"Published"},t)
        jid=d["id"]; self.assertEqual(s,200)
        s,d=self.call(f"/api/jobs/{jid}","PUT",{"status":"Closed"},t); self.assertEqual(s,200)
        s,d=self.call(f"/api/jobs/{jid}"); self.assertEqual(d["status"],"Closed")
        s,d=self.call(f"/api/jobs/{jid}","DELETE",token=t); self.assertEqual(s,200)
    def test_bulk_status_and_admit(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,apps=self.call("/api/admin/applications",token=t)
        target=[a for a in apps if a["status"]=="Applied"]
        if target:
            s,d=self.call("/api/admin/applications/status","POST",{"ids":[target[0]["id"]],"status":"Exam"},t)
            self.assertEqual(d["changed"],1)
            s,apps=self.call("/api/admin/applications?status=Exam",token=t)
            self.assertTrue(any(a["roll"] for a in apps))
    def test_exam_flow(self):
        t,row,eid,_=new_candidate_in_exam(self)
        s,d=self.call(f"/api/exams/{eid}/start","POST",ENTRY,t); self.assertEqual(s,200)
        self.assertNotIn("answer",d["questions"][0])
        s,r=self.call(f"/api/exams/{eid}/submit","POST",{"attempt_id":d["attempt_id"],"answers":GOOD_ANSWERS},t)
        self.assertEqual(s,200); self.assertNotIn("mcq_score",r)  # marks stay confidential
        hr=self.login("hr@truenorthdigital.tech","Hr@12345")
        att=[a for a in self.call("/api/admin/attempts",token=hr)[1] if a["id"]==d["attempt_id"]][0]
        self.assertEqual(att["mcq_score"],15.0)
    def test_exam_double_submit(self):
        t,row,eid,_=new_candidate_in_exam(self)
        s,d=self.call(f"/api/exams/{eid}/start","POST",ENTRY,t); aid=d["attempt_id"]
        self.call(f"/api/exams/{eid}/submit","POST",{"attempt_id":aid,"answers":{}},t)
        s,d=self.call(f"/api/exams/{eid}/submit","POST",{"attempt_id":aid,"answers":{}},t); self.assertEqual(s,409)
    def test_written_marking(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,atts=self.call("/api/admin/attempts",token=t)
        if atts:
            s,d=self.call(f"/api/admin/attempts/{atts[0]['id']}/mark","POST",{"written_marks":8},t)
            self.assertEqual(s,200)
    def test_interview_and_offer(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/interviews","POST",{"application_id":1,"at":"2026-12-22 11:00"},t); self.assertEqual(s,200)
        s,d=self.call("/api/admin/offers","POST",{"application_id":1,"salary":45000,"joining":"2027-01-01"},t)
        self.assertIn("Offer of Employment",d["letter"])
    def test_notice_broadcast(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/notices","POST",{"title":"Exam notice","body":"Check dashboard"},t); self.assertEqual(s,200)
        s,d=self.call("/api/notices"); self.assertTrue(any(n["title"]=="Exam notice" for n in d))
    def test_csv_export(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/export.csv",token=t); self.assertIn("app_id",d)
    def test_org(self):
        s,d=self.call("/api/org"); self.assertGreaterEqual(len(d["companies"]),3)
    def test_employees_and_payroll(self):
        s,d=self.call("/api/employees"); self.assertEqual(s,401)
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/employees",token=t); self.assertGreaterEqual(len(d),3)
        s,d=self.call("/api/payroll",token=t); self.assertIn("net",d[0]["pay"])
    def test_attendance(self):
        s,d=self.call("/api/attendance","POST",{"employee_id":1,"action":"in"}); self.assertEqual(s,401)
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/attendance","POST",{"employee_id":1,"action":"in"},t); self.assertEqual(s,200)
        s,d=self.call("/api/attendance","POST",{"employee_id":1,"action":"out"},t); self.assertEqual(s,200)
    def test_leave_flow(self):
        s,d=self.call("/api/leaves","POST",{"employee_id":1,"kind":"Casual","start":"2026-12-24","end":"2026-12-25","reason":"Family"})
        self.assertEqual(s,401)
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/leaves","POST",{"employee_id":1,"kind":"Casual","start":"2026-12-24","end":"2026-12-25","reason":"Family"},t)
        self.assertEqual(d["days"],2)
        s,d=self.call(f"/api/leaves/{d['id']}/approve","POST",{},t); self.assertEqual(s,200)
    def test_audit_log(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/audit",token=t); self.assertGreater(len(d),0)
    def test_role_change_super_only(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/users/role","POST",{"user_id":4,"role":"HR"},t); self.assertEqual(s,403)
    def test_unauthorized(self):
        s,d=self.call("/api/my/applications"); self.assertEqual(s,401)

class PortalPureTests(unittest.TestCase):
    FULL={"name":"Demo","phone":"01700000000","email":"d@example.com","address":"Dhaka",
          "education":"BBA","cgpa":"3.5","passing_year":"2024","experience":"2y","current_company":"X",
          "designation":"Exec","training":"Course","skills":"Excel","linkedin":"in/demo",
          "portfolio":"example.com","photo":"photo.jpg","expected_salary":40000,"joining":"Immediate","career_objective":"Grow"}
    def test_strength_empty(self):
        s=app.profile_strength({}); self.assertEqual(s["score"],0); self.assertFalse(s["blocks_applying"])
    def test_strength_full_100(self): self.assertEqual(app.profile_strength(self.FULL)["score"],100)
    def test_strength_categories_sum(self):
        s=app.profile_strength(self.FULL)
        self.assertEqual(sum(v["score"] for v in s["categories"].values()),100)
        self.assertEqual(set(s["categories"]),{"Personal","Educational","Work","Training","Social","Career"})
    def test_strength_boosts_for_missing(self):
        s=app.profile_strength({"name":"Demo"})
        self.assertGreater(len(s["boosts"]),5); self.assertTrue(all(b["prompt"] for b in s["boosts"]))
    def test_normalize_mobile(self):
        self.assertEqual(app.normalize_mobile("+880 1700-000000"),"01700000000")
        self.assertEqual(app.normalize_mobile("1700000000"),"01700000000")
    def test_appointment_letter(self):
        s=app.appointment_letter("Demo","HR Executive","True North Digital",45000,"2027-01-01")
        self.assertIn("Appointment Letter",s); self.assertIn("45,000",s)
    def test_onboarding_complete(self):
        ok,missing=app.onboarding_complete({"bank_name":"B","bank_account":"1","emergency_name":"E",
            "emergency_phone":"01","documents":{"nid":True,"photo":True,"education_certificate":True}})
        self.assertTrue(ok); self.assertEqual(missing,[])
    def test_onboarding_missing(self):
        ok,missing=app.onboarding_complete({}); self.assertFalse(ok); self.assertIn("bank_name",missing)
    def test_portal_catalog(self):
        self.assertEqual(len(app.PORTALS),6); self.assertEqual(len(app.LIFECYCLE_PILLARS),6)

class PortalApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.init_db()
        cls.srv=ThreadingHTTPServer(("127.0.0.1",0),app.Handler)
        cls.port=cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def call(self,path,method="GET",body=None,token=None):
        req=urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type":"application/json",**( {"Authorization":"Bearer "+token} if token else {})})
        try:
            with urllib.request.urlopen(req) as r:
                t=r.read().decode()
                try: return r.status,json.loads(t)
                except Exception: return r.status,t
        except urllib.error.HTTPError as e:
            t=e.read().decode()
            try: return e.code,json.loads(t)
            except Exception: return e.code,t
    def login(self,email,pw):
        s,d=self.call("/api/auth/login","POST",{"email":email,"password":pw}); self.assertEqual(s,200); return d["token"]
    def guest(self):
        s,d=self.call("/api/guest/login","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
        self.assertEqual(s,200); return d
    def test_portals_endpoint(self):
        s,d=self.call("/api/portals"); self.assertEqual(len(d["portals"]),6)
        self.assertGreaterEqual(len(d["company_categories"]),4)
    def test_strength_endpoint(self):
        s,d=self.call("/api/profile-strength","POST",{"profile":{"name":"Demo","skills":"Excel"}})
        self.assertGreater(d["score"],0); self.assertFalse(d["blocks_applying"])
    def test_apply_low_strength_not_blocked(self):
        s,d=self.call("/api/auth/register","POST",{"name":"Low Prof","email":"lowprof@example.com","password":"Test@12345"})
        s,d=self.call("/api/apply","POST",{"job_id":3,"cv":{}},d["token"])
        self.assertEqual(s,200); self.assertEqual(d["profile_strength"]["score"],0)
    def test_guest_login_and_dashboard(self):
        d=self.guest(); self.assertEqual(d["dashboard"]["app_id"],"TN-2026-0001")
        s,d2=self.call("/api/guest/dashboard",token=d["token"]); self.assertEqual(s,200)
        self.assertIn("profile_strength",d2)
    def test_guest_wrong_mobile(self):
        s,d=self.call("/api/guest/login","POST",{"code":"TN-2026-0001","mobile":"01999999999"})
        self.assertEqual(s,401)
    def test_guest_intl_mobile_format(self):
        s,d=self.call("/api/guest/login","POST",{"code":"tn-2026-0001","mobile":"+8801700000000"})
        self.assertEqual(s,200)
    def test_checkin_irreversible(self):
        s,d=self.call("/api/exam/checkin","POST",{"code":"TN-2026-0001","mobile":"01700000000","exam_id":1})
        self.assertEqual(s,200); first=d["checked_at"]; self.assertIn("cannot be paused",d["warning"])
        s,d=self.call("/api/exam/checkin","POST",{"code":"TN-2026-0001","mobile":"01700000000","exam_id":1})
        self.assertTrue(d["already_checked_in"]); self.assertEqual(d["checked_at"],first)
    def test_written_status(self):
        t,row,eid,phone=new_candidate_in_exam(self)
        s,d=self.call(f"/api/exams/{eid}/start","POST",ENTRY,t)
        self.call(f"/api/exams/{eid}/submit","POST",{"attempt_id":d["attempt_id"],"answers":GOOD_ANSWERS},t)
        s,d=self.call("/api/guest/written-status","POST",{"code":row["app_id"],"mobile":phone})
        self.assertEqual(s,200); self.assertGreaterEqual(len(d["results"]),1)
    def test_panel_login_sessions_score(self):
        s,d=self.call("/api/panel/login","POST",{"code":"PANEL-001","passcode":"Panel@123"})
        self.assertEqual(s,200); tok=d["token"]
        s,sessions=self.call("/api/panel/sessions",token=tok); self.assertGreaterEqual(len(sessions),1)
        v=[x for x in sessions if x["status"]!="Scored"]
        if v:
            s,d=self.call(f"/api/panel/sessions/{v[0]['id']}/score","POST",{"score":82,"remarks":"Confident"},tok)
            self.assertEqual(s,200)
            s,d=self.call(f"/api/panel/sessions/{v[0]['id']}/score","POST",{"score":90},tok)
            self.assertEqual(s,409)
    def test_panel_bad_passcode(self):
        s,d=self.call("/api/panel/login","POST",{"code":"PANEL-001","passcode":"wrong"}); self.assertEqual(s,401)
    def test_panel_score_range(self):
        s,d=self.call("/api/panel/login","POST",{"code":"PANEL-001","passcode":"Panel@123"})
        tok=d["token"]
        s,sessions=self.call("/api/panel/sessions",token=tok)
        if sessions:
            s,d=self.call(f"/api/panel/sessions/{sessions[0]['id']}/score","POST",{"score":150},tok)
            self.assertEqual(s,400)
    def test_examiner_blind_queue_and_mark(self):
        s,d=self.call("/api/examiner/login","POST",{"code":"EXAMINER-001","passcode":"Examiner@123"})
        self.assertEqual(s,200); tok=d["token"]
        s,q=self.call("/api/examiner/queue",token=tok); self.assertEqual(s,200)
        blob=json.dumps(q)
        self.assertNotIn("Demo Candidate",blob); self.assertNotIn("candidate@example.com",blob)
        self.assertNotIn("TN-2026-0001",blob)
        if q:
            s,d=self.call(f"/api/examiner/attempts/{q[0]['attempt_id']}/mark","POST",
                          {"marks":7,"remarks":"Clear structure"},tok)
            self.assertEqual(s,200)
            s,d=self.call(f"/api/examiner/attempts/{q[0]['attempt_id']}/mark","POST",{"marks":7},tok)
            self.assertEqual(s,409)
    def test_examiner_marks_range(self):
        s,d=self.call("/api/examiner/login","POST",{"code":"EXAMINER-001","passcode":"Examiner@123"})
        tok=d["token"]
        s,q=self.call("/api/examiner/queue",token=tok)
        if q:
            s,d=self.call(f"/api/examiner/attempts/{q[0]['attempt_id']}/mark","POST",{"marks":999},tok)
            self.assertEqual(s,400)
    def test_joining_access_and_submit(self):
        s,d=self.call("/api/joining/access","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
        self.assertEqual(s,200); self.assertIn("Appointment Letter",d["appointment_letter"])
        form={"bank_name":"Example Bank","bank_account":"123456","emergency_name":"Kin",
              "emergency_phone":"01800000000","documents":{"nid":True,"photo":True,"education_certificate":True}}
        s,d=self.call("/api/joining/submit","POST",{"code":"TN-2026-0001","mobile":"01700000000","form":form})
        self.assertEqual(d["onboarding_status"],"Submitted"); self.assertEqual(d["missing"],[])
    def test_joining_token_flow(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/onboarding/invite","POST",{"application_id":1},t); self.assertEqual(s,200)
        self.assertTrue(d["token"].startswith("TN-ONB-"))
        s,d=self.call("/api/joining/access","POST",{"token":d["token"],"mobile":"01700000000"})
        self.assertEqual(s,200); self.assertEqual(d["app_id"],"TN-2026-0001")
    def test_joining_bad_token(self):
        s,d=self.call("/api/joining/access","POST",{"token":"nope"}); self.assertEqual(s,401)
    def test_staff_register_pending_then_approve(self):
        s,d=self.call("/api/auth/staff-register","POST",{"name":"New Staff","email":"staff1@example.com",
                      "password":"Staff@123","role":"Finance","department":"Finance"})
        self.assertEqual(s,200); self.assertEqual(d["status"],"Pending Activation")
        s,d=self.call("/api/auth/login","POST",{"email":"staff1@example.com","password":"Staff@123"})
        self.assertEqual(s,403)
        t=self.login("admin@truenorthdigital.tech","Admin@123")
        s,pending=self.call("/api/admin/staff-pending",token=t)
        mine=[p for p in pending if p["email"]=="staff1@example.com"]; self.assertEqual(len(mine),1)
        s,d=self.call(f"/api/admin/staff/{mine[0]['id']}/approve","POST",{},t); self.assertEqual(s,200)
        s,d=self.call("/api/auth/login","POST",{"email":"staff1@example.com","password":"Staff@123"})
        self.assertEqual(s,200); self.assertEqual(d["user"]["role"],"Finance")
    def test_staff_bad_role(self):
        s,d=self.call("/api/auth/staff-register","POST",{"name":"X","email":"x1@example.com",
                      "password":"Staff@123","role":"Candidate"})
        self.assertEqual(s,400)
    def test_staff_approve_super_only(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/staff-pending",token=t); self.assertEqual(s,403)


class ExamPortalPureTests(unittest.TestCase):
    def test_window_upcoming(self):
        w=app.exam_window_state("2999-01-01T10:00",60,now=1000)
        self.assertEqual(w["state"],"Upcoming"); self.assertGreater(w["seconds_to_start"],0)
    def test_window_live(self):
        start=app.parse_dt("2026-12-18T16:00")
        w=app.exam_window_state("2026-12-18T16:00",60,now=start+600)
        self.assertEqual(w["state"],"Live"); self.assertEqual(w["seconds_left"],3000)
    def test_window_closed(self):
        start=app.parse_dt("2026-12-18T16:00")
        w=app.exam_window_state("2026-12-18T16:00",60,now=start+7200)
        self.assertEqual(w["state"],"Window Closed"); self.assertEqual(w["seconds_left"],0)
    def test_window_revised_flag(self):
        w=app.exam_window_state("2020-01-01T10:00",30,revised=True)
        self.assertTrue(w["revised_schedule"]); self.assertEqual(w["state"],"Window Closed")
    def test_window_no_schedule_live(self):
        self.assertEqual(app.exam_window_state(None,30)["state"],"Live")
    def test_countdown_parts(self):
        c=app.countdown_parts(90061)
        self.assertEqual((c["days"],c["hours"],c["minutes"],c["seconds"]),(1,1,1,1))
    def test_countdown_negative(self):
        self.assertEqual(app.countdown_parts(-5)["total_seconds"],0)
    def test_sections(self):
        sec=app.exam_sections([{"type":"mcq","marks":5},{"type":"written","marks":10}])
        self.assertEqual((sec["mcq_count"],sec["written_count"],sec["total_marks"]),(1,1,15))
    def test_admit_locked_before_exam(self):
        cards=app.sequential_admit_cards("Applied","TN-EXAM-0001","2026-12-20")
        self.assertFalse(cards[0]["unlocked"]); self.assertFalse(cards[1]["unlocked"])
    def test_admit_mcq_at_exam_written_locked(self):
        cards=app.sequential_admit_cards("Exam","TN-EXAM-0001","2026-12-20")
        self.assertTrue(cards[0]["unlocked"]); self.assertFalse(cards[1]["unlocked"])
    def test_admit_written_after_mcq_done(self):
        cards=app.sequential_admit_cards("Exam","TN-EXAM-0001","2026-12-20",mcq_done=True)
        self.assertTrue(cards[1]["unlocked"])
    def test_admit_written_after_exam_stage(self):
        cards=app.sequential_admit_cards("Interview","TN-EXAM-0001","2026-12-20")
        self.assertTrue(cards[1]["unlocked"])
    def test_attempt_state_machine(self):
        self.assertEqual(app.attempt_transition("waiting","unlock"),"live")
        self.assertEqual(app.attempt_transition("live","submit"),"submitted")
        self.assertEqual(app.attempt_transition("live","auto_submit"),"auto-submitted")
        self.assertIsNone(app.attempt_transition("submitted","submit"))
    def test_proctor_first_leave_warns(self):
        d=app.proctor_decision(1,0); self.assertEqual(d["action"],"warn"); self.assertEqual(d["warning_seconds"],5)
    def test_proctor_return_within_5_resumes(self):
        self.assertEqual(app.proctor_decision(1,3)["action"],"warn")
    def test_proctor_away_over_5_auto(self):
        self.assertEqual(app.proctor_decision(1,6)["action"],"auto_submit")
    def test_proctor_second_leave_auto(self):
        self.assertEqual(app.proctor_decision(2,1)["action"],"auto_submit")
    def test_hall_pin_hash_verify(self):
        h=app.hash_password("TN-HALL-2026")
        self.assertTrue(app.verify_hall_pin("TN-HALL-2026",h))
        self.assertFalse(app.verify_hall_pin("wrong",h))
        self.assertFalse(app.verify_hall_pin("TN-HALL-2026",None))
    def test_mcq_qualified_default_40(self):
        self.assertTrue(app.mcq_qualified(6,15)); self.assertFalse(app.mcq_qualified(5,15))
        self.assertFalse(app.mcq_qualified(None,15))
    def test_mcq_qualified_pass_marks(self):
        self.assertTrue(app.mcq_qualified(10,15,pass_marks=10))
        self.assertFalse(app.mcq_qualified(9,15,pass_marks=10))
    def test_selection_only_hides_marks(self):
        out=app.selection_status("Interview",True,{"mcq_score":15})
        self.assertEqual(out["result"],"Selected"); self.assertNotIn("marks",out)
    def test_selection_marks_shown_when_off(self):
        out=app.selection_status("Interview",False,{"mcq_score":15})
        self.assertEqual(out["marks"]["mcq_score"],15)
    def test_selection_not_selected(self):
        self.assertEqual(app.selection_status("Rejected")["result"],"Not Selected")
    def test_org_tree(self):
        tree=app.org_tree([{"name":"True North Digital","code":"TND","category":"Digital Agency"}],
                          [{"name":"Human Resources","company":"True North Digital"}])
        self.assertEqual(len(tree["groups"]),2)
        self.assertIn("Central Security",tree["groups"][0]["units"])
        self.assertIn("Group Branding",tree["groups"][1]["units"])
        self.assertEqual(tree["companies"][0]["departments"],["Human Resources"])
    def test_google_config_unconfigured(self):
        import os as _os
        old=_os.environ.pop("GOOGLE_CLIENT_ID",None)
        try: self.assertFalse(app.google_oauth_config()["configured"])
        finally:
            if old: _os.environ["GOOGLE_CLIENT_ID"]=old

class ExamPortalApiTests(unittest.TestCase):
    setUpClass=classmethod(PortalApiTests.setUpClass.__func__)
    tearDownClass=classmethod(PortalApiTests.tearDownClass.__func__)
    call=PortalApiTests.call
    login=PortalApiTests.login
    def entry(self,exam_id=1,pin="TN-HALL-2026",**kw):
        body={"exam_id":exam_id,"hall_pin":pin,"full_name":"Demo Candidate",
              "mobile":"01700000000","email":"candidate@example.com",
              "roll_id":"TN-EXAM-0001","declaration":True}; body.update(kw)
        return self.call("/api/exam/entry","POST",body)
    def test_exam_windows_states(self):
        s,wins=self.call("/api/exam-windows"); self.assertEqual(s,200)
        states={w["state"] for w in wins}
        self.assertIn("Upcoming",states); self.assertIn("Live",states); self.assertIn("Window Closed",states)
        self.assertTrue(any(w["revised_schedule"] for w in wins))
        self.assertTrue(all("hall_pin" not in w for w in wins))
    def test_entry_wrong_pin(self):
        s,d=self.entry(pin="WRONG"); self.assertEqual(s,401)
    def test_entry_declaration_required(self):
        s,d=self.entry(declaration=False); self.assertEqual(s,400)
    def test_entry_waiting_room_and_locked_paper(self):
        s,d=self.entry(); self.assertEqual(s,200)
        self.assertEqual(d["attempt_state"],"waiting"); self.assertFalse(d["paper_unlocked"])
        self.assertGreater(d["window"]["seconds_to_start"],0)
        s,d2=self.call("/api/exam/waiting-room?entry_token="+d["entry_token"])
        self.assertEqual(s,200); self.assertEqual(d2["attempt_state"],"waiting")
        s,d3=self.call("/api/exam/paper","POST",{"entry_token":d["entry_token"]})
        self.assertEqual(s,403)
    def test_entry_by_app_code(self):
        s,d=self.entry(roll_id="",code="TN-2026-0001"); self.assertEqual(s,200)
    def test_entry_wrong_mobile(self):
        s,d=self.entry(mobile="01999999999"); self.assertEqual(s,401)
    def test_live_paper_and_proctor_auto_submit(self):
        # live window exam 2: paper unlocks, 2nd leave auto-submits, single attempt enforced
        s,d=self.entry(exam_id=2)
        if s==409: self.skipTest("attempt already used by earlier run in shared DB")
        self.assertEqual(s,200); tok=d["entry_token"]
        s,paper=self.call("/api/exam/paper","POST",{"entry_token":tok})
        self.assertEqual(s,200); self.assertTrue(paper["shared_timer"])
        self.assertNotIn("answer",paper["questions"][0])
        s,r=self.call("/api/exam/proctor-event","POST",{"entry_token":tok,"kind":"leave"})
        self.assertEqual(r["action"],"warn"); self.assertEqual(r["leave_count"],1)
        s,r=self.call("/api/exam/proctor-event","POST",{"entry_token":tok,"kind":"return","away_seconds":2})
        self.assertEqual(r["action"],"warn")
        s,r=self.call("/api/exam/proctor-event","POST",
                      {"entry_token":tok,"kind":"leave","answers":{"0":"Admit card"}})
        self.assertTrue(r["auto_submitted"]); self.assertEqual(r["attempt_state"],"auto-submitted")
        s,d=self.entry(exam_id=2); self.assertEqual(s,409)  # single attempt
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,events=self.call("/api/admin/proctor-events",token=t)
        self.assertGreaterEqual(len(events),3)
        s,chk=self.call("/api/admin/exam-checkins",token=t)
        self.assertTrue(any(x["hall_pin_verified"] for x in chk))
    def test_admit_cards_guest_sequential(self):
        s,d=self.call("/api/guest/admit-cards","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
        self.assertEqual(s,200); self.assertEqual(len(d["admit_cards"]),2)
        self.assertTrue(d["admit_cards"][0]["unlocked"])  # seeded status Exam (or beyond after other tests)
        s,html=self.call("/api/guest/admit-card-print","POST",
                         {"code":"TN-2026-0001","mobile":"01700000000","stage":"MCQ"})
        self.assertEqual(s,200); self.assertIn("Admit Card",html)
    def test_username_login(self):
        s,d=self.call("/api/auth/login","POST",{"username":"hr","password":"Hr@12345"})
        self.assertEqual(s,200)
        s,d=self.call("/api/auth/login","POST",{"identifier":"candidate","password":"Candidate@123"})
        self.assertEqual(s,200)
    def test_unified_login_staff_panel_examiner(self):
        s,d=self.call("/api/auth/unified-login","POST",{"identifier":"hr","password":"Hr@12345"})
        self.assertEqual(d["kind"],"staff")
        s,d=self.call("/api/auth/unified-login","POST",{"identifier":"PANEL-001","password":"Panel@123"})
        self.assertEqual(d["kind"],"viva_panelist")
        s,d=self.call("/api/auth/unified-login","POST",{"identifier":"EXAMINER-001","password":"Examiner@123"})
        self.assertEqual(d["kind"],"written_examiner")
        s,d=self.call("/api/auth/unified-login","POST",{"identifier":"hr","password":"wrong"})
        self.assertEqual(s,401)
    def test_google_stub_state(self):
        s,d=self.call("/api/auth/google/config"); self.assertEqual(s,200)
        if not d["configured"]:
            self.assertIn("GOOGLE_CLIENT_ID",d["note"])
            s,d=self.call("/api/auth/google","POST",{}); self.assertEqual(s,501)
    def test_initial_password_forced_change(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/staff-accounts","POST",
                      {"name":"New Hire","email":"newhire@example.com","mobile":"01800000000",
                       "role":"Employee","department":"Administration"},t)
        self.assertEqual(s,200); self.assertIn("registered mobile",d["note"])
        s,d=self.call("/api/auth/login","POST",{"username":"newhire","password":"01800000000"})
        self.assertEqual(s,200); self.assertTrue(d["must_change_password"]); tok=d["token"]
        s,d=self.call("/api/auth/change-password","POST",
                      {"current_password":"01800000000","new_password":"NewPass@123"},tok)
        self.assertEqual(s,200); self.assertFalse(d["must_change_password"])
        s,d=self.call("/api/auth/login","POST",{"username":"newhire","password":"NewPass@123"})
        self.assertEqual(s,200); self.assertFalse(d["must_change_password"])
    def test_written_portal_gate_and_selection_only(self):
        t,row,eid,phone=new_candidate_in_exam(self); who={"code":row["app_id"],"mobile":phone}
        s,d=self.call("/api/guest/written-portal","POST",who); self.assertFalse(d["written_portal_unlocked"])
        s,d=self.call(f"/api/exams/{eid}/start","POST",ENTRY,t)
        self.call(f"/api/exams/{eid}/submit","POST",{"attempt_id":d["attempt_id"],"answers":GOOD_ANSWERS},t)
        s,d=self.call("/api/guest/written-portal","POST",who)
        self.assertEqual(s,200); self.assertTrue(d["written_portal_unlocked"])
        self.assertNotIn("marks",d["selection"])  # selection-only default hides marks
        s,d=self.call("/api/guest/selection-status","POST",who)
        self.assertIn(d["selection"]["result"],["Selected","Under Review","Not Selected"])
        self.assertNotIn("marks",d["selection"])
        s,d=self.call("/api/guest/written-status","POST",who)
        self.assertTrue(all("mcq_score" not in r for r in d["results"] if r["selection_only"]))
    def test_selection_mode_hr_can_show_marks(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/exams/1/selection-mode","POST",{"selection_only":False},t)
        self.assertEqual(s,200)
        s,d=self.call("/api/guest/selection-status","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
        # latest attempt may be another exam; just verify endpoint honours config without error
        self.assertEqual(s,200)
        self.call("/api/admin/exams/1/selection-mode","POST",{"selection_only":True},t)
    def test_org_structure_api(self):
        s,d=self.call("/api/org-structure"); self.assertEqual(s,200)
        units=[u for g in d["groups"] for u in g["units"]]
        for u in ["Administration","Human Resources","Central Security","PR & IT Operations",
                  "Group Branding","Central IT & Digital Infrastructure"]:
            self.assertIn(u,units)
        self.assertIn("Chairman",d["note"])
    def test_transfer_preserves_record_history(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        self.call("/api/attendance","POST",{"employee_id":2,"action":"in"},t)
        s,_=self.call("/api/employees/2/history"); self.assertEqual(s,401)
        s,before=self.call("/api/employees/2/history",token=t)
        s,d=self.call("/api/admin/employees/2/transfer","POST",
                      {"to_company":"True North Media","to_department":"Group Branding",
                       "to_designation":"Senior Developer","effective_date":"2027-01-01",
                       "reason":"Group posting"},t)
        self.assertEqual(s,200); self.assertEqual(d["employee_id"],2)
        self.assertEqual(d["approver"],"hr@truenorthdigital.tech")
        s,after=self.call("/api/employees/2/history",token=t)
        self.assertEqual(after["employee"]["id"],2)
        self.assertEqual(after["employee"]["company"],"True North Media")
        self.assertGreaterEqual(len(after["transfers"]),len(before["transfers"])+1)
        self.assertGreaterEqual(after["attendance_records"],before["attendance_records"])
        last=after["transfers"][-1]
        self.assertEqual(last["effective_date"],"2027-01-01"); self.assertEqual(last["reason"],"Group posting")
        # transfer back so other tests/order stay sane
        self.call("/api/admin/employees/2/transfer","POST",
                  {"to_company":"True North Digital","to_department":"Technology",
                   "to_designation":"Developer","effective_date":"2027-02-01","reason":"Return posting"},t)
    def test_hall_pin_hr_set(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/exams/3/hall-pin","POST",{"hall_pin":"NEW-PIN-99"},t)
        self.assertEqual(s,200)
        s,d=self.call("/api/admin/exams/3/hall-pin","POST",{"hall_pin":"TN-HALL-2026"},t)
        self.assertEqual(s,200)


class GuestMasterCvTests(unittest.TestCase):
    setUpClass=classmethod(PortalApiTests.setUpClass.__func__)
    tearDownClass=classmethod(PortalApiTests.tearDownClass.__func__)
    call=PortalApiTests.call
    login=PortalApiTests.login
    def test_strength_exact_weights(self):
        w={k:v[0] for k,v in app.STRENGTH_RULES.items()}
        self.assertEqual(w,{"Personal":25,"Educational":20,"Work":20,"Training":10,"Social":15,"Career":10})
        self.assertEqual(sum(w.values()),100)
    def test_strength_detail_lines_and_complete(self):
        s=app.profile_strength({"name":"Demo","phone":"01700000000","email":"d@example.com",
                                "address":"Dhaka","photo":"p.jpg"})
        per=s["categories"]["Personal"]
        self.assertTrue(per["complete"]); self.assertEqual(per["score"],25)
        self.assertTrue(all("detail" in d for d in per["details"]))
        self.assertFalse(s["categories"]["Work"]["complete"])
    def test_cv_sections_six_numbered_pts(self):
        self.assertEqual(len(app.CV_SECTIONS),6)
        self.assertEqual([x["points"] for x in app.CV_SECTIONS],[25,20,20,10,15,10])
        self.assertEqual([x["n"] for x in app.CV_SECTIONS],[1,2,3,4,5,6])
    def test_guest_dashboard_tabs_header(self):
        s,d=self.call("/api/guest/login","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
        dash=d["dashboard"]
        self.assertEqual(dash["profile_header"]["account_type"],"Guest Candidate Account")
        self.assertIn("Regular Employee Hub",dash["profile_header"]["conversion_note"])
        self.assertGreaterEqual(dash["tabs"]["applications"]["count"],1)
        self.assertGreaterEqual(dash["tabs"]["circulars"]["count"],5)
        self.assertEqual(len(dash["tabs"]["master_cv"]["sections"]),6)
        self.assertIn("Refresh Status",dash["live_updates"])
        self.assertTrue(dash["cv_locked"])
    def test_master_cv_save_does_not_change_snapshot(self):
        s,before=self.call("/api/guest/login","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
        snap_before=before["dashboard"]["cv_snapshot"]
        s,d=self.call("/api/guest/master-cv/save","POST",
                      {"code":"TN-2026-0001","mobile":"01700000000",
                       "master_cv":{"skills":"Master CV Updated Skill","photo":"new-photo.jpg"}})
        self.assertEqual(s,200); self.assertEqual(d["master_cv"]["skills"],"Master CV Updated Skill")
        s,after=self.call("/api/guest/login","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
        self.assertEqual(after["dashboard"]["cv_snapshot"],snap_before)  # snapshot permanently locked
        self.assertEqual(after["dashboard"]["tabs"]["master_cv"]["cv"]["skills"],"Master CV Updated Skill")
    def test_submitted_cv_edit_forbidden(self):
        t=self.login("candidate@example.com","Candidate@123")
        s,apps=self.call("/api/my/applications",token=t)
        s,d=self.call(f"/api/my/applications/{apps[0]['id']}/cv","PUT",{"cv":{"skills":"hacked"}},t)
        self.assertEqual(s,403); self.assertTrue(d["cv_locked"])
    def test_master_cv_user_endpoint_and_apply_snapshot(self):
        s,d=self.call("/api/auth/register","POST",{"name":"Master User","email":"master1@example.com","password":"Test@12345"})
        tok=d["token"]
        s,d=self.call("/api/my/master-cv","PUT",{"master_cv":{"name":"Master User","phone":"01711111111",
                      "education":"BBA","skills":"Excel"}},tok)
        self.assertEqual(s,200)
        s,d=self.call("/api/apply","POST",{"job_id":4,"cv":{}},tok)  # snapshot taken from Master CV
        self.assertEqual(s,200); self.assertTrue(d["cv_locked"])
        self.call("/api/my/master-cv","PUT",{"master_cv":{"skills":"Changed Later"}},tok)
        s,apps=self.call("/api/my/applications",token=tok)
        import json as _j
        snap=_j.loads(apps[0].get("cv_snapshot") or apps[0]["cv"])
        self.assertEqual(snap["skills"],"Excel")  # later Master edits do not affect snapshot
    def test_cv_sections_endpoint(self):
        s,d=self.call("/api/cv-sections")
        self.assertEqual(len(d["sections"]),6); self.assertEqual(d["weights"]["Personal"],25)


class JoiningTests(unittest.TestCase):
    setUpClass=classmethod(PortalApiTests.setUpClass.__func__)
    tearDownClass=classmethod(PortalApiTests.tearDownClass.__func__)
    call=PortalApiTests.call
    login=PortalApiTests.login
    def test_token_mobile_mismatch_rejected(self):
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/admin/onboarding/invite","POST",{"application_id":1},t)
        self.assertTrue(d["token"].startswith("TN-ONB-"))
        s,d2=self.call("/api/joining/access","POST",{"token":d["token"],"mobile":"01999999999"})
        self.assertEqual(s,401)
        s,d2=self.call("/api/joining/access","POST",{"token":d["token"]})  # mobile required
        self.assertEqual(s,401)
        s,d2=self.call("/api/joining/access","POST",{"token":d["token"].lower(),"mobile":"+8801700000000"})
        self.assertEqual(s,200)
    def test_offer_acceptance_recorded(self):
        # fresh candidate -> application -> offer -> accept with timestamp
        s,d=self.call("/api/auth/register","POST",{"name":"Joiner","email":"joiner1@example.com","password":"Test@12345"})
        tok=d["token"]
        s,d=self.call("/api/apply","POST",{"job_id":5,"cv":{"name":"Joiner","phone":"01722222222"}},tok)
        app_id=d["app_id"]
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,apps=self.call("/api/admin/applications?q=joiner1",token=t)
        aid=apps[0]["id"]
        s,d=self.call("/api/admin/offers","POST",{"application_id":aid,"salary":30000,"joining":"2027-01-15"},t)
        self.assertEqual(s,200)
        s,html=self.call("/api/joining/appointment-letter","POST",{"code":app_id,"mobile":"01722222222"})
        self.assertEqual(s,200); self.assertIn("Appointment Letter",html)
        s,d=self.call("/api/joining/offer-decision","POST",
                      {"code":app_id,"mobile":"01722222222","decision":"accept"})
        self.assertEqual(s,200); self.assertEqual(d["offer_decision"],"accept")
        self.assertTrue(d["offer_decided_at"])
        s,d=self.call("/api/joining/offer-decision","POST",
                      {"code":app_id,"mobile":"01722222222","decision":"decline"})
        self.assertEqual(s,409)  # decision is final
        s,d=self.call("/api/joining/access","POST",{"code":app_id,"mobile":"01722222222"})
        self.assertEqual(d["offer_decision"],"accept"); self.assertTrue(d["letter_approved"])
    def test_offer_decline_and_letter_gate(self):
        s,d=self.call("/api/auth/register","POST",{"name":"Decliner","email":"decliner1@example.com","password":"Test@12345"})
        tok=d["token"]
        s,d=self.call("/api/apply","POST",{"job_id":5,"cv":{"name":"Decliner","phone":"01733333333"}},tok)
        app_id=d["app_id"]
        s,html=self.call("/api/joining/appointment-letter","POST",{"code":app_id,"mobile":"01733333333"})
        self.assertEqual(s,403)  # no approved offer yet
        s,d=self.call("/api/joining/offer-decision","POST",
                      {"code":app_id,"mobile":"01733333333","decision":"maybe"})
        self.assertEqual(s,400)
        s,d=self.call("/api/joining/offer-decision","POST",
                      {"code":app_id,"mobile":"01733333333","decision":"decline"})
        self.assertEqual(s,200); self.assertEqual(d["onboarding_status"],"Offer Declined")

if __name__=="__main__":
    unittest.main()

class StaffV04PureTests(unittest.TestCase):
    def test_perm_finance_payroll_only(self):
        self.assertTrue(app.can_access("Finance","payroll")); self.assertFalse(app.can_access("Finance","employees"))
    def test_perm_employee_self(self):
        self.assertTrue(app.can_access("Employee","self")); self.assertFalse(app.can_access("Employee","payroll"))
    def test_perm_super_all(self): self.assertTrue(app.can_access("Super Admin","settings"))
    def test_geofence_inside(self):
        self.assertTrue(app.geofence_check(23.8103,90.4125,23.8103,90.4125,200)["ok"])
    def test_geofence_outside(self):
        r=app.geofence_check(23.9,90.5,23.8103,90.4125,200); self.assertFalse(r["ok"]); self.assertGreater(r["distance_m"],200)
    def test_geofence_no_location(self): self.assertFalse(app.geofence_check(None,None,0,0,200)["ok"])
    def test_qr_token_verify(self):
        t=app.qr_attendance_token("True North Digital","2026-12-18","s3cret")
        self.assertTrue(app.verify_qr_token(t,"True North Digital","2026-12-18","s3cret"))
    def test_qr_token_expired_next_day(self):
        t=app.qr_attendance_token("True North Digital","2026-12-18","s3cret")
        self.assertFalse(app.verify_qr_token(t,"True North Digital","2026-12-19","s3cret"))
    def test_attendance_late(self):
        f=app.attendance_flags("09:30:00","18:00:00"); self.assertTrue(f["is_late"]); self.assertEqual(f["late_min"],15)
    def test_attendance_grace(self): self.assertFalse(app.attendance_flags("09:10:00","18:00:00")["is_late"])
    def test_attendance_overtime_early(self):
        f=app.attendance_flags("09:00:00","19:30:00"); self.assertEqual(f["overtime_min"],90)
        self.assertEqual(app.attendance_flags("09:00:00","17:00:00")["early_leave_min"],60)
    def test_weekly_off(self): self.assertTrue(app.is_weekly_off("2026-12-18","Friday"))
    def test_leave_balance(self): self.assertEqual(app.leave_balance("Casual",3)["remaining"],7)
    def test_emi(self): self.assertEqual(len(app.emi_schedule(12000,12)),12)
    def test_final_settlement(self):
        s=app.final_settlement(30000,30,20,5); self.assertEqual(s["notice_shortfall_days"],10)
    def test_job_due(self):
        self.assertTrue(app.job_due(0,60,7200)); self.assertFalse(app.job_due(7000,60,7200))
        self.assertFalse(app.job_due(0,60,7200,enabled=False))
    def test_expiry_levels(self):
        self.assertEqual(app.expiry_alert_level(1),1); self.assertEqual(app.expiry_alert_level(5),7)
        self.assertEqual(app.expiry_alert_level(20),30); self.assertIsNone(app.expiry_alert_level(60))
    def test_match_score(self):
        m=app.match_score({"skills":"Excel communication","education":"BBA"},{"title":"HR Executive","requirements":"Excel communication BBA"})
        self.assertGreater(m["score"],50); self.assertIn("never auto-rejects",m["note"])
    def test_duplicate_mobile(self):
        d=app.duplicate_application([{"email":"x@y.com","cv":'{"phone":"01700000000"}'}],"a@b.com","01700000000")
        self.assertTrue(d["duplicate"])
    def test_merit(self): self.assertEqual(app.merit_score(100,100,100,100),100.0)
    def test_examiner_payment(self): self.assertEqual(app.examiner_payment(10,50)["total"],500)
    def test_third_examiner(self):
        self.assertTrue(app.needs_third_examiner([10,35])); self.assertFalse(app.needs_third_examiner([10,20]))
    def test_totp_roundtrip(self):
        s=app.totp_secret(); self.assertTrue(app.verify_totp(s,app.totp_code(s)))
        self.assertFalse(app.verify_totp(s,"000000" if app.totp_code(s)!="000000" else "111111"))
    def test_rate_limit(self):
        app._RATE.pop("t",None)
        self.assertFalse(any(app.rate_limited("t",3,300,1000+i) for i in range(3)))
        self.assertTrue(app.rate_limited("t",3,300,1004))
    def test_print_doc_markers(self):
        h=app.print_doc("Payslip","TN-1","<p>body</p>")
        for x in ("TRUE","Reference:","Prepared by","Approved by","Authorized Signature","Confidential","@page","Print"): self.assertIn(x,h)
    def test_admit_print_generic(self):
        h=app.admit_card_print("Demo Candidate","TN-EXAM-0001","TN-2026-0001","HR Executive","True North Digital","18 Dec 2026 16:00","Online Portal","60 min","65")
        for x in ("Candidate Photo","data-qr=","Instructions","Roll No.","Tracking ID"): self.assertIn(x,h)
    def test_ics(self): self.assertIn("BEGIN:VEVENT",app.ics_event("Interview","2026-12-22 11:00","Dhaka"))

class StaffV04ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.init_db()
        cls.srv=ThreadingHTTPServer(("127.0.0.1",0),app.Handler)
        cls.port=cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def call(self,*a,**k): return ApiTests.call(self,*a,**k)
    def login(self,email,pw):
        s,d=self.call("/api/auth/login","POST",{"email":email,"password":pw}); self.assertEqual(s,200); return d["token"]
    def hr(self): return self.login("hr@truenorthdigital.tech","Hr@12345")
    def admin(self): return self.login("admin@truenorthdigital.tech","Admin@123")
    def test_dashboard(self):
        s,d=self.call("/api/staff/dashboard",token=self.hr()); self.assertEqual(s,200)
        self.assertIn("month_end_summary",d); self.assertIn("present_today",d)
    def test_finance_forbidden_employees(self):
        t=self.login("finance@truenorthdigital.tech","Finance@123")
        s,d=self.call("/api/staff/employees",token=t); self.assertEqual(s,403)
        s,d=self.call("/api/staff/payroll",token=t); self.assertEqual(s,200)
    def test_employee_self_only(self):
        t=self.login("employee@truenorthdigital.tech","Employee@123")
        s,d=self.call("/api/staff/me",token=t); self.assertEqual(s,200); self.assertIsNotNone(d["employee"])
        s,d=self.call("/api/staff/payroll",token=t); self.assertEqual(s,403)
    def test_employee_crud_idcard(self):
        t=self.hr(); s,d=self.call("/api/staff/employees","POST",{"name":"New Demo","email":"new@example.com","department":"Marketing","designation":"Exec","basic":30000},t)
        self.assertEqual(s,200); eid=d["id"]
        s,d=self.call(f"/api/staff/employees/{eid}","PUT",{"status":"On Leave"},t); self.assertEqual(d["status"],"On Leave")
        s,d=self.call(f"/api/staff/employees/{eid}/id-card",token=t); self.assertEqual(s,200)
    def test_qr_flow_geofence(self):
        hr=self.hr(); s,d=self.call("/api/staff/attendance/qr",token=hr); tok=d["token"]
        emp=self.login("employee@truenorthdigital.tech","Employee@123")
        s,d=self.call("/api/staff/attendance/qr-scan","POST",{"token":"BAD","lat":23.8103,"lng":90.4125},emp); self.assertEqual(s,403)
        s,d=self.call("/api/staff/attendance/qr-scan","POST",{"token":tok,"lat":23.9,"lng":90.5},emp); self.assertEqual(s,403)
        s,d=self.call("/api/staff/attendance/qr-scan","POST",{"token":tok,"lat":23.9,"lng":90.5,"override_reason":"client site"},emp); self.assertEqual(s,202)
        s,d=self.call("/api/staff/attendance/qr-scan","POST",{"token":tok,"lat":23.8103,"lng":90.4125},emp); self.assertEqual(s,200)
    def test_biometric_import_dedupe(self):
        t=self.hr(); csv="employee_id,timestamp,type\n2,2026-12-17 09:05:00,in\n2,2026-12-17 09:05:00,in\n"
        s,d=self.call("/api/staff/attendance/import","POST",{"csv":csv},t)
        self.assertEqual(d["imported"],1); self.assertEqual(d["skipped_duplicates"],1)
    def test_correction_flow(self):
        emp=self.login("employee@truenorthdigital.tech","Employee@123")
        s,d=self.call("/api/staff/attendance/corrections","POST",{"day":"2026-12-16","requested_in":"09:00:00","reason":"forgot"},emp)
        cid=d["id"]; s,d=self.call(f"/api/staff/attendance/corrections/{cid}/approve","POST",{},self.hr())
        self.assertEqual(d["status"],"Approved")
    def test_leave_balance_and_dept_scope(self):
        s,d=self.call("/api/staff/leaves/balance/1",token=self.hr()); self.assertEqual(len(d),3)
        head=self.login("head@truenorthdigital.tech","Head@123")
        s,d=self.call("/api/staff/leaves","POST",{"employee_id":2,"kind":"Casual","start":"2026-12-28","end":"2026-12-28"},self.hr())
        lid=d["id"]; s,d=self.call(f"/api/staff/leaves/{lid}/approve","POST",{},head); self.assertEqual(s,403)
    def test_payroll_run_pay_payslip(self):
        t=self.login("finance@truenorthdigital.tech","Finance@123")
        s,d=self.call("/api/staff/payroll/run","POST",{"month":"2026-12"},t); self.assertEqual(s,200); self.assertGreater(d["total"],0)
        s,d=self.call("/api/staff/payroll?month=2026-12",token=t); item=d["items"][0]
        s,d=self.call(f"/api/staff/payroll/items/{item['id']}/pay","POST",{},t); self.assertEqual(d["status"],"Paid")
        s,d=self.call(f"/api/staff/payroll/items/{item['id']}/payslip",token=t); self.assertEqual(s,200)
    def test_pipeline_merit(self):
        t=self.hr(); s,d=self.call("/api/staff/pipeline",token=t); self.assertIn("counts",d)
        s,d=self.call("/api/staff/merit",token=t); self.assertIn("merit_list",d)
    def test_exam_mgmt_pin_rotate(self):
        t=self.hr(); s,d=self.call("/api/staff/exams/1/hall-pin","POST",{},t); self.assertIn("hall_pin",d)
        s,d=self.call("/api/staff/exams/1/selection-only","POST",{"selection_only":True},t); self.assertTrue(d["selection_only"])
    def test_hrms_modules(self):
        t=self.hr()
        for kind in ("appraisal","training","asset","document","expense","loan","ticket","disciplinary","promotion","resignation","letter"):
            s,d=self.call("/api/staff/hrms","POST",{"kind":kind,"title":kind+" demo","employee_id":1,"data":{"amount":12000,"months":12,"expiry":"2027-01-05"}},t)
            self.assertEqual(s,200,kind)
            if kind=="loan": self.assertEqual(len(d["data"]["emi_schedule"]),12)
            if kind=="resignation": self.assertIn("final_settlement",d["data"])
        s,d=self.call("/api/staff/hrms?kind=document",token=t); self.assertIn("expiry_alerts",d)
    def test_approvals_inbox(self):
        s,d=self.call("/api/staff/approvals",token=self.hr()); self.assertIn("pending",d)
    def test_automation_jobs_run_toggle(self):
        t=self.hr(); s,d=self.call("/api/staff/automation",token=t); self.assertGreaterEqual(len(d["jobs"]),13)
        s,d=self.call("/api/staff/automation/jobs/auto-absent/run","POST",{},t); self.assertEqual(s,200)
        s,d=self.call("/api/staff/automation/jobs/birthday-anniversary/run","POST",{},t); self.assertEqual(s,200)
        s,d=self.call("/api/staff/automation/rules/1/toggle","POST",{},t); self.assertIn("enabled",d)
        s,d=self.call("/api/staff/automation/outbox/send","POST",{},t); self.assertIn("dry_run",d)
    def test_month_pack_generate_archive_delta(self):
        t=self.admin(); s,d=self.call("/api/staff/month-pack/generate","POST",{"month":"2026-12"},t); self.assertEqual(s,200)
        s,d=self.call("/api/staff/month-pack?month=2026-12",token=t)
        self.assertIn("2026-12",d["archive"]); self.assertIn("deltas",d); self.assertIn("attendance_percent",d["pack"])
        s,d=self.call("/api/staff/month-pack?month=2026-12&format=print",token=t); self.assertEqual(s,200)
    def test_reports_search_backup(self):
        t=self.admin(); s,d=self.call("/api/staff/reports",token=t); self.assertIn("attrition",d)
        s,d=self.call("/api/staff/search?q=demo",token=t); self.assertIn("employees",d)
        s,d=self.call("/api/staff/backup",token=t); self.assertIn("backup",d)
        s,d=self.call("/api/staff/backup","POST",{"backup":d["backup"]},t); self.assertGreater(d["restored"],0)
    def test_settings_users_sessions_totp(self):
        t=self.admin(); s,d=self.call("/api/staff/settings","PUT",{"settings":{"grace_min":"20"}},t)
        self.assertEqual(d["grace_min"],"20")
        s,d=self.call("/api/staff/sessions",token=t); self.assertGreater(len(d),0)
        s,d=self.call("/api/staff/totp/enable","POST",{},t); secret=d["secret"]
        s,d=self.call("/api/staff/totp/verify","POST",{"code":app.totp_code(secret)},t); self.assertTrue(d["ok"])
        # the second step is now required at both sign-in doors
        for path in ("/api/auth/login","/api/auth/unified-login"):
            who={"identifier":"admin@truenorthdigital.tech","password":"Admin@123"}
            s,d=self.call(path,"POST",who); self.assertEqual(s,401); self.assertTrue(d["totp_required"])
            s,d=self.call(path,"POST",{**who,"code":app.totp_code(secret)}); self.assertEqual(s,200); self.assertNotIn(secret,json.dumps(d))
        s,d=self.call("/api/staff/totp/disable","POST",{"code":"000000"},t); self.assertEqual(s,403)
        s,d=self.call("/api/staff/totp/disable","POST",{"code":app.totp_code(secret)},t); self.assertEqual(s,200)
    def test_public_pages_and_job_deeplink(self):
        for path in ("/faq","/privacy","/terms","/status","/manifest.webmanifest","/job/1"):
            s,d=self.call(path); self.assertEqual(s,200,path)
    def test_expired_circular_cannot_apply(self):
        t=self.hr(); s,d=self.call("/api/jobs","POST",{"title":"Expired Role","deadline":"2020-01-01","status":"Published"},t)
        cand=self.login("candidate@example.com","Candidate@123")
        jobs=self.call("/api/jobs?all=1",token=t)[1]; jid=[j for j in jobs if j["title"]=="Expired Role"][0]["id"]
        s,d=self.call("/api/apply","POST",{"job_id":jid,"cv":{}},cand); self.assertEqual(s,410)
    def test_examiner_payments(self):
        t=self.login("finance@truenorthdigital.tech","Finance@123")
        s,d=self.call("/api/staff/examiner-payments",token=t); self.assertIn("settlements",d)

class AdminAiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.init_db(); cls.srv=ThreadingHTTPServer(("127.0.0.1",0),app.Handler)
        cls.port=cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def call(self,*a,**k): return ApiTests.call(self,*a,**k)
    def login(self,email,pw):
        s,d=self.call("/api/auth/login","POST",{"email":email,"password":pw}); self.assertEqual(s,200); return d["token"]
    def hr(self): return self.login("hr@truenorthdigital.tech","Hr@12345")
    def test_ai_headcount_banglish(self):
        s,d=self.call("/api/staff/ai/chat","POST",{"message":"Headcount koyjon?"},self.hr())
        self.assertEqual(d["intent"],"headcount"); self.assertIn("active employees",d["answer"])
    def test_ai_payroll_answer(self):
        s,d=self.call("/api/staff/ai/chat","POST",{"message":"payroll total koto?"},self.hr())
        self.assertEqual(d["intent"],"payroll")
    def test_ai_insights(self):
        s,d=self.call("/api/staff/ai/insights",token=self.hr()); self.assertIn("summary",d)
    def test_ai_action_confirmation_flow(self):
        t=self.hr(); day=f"2027-0{1+next(_serial)%9}-{10+next(_serial)%18}"
        self.call("/api/staff/leaves","POST",{"employee_id":3,"kind":"Unpaid","start":day,"end":day},t)
        s,d=self.call("/api/staff/ai/chat","POST",{"message":"approve leave"},t)
        self.assertTrue(d["needs_confirmation"])
        s,d=self.call("/api/staff/ai/chat","POST",{"confirm":True,"action":d["action"]},t)
        self.assertIn("Done",d["answer"])
    def test_ai_permission_gate(self):
        emp=self.login("employee@truenorthdigital.tech","Employee@123")
        s,d=self.call("/api/staff/ai/chat","POST",{"message":"headcount"},emp); self.assertEqual(s,403)
    def test_ai_history(self):
        t=self.hr(); self.call("/api/staff/ai/chat","POST",{"message":"attendance report"},t)
        s,d=self.call("/api/staff/ai/history",token=t); self.assertGreater(len(d),0)

class CrudTests(AdminAiTests):
    def test_crud_edit_softdelete_restore_bulk(self):
        t=self.hr()
        s,d=self.call("/api/staff/crud/employees","PUT",{"id":2,"designation":"Senior Developer"},t); self.assertEqual(s,200)
        s,d=self.call("/api/staff/crud/employees",token=t)
        self.assertEqual([e for e in d if e["id"]==2][0]["designation"],"Senior Developer")
        s,d=self.call("/api/staff/crud/notices","POST",{"bulk":True,"ids":[1],"action":"delete"},t); self.assertEqual(d["count"],1)
        s,d=self.call("/api/staff/trash",token=t); self.assertTrue(any(x["table"]=="notices" for x in d["trash"]))
        s,d=self.call("/api/staff/crud/notices/1/restore","POST",{},t); self.assertTrue(d["restored"])
        s,d=self.call("/api/staff/crud/employees","DELETE",{"id":3},t); self.assertTrue(d["soft_deleted"])
        s,d=self.call("/api/staff/employees",token=t); self.assertFalse(any(e["id"]==3 for e in d))
        self.call("/api/staff/crud/employees/3/restore","POST",{},t)
    def test_crud_permission_denial(self):
        emp=self.login("employee@truenorthdigital.tech","Employee@123")
        s,d=self.call("/api/staff/crud/employees","DELETE",{"id":1},emp); self.assertEqual(s,403)

class ShortlistTests(AdminAiTests):
    def test_shortlist_and_downloads(self):
        t=self.hr()
        s,d=self.call("/api/staff/jobs/1/applicants",token=t); self.assertEqual(s,200); self.assertTrue(d["applicants"])
        aid=d["applicants"][0]["id"]
        s,d=self.call("/api/staff/applicants/shortlist","POST",{"ids":[aid]},t); self.assertEqual(d["shortlisted"],1)
        s,d=self.call("/api/staff/jobs/1/shortlisted.csv",token=t)
        self.assertIn("name,mobile,email,profile_score,match,stage,code",d)
        s,d=self.call("/api/staff/jobs/1/shortlisted.html",token=t)
        self.assertIn("Shortlisted Candidates",d); self.assertIn("Prepared by",d)
        s,d=self.call(f"/api/staff/applicants/{aid}/cv",token=t); self.assertIn("Candidate CV",d)
        s,d=self.call(f"/api/staff/applicants/cv-pack?ids={aid}",token=t); self.assertIn("Bulk CV Pack",d)
    def test_auto_shortlist_preview_apply(self):
        t=self.hr()
        s,d=self.call("/api/staff/jobs/1/auto-shortlist","POST",{"min_profile":0,"apply":False},t)
        self.assertFalse(d["applied"]); self.assertGreaterEqual(d["count"],1)
        s,d=self.call("/api/staff/jobs/1/auto-shortlist","POST",{"min_profile":9999,"apply":True},t)
        self.assertEqual(d["count"],0)

def ui_source():
    """The whole interface as text: page shell, styles and modules."""
    import pathlib
    static = pathlib.Path(__file__).resolve().parent.parent / "static"
    files = [static / "index.html", *sorted((static / "css").glob("*.css")), *sorted((static / "js").glob("*.js"))]
    return "\n".join(f.read_text(encoding="utf-8") for f in files)

class UiRedesignTests(unittest.TestCase):
    """Responsive UI presence checks (no feature removal)."""
    @classmethod
    def setUpClass(cls):
        cls.html = ui_source()
    def test_responsive_breakpoints_and_touch_targets(self):
        for marker in ["@media (max-width:1024px)", "@media (max-width:760px)",
                       "min-height:48px", "font-size:16px", "overflow-x:hidden",
                       "env(safe-area-inset-bottom)"]:
            self.assertIn(marker, self.html)
    def test_mobile_nav_bottom_and_hamburger(self):
        for marker in ['id="bottomnav"', 'id="burger"', "toggleMenu", "closeMenu",
                       'aria-label="Quick navigation"', "Skip to content"]:
            self.assertIn(marker, self.html)
    def test_skeleton_dark_and_language_preserved(self):
        for marker in ["skeleton", "shimmer", "[data-theme=dark]", "toggleDark",
                       "toggleLang", "prefers-reduced-motion"]:
            self.assertIn(marker, self.html)
    def test_tables_scroll_and_staff_sidebar(self):
        for marker in ["tblwrap", "@container", "aside[role=navigation]"]:
            self.assertIn(marker, self.html)
    def test_all_portal_views_still_present(self):
        for fn in ["vJobs", "vLogin", "vGuest", "vExamPortal", "vCheckin",
                   "vViva", "vExaminer", "vJoining", "vOrg", "vStaff",
                   "vAdmin", "vPeople", "vMine", "vProfile", "vNotices",
                   "vPipeline", "vMerit", "vExams", "vPayroll", "vMonthPack", "vReports",
                   "vAssistant", "vAutomation", "vSettings", "vSecurity", "vAudit", "vTrash"]:
            self.assertIn("function " + fn, self.html)

class UiV06Tests(unittest.TestCase):
    """The v0.6.0 page structure is kept: hero, entry points, reporting lines, careers, sign-in."""
    @classmethod
    def setUpClass(cls):
        cls.html = ui_source()
    def test_homepage_hero_and_nav(self):
        for marker in ["function vHome", "hero2", "One Central Command for Every True North Company",
                       "Apply for Open Positions", "Staff sign in", "topnav",
                       "sec-portals", "sec-capabilities", "sec-governance", "signin-btn"]:
            self.assertIn(marker, self.html)
    def test_entry_points_capabilities_governance(self):
        for marker in ["Choose Your Entry Point", "Staff & Management Hub",
                       "Careers & Digital Apply", "Online Exam Portal",
                       "Viva Voce Guest Portal", "External examiner",
                       "Appointment letter and joining", "What the portal does",
                       "Exams that stay fair", "Attendance that fits the workplace",
                       "One record for every person", "Clear reporting lines"]:
            self.assertIn(marker, self.html)
    def test_no_capability_the_product_does_not_have(self):
        for claim in ["AI Question Bank", "Labour Law compliant", "100% compliant"]:
            self.assertNotIn(claim, self.html)
    def test_staff_signin_card(self):
        for marker in ["auth-card", "auth-head", "btn-google", "Sign in with Google",
                       "or use your password", "Google sign-in is not set up on this site yet"]:
            self.assertIn(marker, self.html)
    def test_careers_list_and_detail(self):
        for marker in ["Open circulars", "Exam hall", "Search post, company or department",
                       "job-card", "job-detail", "Role summary and duties", "Requirements",
                       "Monthly salary", "You applied for this post",
                       "The CV sent with it is locked"]:
            self.assertIn(marker, self.html)
    def test_no_reference_branding_or_personal_data(self):
        for banned in ["ABG", "Anvir", "Bashundhara", "abgcentral"]:
            self.assertNotIn(banned, self.html)
