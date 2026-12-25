"""Brand rules: one source of colour, readable pairs, honest and printable documents."""
import re
import subprocess
import sys
import tempfile
import shutil
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import tests._db  # noqa: E402,F401  (keeps the real database out of reach)
from check_colours import problems  # noqa: E402
from tnhr.brand import token  # noqa: E402
from tnhr.integrations import email_html  # noqa: E402
from tnhr.printing import admit_card_print, payslip_doc  # noqa: E402

CSS = {p.name: re.sub(r"/\*.*?\*/", "", p.read_text(encoding="utf-8"), flags=re.S) for p in (ROOT / "static/css").glob("*.css")}


def themes() -> dict:
    """Resolved token values for the light and the dark theme."""
    head, rest = CSS["tokens.css"].split("[data-theme='dark']", 1)
    find = lambda s: dict(re.findall(r"--tn-([\w-]+):\s*([^;]+);", s))  # noqa: E731
    light = find(head)
    out = {"light": light, "dark": {**light, **find(rest.split("@media")[0])}}
    for values in out.values():
        for k, v in values.items():
            while (m := re.fullmatch(r"var\(--tn-([\w-]+)\)", v)):
                v = values[m.group(1)]
            values[k] = v
    return out


def contrast(a: str, b: str) -> float:
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


class BrandTests(unittest.TestCase):
    def test_colours_live_only_in_tokens(self):
        self.assertEqual(problems(), [])

    def test_components_use_semantic_tokens_that_exist(self):
        known = set(re.findall(r"(--tn-[\w-]+):", CSS["tokens.css"]))
        used = "".join(CSS[f] for f in ("app.css", "print.css")) + "".join(p.read_text(encoding="utf-8") for p in (ROOT / "static/js").glob("*.js"))
        names = set(re.findall(r"var\((--tn-[\w-]+)\)", used))
        self.assertEqual(names - known - {"--tn-text-"}, set())
        self.assertEqual([n for n in names if re.match(r"--tn-(navy|gold|neutral)-", n)], [])

    def test_every_added_pair_is_readable(self):
        text = [("text-on-chrome-strong", "bg-chrome"), ("text-on-chrome", "bg-chrome"), ("text-on-chrome-muted", "bg-chrome"), ("accent-on-chrome", "bg-chrome"),
                ("text-on-chrome-strong", "bg-feature"), ("text-on-chrome-muted", "bg-feature"), ("accent-on-chrome", "bg-feature"), ("danger-on-chrome", "bg-chrome"),
                ("text-on-chrome-strong", "bg-feature-alt"), ("accent-fill-text", "accent-fill"), ("accent-fill-text", "accent-fill-hover"), ("action-alt-text", "action-alt-bg"),
                ("action-alt-text", "action-alt-bg-hover"), ("danger-fill-text", "danger-fill"), ("action-text", "action-bg"), ("action-text", "action-bg-hover"),
                ("warning-text", "bg-surface"), ("danger-text", "bg-surface"), ("text-muted", "bg-page"), ("text-muted", "bg-surface"), ("text-muted", "bg-sunken"),
                ("text-link", "bg-surface"), ("text-link", "bg-page"), ("text-link", "bg-sunken"), ("text-primary", "selected-bg"), ("accent-text-safe", "bg-surface")]
        shape = [("focus-ring", "bg-surface"), ("focus-ring", "bg-page"), ("focus-ring-on-chrome", "bg-chrome"), ("focus-ring-on-chrome", "bg-feature"),
                 ("border-component", "bg-surface"), ("chart-series", "bg-surface"), ("text-link", "selected-bg")]
        low = [(name, f, b, round(contrast(v[f], v[b]), 2)) for name, v in themes().items() for need, pairs in ((4.5, text), (3, shape))
               for f, b in pairs if contrast(v[f], v[b]) < need]
        self.assertEqual(low, [])

    def test_generated_files_are_current(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(ROOT / "scripts", d + "/scripts"); Path(d, "static/css").mkdir(parents=True); Path(d, "docs/brand").mkdir(parents=True)
            for step in ("gen", "emit", "contrast_md"):
                subprocess.run([sys.executable, f"scripts/{step}.py"], cwd=d, check=True, capture_output=True)
            for f in ("static/css/tokens.css", "docs/brand/CONTRAST.md"):
                self.assertEqual(Path(d, f).read_text(encoding="utf-8"), (ROOT / f).read_text(encoding="utf-8"), f)
            self.assertIn("0 failures", (ROOT / "docs/brand/CONTRAST.md").read_text(encoding="utf-8"))

    def test_bangla_has_no_letter_spacing_and_old_fonts_are_not_sent(self):
        for rule in re.findall(r"[^{}]*lang=bn[^{}]*\{([^}]*)\}", CSS["app.css"]):
            for v in re.findall(r"letter-spacing:([^;}]+)", rule):
                self.assertEqual(v, "0")
        self.assertNotIn("hind", CSS["fonts.css"].lower()); self.assertNotIn("manrope", "".join(CSS.values()).lower())
        self.assertFalse(list((ROOT / "static/fonts").glob("hind*")))

    def test_a_slow_page_cannot_rename_a_newer_one(self):
        self.assertNotIn("S.route.sub =", (ROOT / "static/js/staff.js").read_text(encoding="utf-8"))

    def test_admit_card_order_and_missing_names(self):
        doc = admit_card_print("Ayesha <b>", "TN-EXAM-0007", "TN-2026-0007", "Officer", "NorthPay", "To be announced", "Dhaka", "60 min", "100", job_id=3, father="Karim")
        body = doc[doc.index("<body"):].replace("&#x27;", "'")
        order = [body.index(x) for x in ("NorthPay", "Roll No.", "Tracking ID", "<th>Post", "<th>Job ID", "<th>Name", "Mother's Name", "Father's Name", "Exam centre", "Date and time", "Instructions", "Candidate's signature")]
        self.assertEqual(order, sorted(order))
        self.assertIn("Ayesha &lt;b&gt;", body); self.assertIn("Karim", body); self.assertEqual(body.count("handline"), 1)

    def test_payslip_says_when_it_is_not_paid(self):
        e, it = {"id": 1, "name": "A"}, {"id": 1, "net": 10, "basic": 10, "allowances": 0, "deductions": 0}
        self.assertIn("has not been sent", payslip_doc(e, {**it, "status": "Unpaid"})); self.assertIn("marked as sent", payslip_doc(e, {**it, "status": "Paid"}))
        self.assertIn("not a final payslip", payslip_doc(e, it))

    def test_email_is_escaped_and_branded(self):
        m = email_html("Hi <x>", "One\nline\n\n<script>")
        self.assertIn(token("bg-chrome"), m); self.assertNotIn("<script>", m); self.assertIn("One<br>line", m); self.assertNotIn("var(", m)


if __name__ == "__main__":
    unittest.main()
