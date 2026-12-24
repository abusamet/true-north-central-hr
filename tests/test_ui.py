"""Static checks on the interface: every string has Bangla, every button has code behind it, nothing unsafe."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
JS = {p.name: p.read_text(encoding="utf-8") for p in sorted((STATIC / "js").glob("*.js"))}
CODE = {n: a for n, a in JS.items() if n != "bn.js"}
_STR = r"'((?:[^'\\]|\\.)*)'"


def bangla() -> dict:
    body = JS["bn.js"].split("export const PATTERNS")[0]
    return {k.replace('\\"', '"'): v for k, v in re.findall(r'^ "((?:[^"\\]|\\.)*)": "((?:[^"\\]|\\.)*)",$', body, re.M)}


def interface_strings() -> set:
    out = set()
    for a in CODE.values():
        out.update(m.replace("\\'", "'") for m in re.findall(r"(?<![\w.])t\(\s*" + _STR, a))
        for pair in re.findall(r"(?<![\w.])t\([^()'`]*\?\s*'([^']*)'\s*:\s*'([^']*)'\)", a): out.update(pair)
    return out - {""}


class BanglaTests(unittest.TestCase):
    def test_every_interface_string_has_bangla(self):
        text = bangla()
        self.assertGreater(len(text), 1000)
        self.assertEqual([s for s in sorted(interface_strings()) if s not in text], [])

    def test_translations_keep_their_placeholders(self):
        names = lambda s: set(re.findall(r"\{\w+\}", s))  # noqa: E731
        self.assertEqual([k for k, v in bangla().items() if names(k) != names(v)], [])

    def test_server_messages_have_bangla(self):
        text, missing = bangla(), []
        for p in (ROOT / "tnhr").glob("*.py"):
            for msg in re.findall(r'(?:\{"error": ?|FriendlyError\()"([^"]+)"[,)}]', p.read_text(encoding="utf-8")):
                if msg not in text and not re.search(r"(X-|permanently locked|restored:|here: |Forbidden|Not found: |Use POST|HRMS|employee_id)", msg): missing.append(msg)
        self.assertEqual(sorted(set(missing)), [])


class WiringTests(unittest.TestCase):
    def test_every_button_action_exists(self):
        source = "\n".join(CODE.values())
        used = set(re.findall(r'data-act="([\w.-]+)"', source)) - {"retry"}
        used |= set(re.findall(r"""(?<![\w.])form\('([\w.-]+)'""", source))
        missing = [a for a in sorted(used) if not re.search(rf"(?:'{re.escape(a)}'|(?<![\w.]){re.escape(a)}):", source)]
        self.assertEqual(missing, [])

    def test_module_imports_are_versioned_and_exist(self):
        for name, a in CODE.items():
            for path in re.findall(r"(?:from|import\()\s*'(\./[^']+)'", a):
                self.assertIn("?v=__ASSET_VERSION__", path, name)
                self.assertTrue((STATIC / "js" / path[2:].split("?")[0]).is_file(), f"{name}: {path}")

    def test_no_inline_script_and_no_outside_host(self):
        page = (STATIC / "index.html").read_text(encoding="utf-8")
        self.assertNotRegex(page, r"<script(?![^>]*\bsrc=)")
        self.assertNotRegex(page + "".join(CODE.values()), r"""\son(click|load|error|submit)=["']""")
        css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
        self.assertNotRegex(css + page, r"(?:url\(|src=\"|href=\")['\"]?https?://")

    def test_service_worker_never_stores_api_answers(self):
        self.assertIn("u.pathname.startsWith('/api')) return", (STATIC / "sw.js").read_text(encoding="utf-8"))

    def test_no_password_in_the_interface(self):
        for name, a in CODE.items():
            for secret in ("Admin@123", "Employee@123", "Candidate@123", "TN-HALL"):
                self.assertNotIn(secret, a, name)


class ScreenTests(unittest.TestCase):
    def test_every_empty_screen_picture_exists(self):
        names = set(re.findall(r"^  (\w+):", JS["art.js"], re.M))
        used = set(re.findall(r", '(\w+)'\)", " ".join(re.findall(r"empty\(t\(.*", "\n".join(CODE.values())))))
        used = {u for u in used if u in {"job", "sent", "exam", "clear", "leave", "pay", "people", "goal", "notice", "policy", "box"}}
        self.assertGreaterEqual(len(used), 10); self.assertLessEqual(used | {"sign"}, names)

    def test_unknown_address_is_not_the_home_page(self):
        self.assertIn("raw ? 'missing' : 'home'", JS["app.js"]); self.assertIn("function vMissing", JS["public.js"])

if __name__ == "__main__":
    unittest.main()
