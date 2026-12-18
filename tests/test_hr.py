import json, os, sys, tempfile, threading, time, unittest, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["TNHR_DB"] = os.path.join(tempfile.mkdtemp(), "test.sqlite3")
import app
from http.server import ThreadingHTTPServer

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
        t=self.login("candidate@example.com","Candidate@123")
        s,d=self.call("/api/exams/1/start","POST",{},t); self.assertEqual(s,200)
        self.assertNotIn("answer",d["questions"][0])
        answers={"0":"Admit card","1":"Key Performance Indicator","2":"Contact and reschedule once","3":"Better updates."}
        s,d=self.call("/api/exams/1/submit","POST",{"attempt_id":d["attempt_id"],"answers":answers,"tab_switches":2},t)
        self.assertEqual(d["mcq_score"],15.0)
    def test_exam_double_submit(self):
        t=self.login("candidate@example.com","Candidate@123")
        s,d=self.call("/api/exams/1/start","POST",{},t); aid=d["attempt_id"]
        self.call("/api/exams/1/submit","POST",{"attempt_id":aid,"answers":{}},t)
        s,d=self.call("/api/exams/1/submit","POST",{"attempt_id":aid,"answers":{}},t); self.assertEqual(s,409)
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
        s,d=self.call("/api/employees"); self.assertGreaterEqual(len(d),3)
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,d=self.call("/api/payroll",token=t); self.assertIn("net",d[0]["pay"])
    def test_attendance(self):
        s,d=self.call("/api/attendance","POST",{"employee_id":1,"action":"in"}); self.assertEqual(s,200)
        s,d=self.call("/api/attendance","POST",{"employee_id":1,"action":"out"}); self.assertEqual(s,200)
    def test_leave_flow(self):
        s,d=self.call("/api/leaves","POST",{"employee_id":1,"kind":"Casual","start":"2026-12-24","end":"2026-12-25","reason":"Family"})
        self.assertEqual(d["days"],2)
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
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
          "portfolio":"example.com","expected_salary":40000,"joining":"Immediate","career_objective":"Grow"}
    def test_strength_empty(self):
        s=app.profile_strength({}); self.assertEqual(s["score"],0); self.assertFalse(s["blocks_applying"])
    def test_strength_full_100(self): self.assertEqual(app.profile_strength(self.FULL)["score"],100)
    def test_strength_categories_sum(self):
        s=app.profile_strength(self.FULL)
        self.assertEqual(sum(v["score"] for v in s["categories"].values()),100)
        self.assertEqual(set(s["categories"]),{"Personal","Education","Work","Training","Social","Career"})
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
        t=self.login("candidate@example.com","Candidate@123")
        s,d=self.call("/api/exams/1/start","POST",{},t)
        self.call("/api/exams/1/submit","POST",{"attempt_id":d["attempt_id"],
            "answers":{"0":"Admit card","3":"Improve updates."}},t)
        s,d=self.call("/api/guest/written-status","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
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
        s,d=self.call("/api/joining/access","POST",{"token":d["token"]})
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

if __name__=="__main__":
    unittest.main()
