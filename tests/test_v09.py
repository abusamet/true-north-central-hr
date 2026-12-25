"""v0.9.0: first start without demo data, one version for all modules, share picture, new interface behaviour."""
import os, re, struct, tempfile, unittest
from pathlib import Path
from unittest import mock

from tests.test_v07 import Live
import app
from tnhr import storage, web

ROOT = Path(__file__).resolve().parent.parent


class EmptyStartTests(unittest.TestCase):
    def start(self, **env):
        old, storage.DB_PATH = storage.DB_PATH, Path(tempfile.mkdtemp()) / "real.sqlite3"
        self.addCleanup(setattr, storage, "DB_PATH", old)
        with mock.patch.dict(os.environ, {"TNHR_DEMO": "0", **env}): app.init_db()
        c = storage.db(); self.addCleanup(c.close); return c

    def test_only_the_named_administrator_exists(self):
        c = self.start(TNHR_ADMIN_EMAIL="Owner@Example.com", TNHR_ADMIN_PASSWORD="a-long-first-pass")
        users = storage.rows(c, "SELECT * FROM users")
        self.assertEqual([(u["email"], u["role"], u["must_change_password"]) for u in users], [("owner@example.com", "Super Admin", 1)])
        self.assertTrue(app.verify_password("a-long-first-pass", users[0]["pw"])); self.assertFalse(app.demo_active(c))
        for t in ("employees", "jobs", "applications", "exams", "panelists", "examiners", "companies"):
            self.assertEqual(storage.rows(c, f"SELECT * FROM {t}"), [], t)

    def test_refuses_to_start_without_a_strong_first_password(self):
        for env in ({}, {"TNHR_ADMIN_EMAIL": "o@example.com", "TNHR_ADMIN_PASSWORD": "short"}, {"TNHR_ADMIN_EMAIL": "x", "TNHR_ADMIN_PASSWORD": "a-long-first-pass"}):
            with self.assertRaises(SystemExit): self.start(**{"TNHR_ADMIN_EMAIL": "", "TNHR_ADMIN_PASSWORD": "", **env})

    def test_tests_never_use_the_real_database(self):
        self.assertNotEqual(storage.DB_PATH.resolve(), (ROOT / "data.sqlite3").resolve())


class EmptySiteTests(Live):
    """A real installation has no companies, jobs or employees yet. Every page must still answer."""
    @classmethod
    def setUpClass(cls):
        with mock.patch.dict(os.environ, {"TNHR_DEMO": "0", "TNHR_ADMIN_EMAIL": "owner@example.com", "TNHR_ADMIN_PASSWORD": "a-long-first-pass"}): super().setUpClass()

    def test_first_sign_in(self):
        for p in ("/", "/api/health", "/api/portals", "/api/jobs", "/faq"): self.assertEqual(self.raw(p)[0], 200, p)
        self.assertFalse(self.call("/api/health")[1]["sandbox"])
        self.assertNotEqual(self.call("/api/auth/login", "POST", {"username": "admin", "password": "Admin@123"})[0], 200)
        s, d = self.call("/api/auth/login", "POST", {"username": "owner@example.com", "password": "a-long-first-pass"}); self.assertEqual(s, 200)
        self.assertEqual(self.call("/api/staff/home", token=d["token"])[0], 403)  # not before a new password
        s, _ = self.call("/api/auth/change-password", "POST", {"current_password": "a-long-first-pass", "new_password": "my-own-password-1"}, d["token"]); self.assertEqual(s, 200)
        for p in ("home", "dashboard", "employees", "leaves", "payroll", "analytics", "approvals", "notifications", "calendar"):
            self.assertEqual(self.call("/api/staff/" + p, token=d["token"])[0], 200, p)


class PageTests(Live):
    def test_one_version_after_a_file_changes(self):
        """A file that did not change must get the new stamp too, or the browser loads core.js twice."""
        stamp = lambda: set(re.findall(r"\?v=(\w+)", self.raw("/static/js/staff.js")[1].decode()))  # noqa: E731
        before = stamp(); self.assertEqual(len(before), 1)
        web._VERSION = (0.0, "")
        with mock.patch.object(web, "_asset_hash", return_value="newversion"):
            self.assertEqual(stamp(), {"newversion"})
        web._VERSION = (0.0, ""); self.assertEqual(stamp(), before)

    def test_share_picture(self):
        with mock.patch.dict(os.environ, {"TNHR_PUBLIC_URL": "https://hr.example.com/"}):
            web._STATIC_CACHE.clear(); page = self.raw("/")[1].decode()
        web._STATIC_CACHE.clear()
        self.assertIn('content="https://hr.example.com/static/icons/og.png"', page); self.assertNotIn("__PUBLIC_URL__", page)
        s, png, _ = self.raw("/static/icons/og.png"); self.assertEqual((s, struct.unpack(">II", png[16:24])), (200, (1200, 630)))


class InterfaceTests(unittest.TestCase):
    JS = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "static/js").glob("*.js")}

    def test_single_keys_can_be_switched_off_and_never_run_in_an_exam(self):
        body = self.JS["app.js"].split("function oneKey")[1].split("\n}")[0]
        for need in ("keysOn()", "in-exam", "input,textarea,select", "dialog[open]"): self.assertIn(need, body)

    def test_live_updates_never_interrupt(self):
        body = self.JS["app.js"].split("function freshen")[1].split("\n}")[0]
        for need in ("dialog[open]", "input,textarea,select", "getSelection"): self.assertIn(need, body)

    def test_success_is_said_only_after_the_server_agrees(self):
        self.assertIn("catch (e) { row?.classList.remove('going'); throw e; }", self.JS["core.js"])
        self.assertEqual(len(re.findall(r"await optimistic\(b, \(\) => post\(.*?\)\); toast\(", self.JS["staff.js"])), 2)

    def test_brand_v1(self):
        tokens = (ROOT / "static/css/tokens.css").read_text(encoding="utf-8")
        for line in ("--tn-navy-900: #0a1428;", "--tn-mint-500: #36e6b4;", "--tn-gold-500: #ffc247;", '--tn-font-en: "Inter"', '--tn-font-head: "Sora"', '--tn-font-mono: "JetBrains Mono"'):
            self.assertIn(line, tokens)


if __name__ == "__main__":
    unittest.main()
