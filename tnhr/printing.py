"""A4 print system: letterhead documents, admit cards, letters and payslips."""
from __future__ import annotations
import json
from datetime import date, datetime

from .brand import document_css
from .core import esc

# ---------- professional print system ----------
STATE_ICON = {"ok": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12l3 3 5-6", "warn": "M12 3L2 20h20zM12 10v5M12 17.5v.01"}


def state_line(kind: str, text: str) -> str:
    """A status a reader can tell apart without colour: its own shape, then words."""
    return f'<div class="state"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="{STATE_ICON[kind]}"/></svg><span>{esc(text)}</span></div>'


def print_doc(title, ref, body_html, company="True North Digital", address="Dhaka, Bangladesh", centre=False,
              signs=("Prepared by", "Approved by", "Authorized Signature"), public=False):
    """An A4 page with letterhead. ``centre`` puts the issuing company at the top centre (admit card, payslip).
    ``public`` is for website pages: no signature lines and no "confidential" note."""
    title, ref, company, address = esc(title), esc(ref), esc(company), esc(address)
    ts = datetime.now().strftime("%d %b %Y, %I:%M %p")
    return f"""<!doctype html><html lang="en" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} — {company}</title>
<style>{document_css()}</style></head><body class="doc">
<button class="printbtn" type="button" data-print>Print / Save PDF</button>
<div class="letterhead{' centre' if centre else ''}"><div class="logo">TRUE <span>NORTH</span></div>
<div class="co"><b>{company}</b>{'' if centre else '<br>'}Central HR &amp; Administration<br>{address}</div></div>
<h1>{title}</h1>
<div class="meta"><span>Reference: <b class="code">{ref}</b></span><span>Date: {date.today().strftime('%d %B %Y')}</span></div>
{body_html}
{"" if public else '<div class="signs">' + "".join(f"<div>{esc(s)}</div>" for s in signs) + "</div>"}
<footer><span><!-- demo-label -->{"" if public else "Confidential — for official use only. "}Generated {ts}.</span></footer>
<script src="/static/js/print.js"></script></body></html>"""


def admit_card_print(name, roll, app_id, post, company, schedule, venue, duration, marks, photo="", title="Examination Admit Card", ref="",
                     job_id=None, mother="", father=""):
    """A4 admit card in the order used in Bangladesh. Roll No. and Tracking ID are the largest text; the QR only repeats them.

    ``photo`` is the picture the candidate sent with this application (a data: image)."""
    face = f'<img src="{esc(photo)}" alt="Candidate photo">' if str(photo or "").startswith("data:image/") else "Candidate Photo<br>(paste here)"
    line = '<span class="handline"></span>'  # not in the CV: the candidate writes it by hand
    facts = [("Post", esc(post)), ("Job ID", f'<span class="code">JOB-{int(job_id):04d}</span>' if job_id else "—"), ("Name", f"<b>{esc(name)}</b>"),
             ("Mother's Name", esc(mother) or line), ("Father's Name", esc(father) or line)]
    body = f"""<div class="ids"><div><small>Roll No.</small><b>{esc(roll)}</b></div><div><small>Tracking ID (Application Code)</small><b>{esc(app_id)}</b></div></div>
<div class="split"><table class="rows" style="margin-top:0">{"".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in facts)}</table>
<div class="side"><div class="photo">{face}</div><div class="qr" data-qr="{esc(roll)} | {esc(app_id)}"></div></div></div>
<table class="rows"><tr><th>Exam centre</th><td>{esc(venue)}</td></tr><tr><th>Date and time</th><td><b>{esc(schedule)}</b></td></tr>
<tr><th>Duration</th><td>{esc(duration)}</td></tr><tr><th>Full marks</th><td>{esc(marks)}</td></tr></table>
<h3>Instructions</h3><ol>
<li>Print this admit card, keep it safe, and bring it with a photo ID to every stage of the selection.</li>
<li>Check in with your Exam Hall PIN before the scheduled start; the timer cannot be paused.</li>
<li>One attempt only. Leaving the exam screen may auto-submit your answers.</li>
<li>Mobile phones and smart devices are not permitted during an exam at a hall.</li></ol>"""
    return print_doc(title, ref or f"ADM-{roll}", body, company, centre=True, signs=("Candidate's signature", "Invigilator's signature", "Authorized Signature"))


def admit_card_html(a, card):
    """The admit card of one stage, with the schedule of the exam that belongs to the post."""
    cv = a.get("cv_snapshot") or a.get("cv") or "{}"
    cv = json.loads(cv) if isinstance(cv, str) else cv
    when = str(card.get("exam_at") or "")
    try: when = datetime.fromisoformat(when).strftime("%d %b %Y, %I:%M %p")
    except ValueError: when = when or "To be announced"
    return admit_card_print(a.get("candidate"), a.get("roll") or "—", a.get("app_id"), a.get("job_title"), a.get("company"), when, card["venue"],
                            f"{card['duration_min']} min" if card.get("duration_min") else "—", f"{card['total_marks']:g}" if card.get("total_marks") else "—",
                            cv.get("photo", ""), f"{card['stage']} Admit Card", card["card_id"], a.get("job_id"), cv.get("mother_name", ""), cv.get("father_name", ""))

def offer_letter(name, job, salary, joining):
    return (f"TRUE NORTH DIGITAL\nOffer of Employment\n\nDear {name},\n\n"
            f"We are pleased to offer you the position of {job} at True North Digital.\n"
            f"Monthly salary: BDT {salary:,.0f}\nJoining date: {joining or 'To be confirmed'}\n\n"
            "Please confirm acceptance with HR.\n\n"
            "Warm regards,\nHuman Resources\nTrue North Digital")

def money(x) -> str:
    return f"{float(x or 0):,.2f}"

PAY_STATE = {"Paid": ("ok", "Paid. The salary for this month has been marked as sent."),
             "Unpaid": ("warn", "Not paid yet. This amount is due and has not been sent."),
             "Preview": ("warn", "Preview only. This is not a final payslip.")}


def payslip_doc(emp: dict, item: dict, month: str = "") -> str:
    """Payslip with every line explained. ``item['lines']`` is the engine's stored breakdown."""
    lines = item.get("lines") or [
        {"label": "Basic", "amount": item["basic"], "basis": ""},
        {"label": "Allowances", "amount": item["allowances"], "basis": ""},
        {"label": "Deductions", "amount": -float(item["deductions"] or 0), "basis": ""}]
    trs = "".join(f"<tr><td>{esc(x['label'])}</td><td>{esc(x.get('basis', ''))}</td>"
                  f"<td class='num'>{money(x['amount']) if x['amount'] >= 0 else ''}</td>"
                  f"<td class='num'>{money(-x['amount']) if x['amount'] < 0 else ''}</td></tr>" for x in lines)
    state = item.get("status") or "Preview"
    body = (f"<table><tr><th>Employee</th><td>{esc(emp['name'])}</td><th>Employee ID</th><td>TN-EMP-{int(emp['id']):04d}</td></tr>"
            f"<tr><th>Designation</th><td>{esc(emp.get('designation'))}</td><th>Department</th><td>{esc(emp.get('department'))}</td></tr>"
            f"<tr><th>Month</th><td>{esc(month)}</td><th>Status</th><td>{esc(state)}</td></tr></table>{state_line(*PAY_STATE.get(state, PAY_STATE['Preview']))}"
            f"<table><tr><th>Component</th><th>How it was calculated</th><th class='num'>Earning (BDT)</th><th class='num'>Deduction (BDT)</th></tr>{trs}"
            f"<tr class='total'><td colspan='2'>Net pay</td><td class='num' colspan='2'>BDT {money(item['net'])}</td></tr></table>")
    return print_doc("Payslip", f"TN-PAY-{int(item.get('id') or emp['id']):05d}", body, emp.get("company") or "True North Digital", centre=True)

def payslip_html(e, pay):
    """Preview payslip from a plain calculation (kept for API compatibility)."""
    return payslip_doc({"id": 0, **e}, {**pay, "id": e.get("id", 0)})

CV_LABELS = {"phone": "Mobile", "cgpa": "Result / CGPA", "linkedin": "LinkedIn", "joining": "Can join", "expected_salary": "Expected salary (BDT)"}

def cv_html(a: dict, cv: dict) -> str:
    """Readable CV from the locked snapshot. The photo is shown only when it is a safe inline image."""
    photo = str(cv.get("photo") or "")
    pic = f'<img src="{esc(photo)}" alt="" class="photo">' if photo.startswith("data:image/") else '<div class="photo">No photo</div>'
    order = ["address", "education", "cgpa", "passing_year", "experience", "current_company", "designation", "training", "skills",
             "linkedin", "portfolio", "expected_salary", "joining", "career_objective"]
    keys = [k for k in order if cv.get(k)] + [k for k in cv if k not in order + ["photo", "name", "phone", "email", "signature"] and cv[k] and not isinstance(cv[k], (dict, list))]
    trs = "".join(f"<tr><th style='width:32%'>{esc(CV_LABELS.get(k, k.replace('_', ' ').capitalize()))}</th><td>{esc(cv[k])}</td></tr>" for k in keys)
    return (f"<div class='split'><div><h2>{esc(a['name'])}</h2>"
            f"<p>{esc(a.get('mobile'))}<br>{esc(a.get('email'))}<br>Application: {esc(a.get('app_id'))}</p></div>{pic}</div><table>{trs}</table>")
