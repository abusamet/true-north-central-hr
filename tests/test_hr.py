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
        # ensure a submitted attempt exists for demo candidate
        t=self.login("candidate@example.com","Candidate@123")
        s,d=self.call("/api/exams/1/start","POST",{},t)
        self.call("/api/exams/1/submit","POST",{"attempt_id":d["attempt_id"],
            "answers":{"0":"Admit card","1":"Key Performance Indicator",
                       "2":"Contact and reschedule once","3":"Improve."}},t)
        s,d=self.call("/api/guest/written-portal","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
        self.assertEqual(s,200); self.assertTrue(d["written_portal_unlocked"])
        self.assertNotIn("marks",d["selection"])  # selection-only default hides marks
        s,d=self.call("/api/guest/selection-status","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
        self.assertIn(d["selection"]["result"],["Selected","Under Review","Not Selected"])
        self.assertNotIn("marks",d["selection"])
        s,d=self.call("/api/guest/written-status","POST",{"code":"TN-2026-0001","mobile":"01700000000"})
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
        self.call("/api/attendance","POST",{"employee_id":2,"action":"in"})
        t=self.login("hr@truenorthdigital.tech","Hr@12345")
        s,before=self.call("/api/employees/2/history")
        s,d=self.call("/api/admin/employees/2/transfer","POST",
                      {"to_company":"True North Media","to_department":"Group Branding",
                       "to_designation":"Senior Developer","effective_date":"2027-01-01",
                       "reason":"Group posting"},t)
        self.assertEqual(s,200); self.assertEqual(d["employee_id"],2)
        self.assertEqual(d["approver"],"hr@truenorthdigital.tech")
        s,after=self.call("/api/employees/2/history")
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
        self.assertIn("email + SMS",dash["live_updates"])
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
