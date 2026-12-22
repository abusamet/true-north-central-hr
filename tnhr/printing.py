"""A4 print system: letterhead documents, admit cards, letters and payslips."""
from __future__ import annotations
from datetime import date, datetime

from .core import esc

# ---------- professional print system ----------
def print_doc(title, ref, body_html, company="True North Digital", address="Dhaka, Bangladesh"):
    title, ref, company, address = esc(title), esc(ref), esc(company), esc(address)
    ts = datetime.now().strftime("%d %b %Y, %I:%M %p")
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>{title} — {company}</title>
<style>@page{{size:A4;margin:18mm 16mm}}body{{font-family:Georgia,'Times New Roman',serif;color:#111;margin:0}}
.letterhead{{border-bottom:3px solid #c9a227;padding-bottom:10px;display:flex;justify-content:space-between;align-items:center}}
.logo{{font-family:Arial,sans-serif;font-weight:800;font-size:24px;color:#0a1f44}}.logo span{{color:#c9a227}}
.co{{font-family:Arial,sans-serif;text-align:right;font-size:12px;color:#333}}
h1{{font-family:Arial,sans-serif;color:#0a1f44;font-size:20px;margin:22px 0 4px;text-align:center;text-transform:uppercase;letter-spacing:1px}}
.meta{{font-family:Arial,sans-serif;font-size:12px;display:flex;justify-content:space-between;border-bottom:1px solid #ccc;padding:8px 0;margin-bottom:16px}}
table{{border-collapse:collapse;width:100%;font-family:Arial,sans-serif;font-size:13px;margin:12px 0}}
th,td{{border:1px solid #999;padding:7px 10px;text-align:left}}th{{background:#0a1f44;color:#fff}}
td.num{{text-align:right;font-variant-numeric:tabular-nums}}tr.total td{{font-weight:bold;background:#f3ecd4}}.photo{{width:110px;height:130px;border:2px solid #0a1f44;display:flex;align-items:center;justify-content:center;font-family:Arial;font-size:11px;color:#555;text-align:center}}
.qr{{width:90px;height:90px;border:2px dashed #666;display:flex;align-items:center;justify-content:center;font-family:Arial;font-size:10px;text-align:center;color:#555}}
.signs{{display:flex;justify-content:space-between;margin-top:56px;font-family:Arial,sans-serif;font-size:12px}}
.signs div{{border-top:1px solid #111;padding-top:6px;width:30%;text-align:center}}
footer{{margin-top:40px;border-top:1px solid #ccc;padding-top:8px;font-family:Arial,sans-serif;font-size:10px;color:#555;display:flex;justify-content:space-between}}
.printbtn{{position:fixed;top:12px;right:12px;background:#0a1f44;color:#fff;border:0;padding:10px 18px;border-radius:8px;cursor:pointer}}
@media print{{.printbtn{{display:none}}body{{color:#000}}th{{background:#fff;color:#000}}}}
</style></head><body>
<button class="printbtn" type="button" data-print>Print / Save PDF</button>
<div class="letterhead"><div class="logo">TRUE <span>NORTH</span></div>
<div class="co"><b>{company}</b><br>Central HR &amp; Administration<br>{address}</div></div>
<h1>{title}</h1>
<div class="meta"><span>Reference: <b>{ref}</b></span><span>Date: {date.today().strftime('%d %B %Y')}</span></div>
{body_html}
<div class="signs"><div>Prepared by</div><div>Approved by</div><div>Authorized Signature</div></div>
<footer><span>Confidential — for official use only. Generated {ts}.</span><span>Page <span class="pageno">1</span></span></footer>
<script src="/static/js/print.js"></script></body></html>"""
def admit_card_print(name, roll, app_id, post, company, schedule, venue, duration, marks):
    name, roll, app_id, post, company_h = esc(name), esc(roll), esc(app_id), esc(post), esc(company)
    schedule, venue, duration, marks = esc(schedule), esc(venue), esc(duration), esc(marks)
    body = f"""<div style="display:flex;gap:20px;justify-content:space-between">
<div style="flex:1"><table>
<tr><th>Candidate Name</th><td>{name}</td></tr><tr><th>Exam Roll ID</th><td>{roll}</td></tr>
<tr><th>Application Code</th><td>{app_id}</td></tr><tr><th>Post</th><td>{post}</td></tr>
<tr><th>Company</th><td>{company_h}</td></tr></table></div>
<div><div class="photo">Candidate Photo</div><div class="qr" style="margin-top:10px">QR / Barcode<br>verification area</div></div></div>
<table><tr><th>Exam Schedule</th><th>Venue</th><th>Duration</th><th>Full Marks</th></tr>
<tr><td>{schedule}</td><td>{venue}</td><td>{duration}</td><td>{marks}</td></tr></table>
<h3 style="font-family:Arial">Instructions</h3><ol style="font-family:Arial;font-size:13px">
<li>Bring this admit card and a photo ID to the exam.</li>
<li>Check in with your Exam Hall PIN before the scheduled start; the timer cannot be paused.</li>
<li>One attempt only. Leaving the exam screen may auto-submit your answers.</li>
<li>Mobile phones and smart devices are not permitted during the exam.</li></ol>"""
    return print_doc("Examination Admit Card", f"ADM-{roll}", body, company)

def admit_card_html(a, card):
    a = {k: esc(v) for k, v in a.items() if k in ("candidate", "app_id", "roll", "job_title", "company", "exam_at")}
    card = {k: esc(v) for k, v in card.items()}
    return f"""<!doctype html><html><head><title>{card['stage']} Admit Card — {card['card_id']}</title>
<style>body{{font-family:system-ui;margin:40px;color:#0a1f44}}.card{{border:2px dashed #c9a227;border-radius:14px;padding:24px;max-width:560px}}
h1{{font-size:20px}}@media print{{button{{display:none}}}}</style></head><body><div class="card">
<h1>True North Central HR — {card['stage']} Admit Card</h1>
<p>Card ID: <b>{card['card_id']}</b><br>Candidate: <b>{a['candidate']}</b><br>
Application: {a['app_id']} · Roll: {a.get('roll') or '—'}<br>Post: {a['job_title']} · {a['company']}<br>
Exam: {a.get('exam_at') or 'To be announced'}<br>Venue: {card['venue']}</p>
<p>Instructions: check in with your Exam Hall PIN before the start, one attempt only,
strict screen-lock proctoring applies, submit before the shared timer ends.</p>
<p>Sandbox demo admit card — fictional data.</p></div><button type="button" data-print>Print / Save PDF</button><script src="/static/js/print.js"></script></body></html>"""

def offer_letter(name, job, salary, joining):
    return (f"TRUE NORTH DIGITAL\nOffer of Employment\n\nDear {name},\n\n"
            f"We are pleased to offer you the position of {job} at True North Digital.\n"
            f"Monthly salary: BDT {salary:,.0f}\nJoining date: {joining or 'To be confirmed'}\n\n"
            "This is a sandbox-generated demo letter. Please confirm acceptance with HR.\n\n"
            "Warm regards,\nHuman Resources\nTrue North Digital")

def money(x) -> str:
    return f"{float(x or 0):,.2f}"

def payslip_doc(emp: dict, item: dict, month: str = "") -> str:
    """Payslip with every line explained. ``item['lines']`` is the engine's stored breakdown."""
    lines = item.get("lines") or [
        {"label": "Basic", "amount": item["basic"], "basis": ""},
        {"label": "Allowances", "amount": item["allowances"], "basis": ""},
        {"label": "Deductions", "amount": -float(item["deductions"] or 0), "basis": ""}]
    trs = "".join(f"<tr><td>{esc(x['label'])}</td><td>{esc(x.get('basis', ''))}</td>"
                  f"<td class='num'>{money(x['amount']) if x['amount'] >= 0 else ''}</td>"
                  f"<td class='num'>{money(-x['amount']) if x['amount'] < 0 else ''}</td></tr>" for x in lines)
    body = (f"<table><tr><th>Employee</th><td>{esc(emp['name'])}</td><th>Employee ID</th><td>TN-EMP-{int(emp['id']):04d}</td></tr>"
            f"<tr><th>Designation</th><td>{esc(emp.get('designation'))}</td><th>Department</th><td>{esc(emp.get('department'))}</td></tr>"
            f"<tr><th>Month</th><td>{esc(month)}</td><th>Status</th><td>{esc(item.get('status', 'Preview'))}</td></tr></table>"
            f"<table><tr><th>Component</th><th>How it was calculated</th><th>Earning (BDT)</th><th>Deduction (BDT)</th></tr>{trs}"
            f"<tr class='total'><td colspan='2'>Net pay</td><td class='num' colspan='2'>BDT {money(item['net'])}</td></tr></table>")
    return print_doc("Payslip", f"TN-PAY-{int(item.get('id') or emp['id']):05d}", body, emp.get("company") or "True North Digital")

def payslip_html(e, pay):
    """Preview payslip from a plain calculation (kept for API compatibility)."""
    return payslip_doc({"id": 0, **e}, {**pay, "id": e.get("id", 0)})

CV_LABELS = {"phone": "Mobile", "cgpa": "Result / CGPA", "linkedin": "LinkedIn", "joining": "Can join", "expected_salary": "Expected salary (BDT)"}

def cv_html(a: dict, cv: dict) -> str:
    """Readable CV from the locked snapshot. The photo is shown only when it is a safe inline image."""
    photo = str(cv.get("photo") or "")
    pic = f'<img src="{esc(photo)}" alt="" style="width:110px;height:130px;object-fit:cover;border:2px solid #0a1f44">' if photo.startswith("data:image/") else '<div class="photo">No photo</div>'
    order = ["address", "education", "cgpa", "passing_year", "experience", "current_company", "designation", "training", "skills",
             "linkedin", "portfolio", "expected_salary", "joining", "career_objective"]
    keys = [k for k in order if cv.get(k)] + [k for k in cv if k not in order + ["photo", "name", "phone", "email", "signature"] and cv[k] and not isinstance(cv[k], (dict, list))]
    trs = "".join(f"<tr><th style='width:32%'>{esc(CV_LABELS.get(k, k.replace('_', ' ').capitalize()))}</th><td>{esc(cv[k])}</td></tr>" for k in keys)
    return (f"<div style='display:flex;gap:20px;justify-content:space-between'><div><h2 style='font-family:Arial;margin:0;color:#0a1f44'>{esc(a['name'])}</h2>"
            f"<p style='font-family:Arial;font-size:13px'>{esc(a.get('mobile'))}<br>{esc(a.get('email'))}<br>Application: {esc(a.get('app_id'))}</p></div>{pic}</div><table>{trs}</table>")
