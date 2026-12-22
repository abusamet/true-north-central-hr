"""v0.8.0: goals, feedback, pulse, skills, policies, checklists, rotation, offline clock-ins, interview clashes, MCP."""
import json, unittest, uuid
from datetime import date, datetime, timedelta

from tests.test_v07 import Live
from tnhr import growth

G = "/api/staff/growth/"


class GrowthTests(Live):
    def staff(self, *names):
        """Extra employee records, so group-size rules can be tested. Returns their ids."""
        for n in names: self.sql("INSERT INTO employees(name,department,status) VALUES(?,'Marketing','Active')", n)
        return [self.sql("SELECT id FROM employees WHERE name=?", n)[0]["id"] for n in names]

    def my_id(self, who): return self.call("/api/staff/home", token=self.tok(who))[1]["employee"]["id"]

    def test_everything_needs_staff_sign_in(self):
        cand = self.candidate("Outsider")[0]
        for p in ("goals", "kudos", "feedback", "pulse", "skills", "jobs", "policies", "tasks", "rotations"):
            self.assertEqual(self.call(G + p)[0], 401, p)
            self.assertEqual(self.call(G + p, token=cand)[0], 403, p)

    def test_goals_belong_to_the_person_or_their_manager(self):
        me, em, hr = self.my_id("employee"), self.tok("employee"), self.tok("hr"); other = self.staff("Goal Other")[0]
        s, d = self.call(G + "goals", "POST", {"title": "Close 10 deals", "target": 10, "unit": "deals"}, em); self.assertEqual(s, 200, d)
        self.assertEqual(self.call(G + "goals", "POST", {"title": "x", "employee_id": other}, em)[0], 403)
        self.assertEqual(self.call(f"{G}goals/{d['id']}", "POST", {"current": 10}, em)[1]["status"], "Done")
        s, o = self.call(G + "goals", "POST", {"title": "Other goal", "employee_id": other}, hr); self.assertEqual(s, 200)
        self.assertEqual({g["employee_id"] for g in self.call(G + "goals", token=em)[1]}, {me})
        self.assertEqual(self.call(f"{G}goals/{o['id']}", "POST", {"current": 1}, em)[0], 403)
        self.assertEqual(self.call(G + "goals", "POST", {"title": "x", "target": -1}, em)[0], 400)

    def test_kudos(self):
        em = self.tok("employee"); to = self.staff("Kudos Friend")[0]
        self.assertEqual(self.call(G + "kudos", "POST", {"to_id": self.my_id("employee"), "message": "me"}, em)[0], 400)
        s, d = self.call(G + "kudos", "POST", {"to_id": to, "message": "Thanks"}, em); self.assertEqual(s, 200)
        self.assertEqual(self.call(f"{G}kudos/{d['id']}", "DELETE", {}, em)[0], 200)

    def test_feedback_is_nameless_and_waits_for_three(self):
        hr, em, me = self.tok("hr"), self.tok("employee"), self.my_id("employee"); ids = self.staff("Rev A", "Rev B", "Rev C")
        self.assertEqual(self.call(G + "feedback", "POST", {"employee_id": me, "reviewer_ids": ids}, em)[0], 403)
        self.assertEqual(self.call(G + "feedback", "POST", {"employee_id": me, "reviewer_ids": ids + [me]}, hr)[1]["asked"], 3)
        fid = self.sql("SELECT id FROM feedback WHERE employee_id=?", me)[0]["id"]
        self.assertEqual(self.call(f"{G}feedback/{fid}", "POST", {"rating": 5, "strengths": "x"}, em)[0], 404)  # not the reviewer
        self.sql("UPDATE feedback SET status='Given',rating=4,strengths='Kind' WHERE employee_id=? AND reviewer_id<>?", me, ids[0])
        d = self.call(G + "feedback", token=em)[1]; self.assertEqual((d["mine"], d["mine_count"]), ([], 2)); self.assertNotIn("all", d)
        self.sql("UPDATE feedback SET status='Given',rating=4,strengths='Kind' WHERE employee_id=?", me)
        d = self.call(G + "feedback", token=em)[1]; self.assertEqual(len(d["mine"]), 3)
        self.assertEqual(set(d["mine"][0]), {"rating", "strengths", "improve"})

    def test_pulse_hides_small_groups_and_never_links_people(self):
        hr, em = self.tok("hr"), self.tok("employee")
        self.assertEqual(self.call(G + "pulse", "POST", {"question": "x"}, em)[0], 403)
        pid = self.call(G + "pulse", "POST", {"question": "My workload is fair"}, hr)[1]["id"]
        self.assertEqual(self.call(f"{G}pulse/{pid}", "POST", {"score": 4, "comment": "Fine"}, em)[0], 200)
        self.assertEqual(self.call(f"{G}pulse/{pid}", "POST", {"score": 1}, em)[0], 409)
        self.assertFalse(self.sql("SELECT * FROM audit WHERE action LIKE 'pulse.a%' OR (actor LIKE 'employee%' AND action LIKE 'pulse%')"))
        self.assertNotIn("employee_id", self.sql("SELECT * FROM pulse_answers")[0])
        get = lambda: next(x for x in self.call(G + "pulse", token=hr)[1] if x["id"] == pid)  # noqa: E731
        for k in range(growth.PULSE_MIN_GROUP - 2):
            self.sql("INSERT INTO pulse_voters VALUES(?,?)", pid, 9000 + k); self.sql("INSERT INTO pulse_answers(survey_id,score) VALUES(?,4)", pid)
        self.assertNotIn("average", get())  # still open
        self.call(f"{G}pulse/{pid}/close", "POST", {}, hr); self.assertNotIn("average", get())  # closed with four answers
        self.sql("INSERT INTO pulse_voters VALUES(?,9100)", pid); self.sql("INSERT INTO pulse_answers(survey_id,score) VALUES(?,4)", pid)
        self.assertEqual(get()["average"], 4); self.assertEqual(get()["comments"], ["Fine"])
        mine = next(x for x in self.call(G + "pulse", token=em)[1] if x["id"] == pid); self.assertNotIn("comments", mine)

    def test_skills_match_internal_jobs(self):
        self.assertEqual(growth.find_skills("Needs MS Excel and C++, not Javascripting", [{"name": "Microsoft Excel", "aliases": "Excel, MS Excel"}, {"name": "C++"}, {"name": "JavaScript"}]), ["Microsoft Excel", "C++"])
        hr, em = self.tok("hr"), self.tok("employee")
        self.assertEqual(self.call(G + "skills", "POST", {"name": "Zed"}, em)[0], 403)
        self.assertGreater(self.call(G + "skills/common", "POST", {}, hr)[1]["added"], 5); self.assertEqual(self.call(G + "skills/common", "POST", {}, hr)[0], 409)
        self.sql("UPDATE jobs SET requirements='Sales, SEO' WHERE id=1")
        self.call(G + "skills/mine", "POST", {"levels": {"SEO": 2, "Made up": 3}}, em)
        self.assertEqual([x["skill"] for x in self.call(G + "skills", token=em)[1]["mine"]], ["SEO"])
        j = next(x for x in self.call(G + "jobs", token=em)[1]["jobs"] if x["id"] == 1)
        self.assertEqual((j["have"], "Sales" in j["gaps"]), (["SEO"], True)); self.assertNotIn("interest", self.call(G + "jobs", token=em)[1])
        self.assertEqual(self.call(G + "jobs/1", "POST", {}, em)[0], 200); self.assertEqual(self.call(G + "jobs/1", "POST", {}, em)[0], 409)
        self.assertEqual(self.call(G + "jobs", token=hr)[1]["interest"][0]["job_id"], 1)

    def test_policy_confirmation_keeps_the_document_hash(self):
        hr, em = self.tok("hr"), self.tok("employee"); name = self.call("/api/staff/home", token=em)[1]["employee"]["name"]
        self.assertEqual(self.call(G + "policies", "POST", {"title": "x", "body": "y"}, em)[0], 403)
        pid = self.call(G + "policies", "POST", {"title": "Leave policy", "body": "Text"}, hr)[1]["id"]
        self.assertEqual(self.call(f"{G}policies/{pid}", "POST", {"name": "Wrong"}, em)[0], 400)
        self.assertEqual(self.call(f"{G}policies/{pid}", "POST", {"name": name}, em)[0], 200); self.assertEqual(self.call(f"{G}policies/{pid}", "POST", {"name": name}, em)[0], 409)
        p = self.call(G + "policies", token=em)[1]["policies"][0]; self.assertTrue(p["my_ack"])
        self.assertEqual(self.call(f"{G}policies/{pid}/acks", token=hr)[1][0]["sha256"], p["sha256"]); self.assertEqual(self.call(f"{G}policies/{pid}/acks", token=em)[0], 403)

    def test_checklist(self):
        hr, me = self.tok("hr"), self.my_id("employee")
        self.assertEqual(self.call(G + "tasks", "POST", {"employee_id": me, "phase": "Joining"}, self.tok("employee"))[0], 403)
        self.assertEqual(self.call(G + "tasks", "POST", {"employee_id": me, "phase": "Joining"}, hr)[0], 200); self.assertEqual(self.call(G + "tasks", "POST", {"employee_id": me, "phase": "Joining"}, hr)[0], 409)
        t = self.call(G + "tasks", token=hr)[1]; self.assertEqual(len(t), len(growth.CHECKLISTS["Joining"]))
        self.assertTrue(self.call(f"{G}tasks/{t[0]['id']}", "POST", {}, hr)[1]["done"]); self.assertFalse(self.call(f"{G}tasks/{t[0]['id']}", "POST", {}, hr)[1]["done"])

    def test_rotation_changes_the_shift_by_day(self):
        r = {"start_date": "2026-12-01", "days_each": 7, "shift_ids": "1,2"}
        self.assertEqual([growth.rotation_shift(r, d) for d in ("2026-11-20", "2026-12-01", "2026-12-07", "2026-12-08", "2026-12-15")], [1, 1, 1, 2, 1])
        hr = self.tok("hr"); eid = self.staff("Rota Person")[0]
        a = self.call("/api/staff/shifts", "POST", {"name": "Day", "start": "09:00", "end": "17:00"}, hr)[1]["id"]; b = self.call("/api/staff/shifts", "POST", {"name": "Noon", "start": "13:00", "end": "21:00"}, hr)[1]["id"]
        self.assertEqual(self.call(G + "rotations", "POST", {"name": "One", "shift_ids": [a]}, hr)[0], 400)
        rid = self.call(G + "rotations", "POST", {"name": "Two", "shift_ids": [a, b], "days_each": 1, "start_date": "2026-12-01"}, hr)[1]["id"]
        self.assertEqual(self.call(f"{G}rotations/{rid}/assign", "POST", {"employee_id": eid}, hr)[1]["people"], 1)
        late = []
        for d in ("2026-12-01", "2026-12-02"):  # the same 13:00 arrival is late on the day shift and on time at noon
            s, x = self.call("/api/staff/attendance/mark", "POST", {"employee_id": eid, "day": d, "action": "in", "time": "13:00"}, hr); self.assertEqual(s, 200, x)
            late.append(self.sql("SELECT late_min FROM attendance WHERE employee_id=? AND day=?", eid, d)[0]["late_min"])
        self.assertGreater(late[0], 0); self.assertEqual(late[1], 0)

    def test_offline_clock_in_is_sent_once_and_needs_hr(self):
        em, me = self.tok("employee"), self.my_id("employee"); at = (datetime.now() - timedelta(days=2)).replace(hour=9, minute=2, second=0)
        p = {"id": str(uuid.uuid4()), "at": at.isoformat(timespec="seconds"), "action": "in"}
        self.assertEqual(self.call(G + "offline-punch", "POST", p, em)[1]["status"], "Pending"); self.assertTrue(self.call(G + "offline-punch", "POST", p, em)[1]["repeated"])
        rows = self.sql("SELECT * FROM attendance_corrections WHERE client_id=?", p["id"]); self.assertEqual(len(rows), 1); self.assertIn("without internet", rows[0]["reason"])
        self.assertFalse(self.sql("SELECT id FROM attendance WHERE employee_id=? AND day=?", me, at.date().isoformat()))
        for days in (9, -1): self.assertEqual(self.call(G + "offline-punch", "POST", {**p, "id": str(uuid.uuid4()), "at": (datetime.now() - timedelta(days=days)).isoformat()}, em)[0], 422)
        self.assertEqual(self.call(f"/api/staff/attendance/corrections/{rows[0]['id']}/approve", "POST", {}, self.tok("hr"))[0], 200)
        self.assertEqual(self.sql("SELECT check_in FROM attendance WHERE employee_id=? AND day=?", me, at.date().isoformat())[0]["check_in"][:5], "09:02")

    def test_interview_clash_is_reported_and_can_be_confirmed(self):
        hr = self.tok("hr"); _, a, _ = self.candidate("ClashA"); _, b, _ = self.candidate("ClashB")
        day = (date.today() + timedelta(days=5)).isoformat(); book = lambda r, tm, panel, **k: self.call("/api/admin/interviews", "POST", {"application_id": r["id"], "at": f"{day}T{tm}", "venue": "HQ", "panel": panel, **k}, hr)  # noqa: E731
        self.assertEqual(book(a, "10:00", "Rahim, Karim")[0], 200)
        s, d = book(b, "10:30", "karim"); self.assertEqual(s, 409); self.assertEqual(len(d["clashes"]), 1)
        self.assertEqual(book(b, "11:00", "karim")[0], 200); self.assertEqual(book(b, "10:30", "karim", allow_clash=True)[0], 200)


class McpTests(Live):
    def key(self, *scopes): return self.call("/api/staff/api-keys", "POST", {"name": "AI", "scopes": list(scopes)}, self.tok("admin"))[1]["api_key"]

    def rpc(self, key, method, params=None, modern=True, version="2026-07-28", rid=1, **headers):
        params = dict(params or {}); h = {"X-API-Key": key} if key else {}
        if modern:
            params["_meta"] = {"io.modelcontextprotocol/protocolVersion": version, "io.modelcontextprotocol/clientCapabilities": {}}
            h |= {"MCP-Protocol-Version": version, "Mcp-Method": method} | ({"Mcp-Name": params["name"]} if "name" in params else {})
        s, b, _ = self.raw("/mcp", "POST", {"jsonrpc": "2.0", "method": method, "params": params, **({"id": rid} if rid else {})}, headers={**h, **{k.replace("_", "-"): v for k, v in headers.items()}})
        return s, json.loads(b) if b else None

    def test_needs_a_key_and_the_right_origin(self):
        self.assertEqual(self.rpc(None, "tools/list")[0], 401); self.assertEqual(self.rpc("tnk_wrong", "tools/list")[0], 401)
        self.assertEqual(self.rpc(self.key("jobs"), "tools/list", Origin="https://evil.example")[0], 403)
        self.assertEqual(self.raw("/mcp")[0], 405)

    def test_current_revision(self):
        k = self.key("jobs", "employees")
        s, d = self.rpc(k, "server/discover"); self.assertEqual(s, 200); self.assertIn("2026-07-28", d["result"]["supportedVersions"]); self.assertEqual(d["result"]["resultType"], "complete")
        tools = self.rpc(k, "tools/list")[1]["result"]; self.assertEqual([t["name"] for t in tools["tools"]], ["list_jobs", "list_employees"]); self.assertEqual(tools["cacheScope"], "private")
        s, d = self.rpc(k, "tools/call", {"name": "list_employees", "arguments": {"limit": 1}}); r = d["result"]["structuredContent"]
        self.assertEqual(len(r["data"]), 1); self.assertFalse({"basic", "bank", "bank_account"} & set(r["data"][0])); self.assertTrue(self.sql("SELECT * FROM audit WHERE action='mcp.read'"))
        self.assertEqual(self.rpc(k, "tools/call", {"name": "list_leaves"})[1]["error"]["code"], -32602)
        self.assertEqual((lambda x: (x[0], x[1]["error"]["code"]))(self.rpc(k, "tools/delete")), (404, -32601))
        self.assertEqual((lambda x: (x[0], x[1]["error"]["code"]))(self.rpc(k, "tools/list", version="1900-01-01")), (400, -32022))
        self.assertEqual((lambda x: (x[0], x[1]["error"]["code"]))(self.rpc(k, "tools/list", Mcp_Method="tools/call")), (400, -32020))

    def test_older_clients_still_connect(self):
        k = self.key("jobs")
        self.assertEqual(self.rpc(k, "initialize", {"protocolVersion": "2025-06-18"}, modern=False)[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(self.rpc(k, "notifications/initialized", modern=False, rid=None), (202, None))
        self.assertEqual(len(self.rpc(k, "tools/list", modern=False)[1]["result"]["tools"]), 1)

    def test_auto_shortlist_counts_only_people_it_moved(self):
        hr = self.tok("hr"); ask = {"min_profile": 0, "min_match": 0}
        s, d = self.call("/api/staff/jobs/1/auto-shortlist", "POST", ask, hr); self.assertEqual(s, 200); self.assertTrue(d["preview"])
        s, r = self.call("/api/staff/jobs/1/auto-shortlist", "POST", {**ask, "apply": True}, hr)
        self.assertEqual(r["count"], sum(x["will_move"] for x in d["preview"]))
        s, r = self.call("/api/staff/jobs/1/auto-shortlist", "POST", {**ask, "apply": True}, hr); self.assertEqual(r["count"], 0)

    def test_panel_codes_never_collide(self):
        from unittest.mock import patch
        hr = self.tok("hr"); seq = iter([5, 5, 6] + [7] * 9)
        with patch("tnhr.routes_public.secrets.randbelow", side_effect=lambda n: next(seq)):
            got = [self.call("/api/admin/panelists", "POST", {"name": f"P{i}"}, hr) for i in (1, 2)]
        self.assertEqual([g[0] for g in got], [200, 200]); self.assertNotEqual(got[0][1]["code"], got[1][1]["code"])


if __name__ == "__main__":
    unittest.main()
