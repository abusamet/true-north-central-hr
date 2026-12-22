"""Growth endpoints (/api/staff/growth/*): goals, feedback, recognition, pulse surveys, skills and internal
jobs, policies to acknowledge, joining/leaving checklists, shift rotation and offline clock-ins."""
from __future__ import annotations
import hashlib, re, secrets
from datetime import date, datetime

from .core import geofence_check
from .security import HR_ROLES
from .storage import audit, get_setting, one, rows
from .validation import check_date, clean
from .web import FriendlyError

PULSE_MIN_GROUP = 5      # results of a survey stay hidden below this many answers
FEEDBACK_MIN_GROUP = 3   # the person reads colleague feedback only after this many answers
CHECKLISTS = {
    "Joining": [("IT", "Create work email and accounts"), ("IT", "Hand over computer and devices"), ("HR", "Issue ID card and attendance access"),
                ("HR", "Collect signed appointment letter"), ("Manager", "Introduce the team and first-week plan")],
    "Leaving": [("IT", "Close email and all accounts"), ("IT", "Take back computer and devices"), ("HR", "Take back ID card and attendance access"),
                ("Finance", "Settle loans, advances and expenses"), ("Manager", "Complete the handover of work")]}
COMMON_SKILLS = ["Communication", "Microsoft Excel", "Microsoft Word", "PowerPoint", "Data analysis", "Accounting", "Recruitment", "Payroll", "Customer service",
                 "Sales", "Digital marketing", "SEO", "Graphic design", "Content writing", "Project management", "Leadership", "Python", "JavaScript", "SQL", "Networking"]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")

def find_skills(text: str, taxonomy: list[dict]) -> list[str]:
    """Skills named in a text, by whole words. ``aliases`` is a comma-separated list of other spellings."""
    found = []
    for s in taxonomy:
        words = [s["name"], *str(s.get("aliases") or "").split(",")]
        if any(w.strip() and re.search(rf"(?<!\w){re.escape(w.strip())}(?!\w)", text or "", re.I) for w in words): found.append(s["name"])
    return found

def rotation_shift(rotation: dict, day: str) -> int | None:
    """Shift id for a day: the listed shifts take turns, each for ``days_each`` days, from ``start_date``."""
    ids = [int(x) for x in str(rotation.get("shift_ids") or "").split(",") if x.strip().isdigit()]
    if not ids: return None
    gone = (date.fromisoformat(day) - date.fromisoformat(rotation["start_date"])).days
    return ids[(gone // max(1, int(rotation["days_each"]))) % len(ids)] if gone >= 0 else ids[0]


class GrowthRoutes:
    def growth(self, method, path, c, u, me, data) -> bool:
        """Dispatch one request. Every branch checks who may act; ``me`` is the caller's employee record or None."""
        J = lambda obj, code=200: (self.send_json(obj, code), True)[1]  # noqa: E731
        is_hr, head = u["role"] in HR_ROLES, u["role"] == "Dept Head"
        part, _, rest = path[len("/api/staff/growth/"):].partition("/")
        num = int(rest.split("/")[0]) if rest.split("/")[0].isdigit() else None
        act = rest.split("/")[1] if "/" in rest else ""
        post = method == "POST"

        def mine() -> dict:
            if not me: raise FriendlyError("No employee record is linked to your account")
            return me
        def hr_only() -> None:
            if not is_hr: raise FriendlyError("HR only", 403)
        def person(eid) -> dict:
            e = one(c, "SELECT id,name,department FROM employees WHERE id=? AND deleted_at IS NULL", (eid,))
            if not e: raise FriendlyError("Employee not found", 404)
            return e
        def manages(e) -> bool: return is_hr or (head and e["department"] == (u.get("department") or ""))
        def text(key, label, limit=300) -> str:
            v = clean(data.get(key), limit)
            if not v: raise FriendlyError(f"{label} is required")
            return v
        def done(action, detail="", **out) -> bool:
            audit(c, u["email"], action, str(detail)[:200]); c.commit(); return J({"ok": True, **out})
        scope = "(? OR e.id=? OR (? AND e.department=?))"
        who = (is_hr, me["id"] if me else 0, head, u.get("department") or "")

        if part == "people":
            return J(rows(c, "SELECT id,name,designation,department FROM employees WHERE deleted_at IS NULL AND COALESCE(status,'Active')='Active' ORDER BY name"))

        # ----- goals -----
        if part == "goals":
            if method == "GET":
                return J(rows(c, f"SELECT g.*,e.name FROM goals g JOIN employees e ON e.id=g.employee_id WHERE g.deleted_at IS NULL AND e.deleted_at IS NULL AND {scope} ORDER BY g.status='Done',g.due LIMIT 500", who))
            if num is None:
                e = person(data.get("employee_id") or mine()["id"])
                if not manages(e) and not (me and me["id"] == e["id"]): raise FriendlyError("You can set goals for yourself or your team", 403)
                target = float(data.get("target") or 100)
                if not 0 < target < 1e12: raise FriendlyError("The target must be more than zero")
                cur = c.execute("INSERT INTO goals(employee_id,title,target,current,unit,due,status,created_by,created) VALUES(?,?,?,0,?,?,'Open',?,?)",
                                (e["id"], text("title", "A goal"), target, clean(data.get("unit") or "%", 20), check_date(data.get("due")), u["email"], _now()))
                return done("goal.create", cur.lastrowid, id=cur.lastrowid)
            g = one(c, "SELECT g.*,e.department FROM goals g JOIN employees e ON e.id=g.employee_id WHERE g.id=? AND g.deleted_at IS NULL", (num,))
            if not g: raise FriendlyError("Not found", 404)
            if not manages(g) and not (me and me["id"] == g["employee_id"]): raise FriendlyError("You cannot change this goal", 403)
            if method == "DELETE":
                c.execute("UPDATE goals SET deleted_at=? WHERE id=?", (_now(), num)); return done("goal.delete", num)
            now_at = float(data.get("current") or 0)
            if not 0 <= now_at < 1e12: raise FriendlyError("Progress cannot be negative")
            status = "Done" if now_at >= g["target"] else "Open"
            c.execute("UPDATE goals SET current=?,note=?,status=?,updated=? WHERE id=?", (now_at, clean(data.get("note"), 500), status, _now(), num))
            return done("goal.update", num, status=status)

        # ----- recognition -----
        if part == "kudos":
            if method == "GET":
                return J([{**k, "can_delete": is_hr or bool(me and me["id"] == k["from_id"])} for k in rows(c,
                    "SELECT k.*,a.name from_name,b.name to_name FROM kudos k JOIN employees a ON a.id=k.from_id JOIN employees b ON b.id=k.to_id WHERE k.deleted_at IS NULL ORDER BY k.id DESC LIMIT 100")])
            if method == "DELETE":
                k = one(c, "SELECT * FROM kudos WHERE id=? AND deleted_at IS NULL", (num,))
                if not k: raise FriendlyError("Not found", 404)
                if not is_hr and not (me and me["id"] == k["from_id"]): raise FriendlyError("You cannot delete this", 403)
                c.execute("UPDATE kudos SET deleted_at=? WHERE id=?", (_now(), num)); return done("kudos.delete", num)
            to = person(data.get("to_id"))
            if to["id"] == mine()["id"]: raise FriendlyError("Choose a colleague, not yourself")
            cur = c.execute("INSERT INTO kudos(from_id,to_id,message,created) VALUES(?,?,?,?)", (me["id"], to["id"], text("message", "A message", 400), _now()))
            return done("kudos.create", cur.lastrowid, id=cur.lastrowid)

        # ----- 360 feedback -----
        if part == "feedback":
            if method == "GET":
                todo = rows(c, "SELECT f.id,e.name,f.due FROM feedback f JOIN employees e ON e.id=f.employee_id WHERE f.reviewer_id=? AND f.status='Asked' ORDER BY f.id", (me["id"],)) if me else []
                got = rows(c, "SELECT rating,strengths,improve FROM feedback WHERE employee_id=? AND status='Given'", (me["id"],)) if me else []
                secrets.SystemRandom().shuffle(got)
                out = {"to_give": todo, "mine": got if len(got) >= FEEDBACK_MIN_GROUP else [], "mine_count": len(got), "minimum": FEEDBACK_MIN_GROUP}
                if is_hr: out["all"] = rows(c, "SELECT f.*,e.name,r.name reviewer FROM feedback f JOIN employees e ON e.id=f.employee_id JOIN employees r ON r.id=f.reviewer_id ORDER BY f.id DESC LIMIT 300")
                return J(out)
            if num is None:
                hr_only(); e, n = person(data.get("employee_id")), 0
                for rid in {int(x) for x in data.get("reviewer_ids") or []} - {e["id"]}:
                    person(rid)
                    if one(c, "SELECT id FROM feedback WHERE employee_id=? AND reviewer_id=? AND status='Asked'", (e["id"], rid)): continue
                    c.execute("INSERT INTO feedback(employee_id,reviewer_id,due,status,created) VALUES(?,?,?,'Asked',?)", (e["id"], rid, check_date(data.get("due")), _now())); n += 1
                if not n: raise FriendlyError("Choose at least one colleague who has not been asked yet")
                return done("feedback.ask", f"{e['id']} x{n}", asked=n)
            f = one(c, "SELECT * FROM feedback WHERE id=?", (num,))
            if not f or f["reviewer_id"] != mine()["id"]: raise FriendlyError("Not found", 404)
            if f["status"] != "Asked": raise FriendlyError("You have already sent this feedback", 409)
            rating = int(data.get("rating") or 0)
            if not 1 <= rating <= 5: raise FriendlyError("Choose a rating from 1 to 5")
            c.execute("UPDATE feedback SET rating=?,strengths=?,improve=?,status='Given',given=? WHERE id=?", (rating, text("strengths", "What goes well", 1500), clean(data.get("improve"), 1500), _now(), num))
            return done("feedback.give", num)

        # ----- pulse surveys: who answered and what was said are stored apart, with no time or order linking them -----
        if part == "pulse":
            if method == "GET":
                out = []
                for s in rows(c, "SELECT * FROM pulse_surveys ORDER BY id DESC LIMIT 30"):
                    n = one(c, "SELECT COUNT(*) n FROM pulse_voters WHERE survey_id=?", (s["id"],))["n"]
                    s |= {"answers": n, "minimum": PULSE_MIN_GROUP, "answered": bool(me and one(c, "SELECT 1 x FROM pulse_voters WHERE survey_id=? AND employee_id=?", (s["id"], me["id"])))}
                    if s["status"] == "Closed" and n >= PULSE_MIN_GROUP:
                        a = rows(c, "SELECT score,comment FROM pulse_answers WHERE survey_id=? ORDER BY id", (s["id"],))
                        s["average"] = round(sum(x["score"] for x in a) / len(a), 2)
                        s["spread"] = [sum(1 for x in a if x["score"] == k) for k in range(1, 6)]
                        if is_hr: s["comments"] = [x["comment"] for x in a if x["comment"]]
                    out.append(s)
                return J(out)
            if num is None:
                hr_only(); cur = c.execute("INSERT INTO pulse_surveys(question,status,created_by,created) VALUES(?,'Open',?,?)", (text("question", "A question"), u["email"], _now()))
                return done("pulse.create", cur.lastrowid, id=cur.lastrowid)
            s = one(c, "SELECT * FROM pulse_surveys WHERE id=?", (num,))
            if not s: raise FriendlyError("Not found", 404)
            if act == "close":
                hr_only(); c.execute("UPDATE pulse_surveys SET status='Closed' WHERE id=?", (num,)); return done("pulse.close", num)
            if s["status"] != "Open": raise FriendlyError("This survey is closed", 409)
            score = int(data.get("score") or 0)
            if not 1 <= score <= 5: raise FriendlyError("Choose a score from 1 to 5")
            if not c.execute("INSERT OR IGNORE INTO pulse_voters(survey_id,employee_id) VALUES(?,?)", (num, mine()["id"])).rowcount: raise FriendlyError("You have already answered", 409)
            c.execute("INSERT INTO pulse_answers(id,survey_id,score,comment) VALUES(?,?,?,?)", (secrets.randbelow(2 ** 62), num, score, clean(data.get("comment"), 600)))
            c.commit(); return J({"ok": True})  # not written to the audit log, which would show who answered when

        # ----- skills and internal jobs -----
        if part == "skills":
            if method == "GET":
                own = rows(c, "SELECT skill,level FROM employee_skills WHERE employee_id=? ORDER BY skill", (me["id"],)) if me else []
                out = {"skills": rows(c, "SELECT * FROM skills ORDER BY name"), "mine": own}
                if is_hr: out["coverage"] = rows(c, "SELECT s.skill,COUNT(*) people,ROUND(AVG(s.level),1) level FROM employee_skills s JOIN employees e ON e.id=s.employee_id WHERE e.deleted_at IS NULL GROUP BY s.skill ORDER BY people DESC,s.skill")
                return J(out)
            if rest == "mine":
                levels = {k: int(v) for k, v in (data.get("levels") or {}).items() if str(v) in ("1", "2", "3")}
                known = {r["name"] for r in rows(c, "SELECT name FROM skills")}
                c.execute("DELETE FROM employee_skills WHERE employee_id=?", (mine()["id"],))
                c.executemany("INSERT INTO employee_skills(employee_id,skill,level) VALUES(?,?,?)", [(me["id"], k, v) for k, v in levels.items() if k in known])
                return done("skills.self_update", len(levels))
            hr_only()
            if method == "DELETE":
                s = one(c, "SELECT name FROM skills WHERE id=?", (num,))
                if s and one(c, "SELECT 1 x FROM employee_skills WHERE skill=?", (s["name"],)): raise FriendlyError("People have this skill on their record, so it cannot be deleted", 409)
                c.execute("DELETE FROM skills WHERE id=?", (num,)); return done("skills.delete", num)
            names = COMMON_SKILLS if rest == "common" else [text("name", "A skill name", 60)]
            n = sum(c.execute("INSERT OR IGNORE INTO skills(name,aliases) VALUES(?,?)", (x, "" if rest == "common" else clean(data.get("aliases"), 200))).rowcount for x in names)
            if not n: raise FriendlyError("This skill is already in the list", 409)
            return done("skills.add", n, added=n)
        if part == "jobs":
            if post:
                j = one(c, "SELECT id FROM jobs WHERE id=? AND status='Published' AND deleted_at IS NULL AND deadline>=?", (num, date.today().isoformat()))
                if not j: raise FriendlyError("This job is not open", 404)
                if not c.execute("INSERT OR IGNORE INTO job_interest(job_id,employee_id,note,created) VALUES(?,?,?,?)", (num, mine()["id"], clean(data.get("note"), 500), _now())).rowcount:
                    raise FriendlyError("You have already told HR about this job", 409)
                return done("job.interest", num)
            tax = rows(c, "SELECT * FROM skills"); own = {r["skill"] for r in rows(c, "SELECT skill FROM employee_skills WHERE employee_id=?", (me["id"],))} if me else set()
            sent = {r["job_id"] for r in rows(c, "SELECT job_id FROM job_interest WHERE employee_id=?", (me["id"],))} if me else set()
            out = []
            for j in rows(c, "SELECT id,title,company,department,location,deadline,description,requirements FROM jobs WHERE status='Published' AND deleted_at IS NULL AND deadline>=? ORDER BY deadline", (date.today().isoformat(),)):
                need = find_skills(f"{j['title']} {j.pop('description')} {j.pop('requirements')}", tax)
                have = [s for s in need if s in own]
                out.append({**j, "needs": need, "have": have, "gaps": [s for s in need if s not in own], "match": round(100 * len(have) / len(need)) if need else None, "sent": j["id"] in sent})
            res = {"jobs": sorted(out, key=lambda j: -(j["match"] or 0))}
            if is_hr: res["interest"] = rows(c, "SELECT i.*,e.name,e.department,j.title FROM job_interest i JOIN employees e ON e.id=i.employee_id JOIN jobs j ON j.id=i.job_id ORDER BY i.created DESC LIMIT 200")
            return J(res)

        # ----- policies people confirm they have read -----
        if part == "policies":
            if method == "GET" and not act:
                staff = one(c, "SELECT COUNT(*) n FROM employees WHERE deleted_at IS NULL AND COALESCE(status,'Active')='Active'")["n"]
                out = rows(c, "SELECT p.*,(SELECT at FROM policy_acks a WHERE a.policy_id=p.id AND a.employee_id=?) my_ack,(SELECT COUNT(*) FROM policy_acks a WHERE a.policy_id=p.id) acks FROM policies p WHERE p.deleted_at IS NULL ORDER BY p.id DESC", (me["id"] if me else 0,))
                return J({"policies": out, "staff": staff})
            if act == "acks":
                hr_only(); return J(rows(c, "SELECT a.*,e.name FROM policy_acks a JOIN employees e ON e.id=a.employee_id WHERE a.policy_id=? ORDER BY a.at", (num,)))
            if num is None:
                hr_only(); title, body = text("title", "A title", 160), str(data.get("body") or "").strip()[:60000]
                if not body: raise FriendlyError("The policy text is required")
                digest = hashlib.sha256(f"{title}\n{body}".encode()).hexdigest()
                cur = c.execute("INSERT INTO policies(title,body,sha256,created_by,created) VALUES(?,?,?,?,?)", (title, body, digest, u["email"], _now()))
                return done("policy.publish", f"{cur.lastrowid} {digest[:16]}", id=cur.lastrowid)
            p = one(c, "SELECT * FROM policies WHERE id=? AND deleted_at IS NULL", (num,))
            if not p: raise FriendlyError("Not found", 404)
            if method == "DELETE":
                hr_only(); c.execute("UPDATE policies SET deleted_at=? WHERE id=?", (_now(), num)); return done("policy.withdraw", num)
            if clean(data.get("name")).casefold() != clean(mine()["name"]).casefold(): raise FriendlyError("Type your full name exactly as it is on your employee record")
            if not c.execute("INSERT OR IGNORE INTO policy_acks(policy_id,employee_id,sha256,at) VALUES(?,?,?,?)", (num, me["id"], p["sha256"], _now())).rowcount: raise FriendlyError("You have already confirmed this", 409)
            return done("policy.acknowledge", f"{num} {p['sha256'][:16]}")

        # ----- joining and leaving checklists -----
        if part == "tasks":
            if method == "GET":
                return J(rows(c, f"SELECT k.*,e.name FROM people_tasks k JOIN employees e ON e.id=k.employee_id WHERE {scope} ORDER BY k.id DESC LIMIT 1000", who))
            hr_only()
            if num is None:
                e, phase = person(data.get("employee_id")), data.get("phase")
                if phase not in CHECKLISTS: raise FriendlyError("Choose joining or leaving")
                if one(c, "SELECT id FROM people_tasks WHERE employee_id=? AND phase=? AND done_at IS NULL", (e["id"], phase)): raise FriendlyError("This checklist is already open", 409)
                c.executemany("INSERT INTO people_tasks(employee_id,phase,owner,title,created) VALUES(?,?,?,?,?)", [(e["id"], phase, o, x, _now()) for o, x in CHECKLISTS[phase]])
                return done("checklist.start", f"{e['id']} {phase}")
            k = one(c, "SELECT * FROM people_tasks WHERE id=?", (num,))
            if not k: raise FriendlyError("Not found", 404)
            c.execute("UPDATE people_tasks SET done_at=?,done_by=? WHERE id=?", (None if k["done_at"] else _now(), None if k["done_at"] else u["email"], num))
            return done("checklist.tick", num, done=not k["done_at"])

        # ----- shift rotation -----
        if part == "rotations":
            hr_only()
            if method == "GET": return J(rows(c, "SELECT r.*,(SELECT COUNT(*) FROM employees e WHERE e.rotation_id=r.id AND e.deleted_at IS NULL) people FROM shift_rotations r ORDER BY r.id"))
            if act == "assign":
                if num and not one(c, "SELECT id FROM shift_rotations WHERE id=?", (num,)): raise FriendlyError("Not found", 404)
                field, value = ("department", clean(data.get("department"))) if data.get("department") else ("id", person(data.get("employee_id"))["id"])
                n = c.execute(f"UPDATE employees SET rotation_id=? WHERE {field}=? AND deleted_at IS NULL", (num or None, value)).rowcount
                return done("rotation.assign", f"{num} {field}={value}", people=n)
            ids = [int(x) for x in data.get("shift_ids") or []]
            if len(ids) < 2 or any(not one(c, "SELECT id FROM shifts WHERE id=?", (i,)) for i in ids): raise FriendlyError("Choose at least two shifts")
            each = int(data.get("days_each") or 7)
            if not 1 <= each <= 90: raise FriendlyError("Days on each shift must be from 1 to 90")
            cur = c.execute("INSERT INTO shift_rotations(name,start_date,days_each,shift_ids) VALUES(?,?,?,?)", (text("name", "A name", 80), check_date(data.get("start_date")) or date.today().isoformat(), each, ",".join(map(str, ids))))
            return done("rotation.create", cur.lastrowid, id=cur.lastrowid)

        # ----- a clock-in made without a connection: the phone's time cannot be trusted, so HR approves it -----
        if part == "offline-punch" and post:
            key, at = str(data.get("id") or ""), datetime.fromisoformat(str(data.get("at") or ""))
            if not re.fullmatch(r"[A-Za-z0-9-]{16,64}", key): raise FriendlyError("Invalid request")
            mine()
            if one(c, "SELECT id FROM attendance_corrections WHERE client_id=?", (key,)): return J({"ok": True, "repeated": True})
            age = (datetime.now() - at.replace(tzinfo=None)).total_seconds()
            if age < -300 or age > 7 * 86400: raise FriendlyError("This clock-in is too old or in the future. Send a correction instead.", 422)
            geo = geofence_check(data.get("lat"), data.get("lng"), float(get_setting(c, "office_lat")), float(get_setting(c, "office_lng")), float(get_setting(c, "geofence_radius_m")))
            place = "no location" if geo["distance_m"] is None else f"{geo['distance_m']:.0f} m from the office"
            col = "requested_out" if data.get("action") == "out" else "requested_in"
            c.execute(f"INSERT INTO attendance_corrections(employee_id,day,{col},reason,created,client_id) VALUES(?,?,?,?,?,?)",
                      (me["id"], self.work_day(c, me, at.date().isoformat(), at.strftime("%H:%M")), at.strftime("%H:%M:%S"), f"Made without internet ({place})", _now(), key))
            return done("attendance.offline_punch", me["name"], status="Pending")
        raise FriendlyError("Not found", 404)
