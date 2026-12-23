"""Input rules. Each function returns clean data or raises FriendlyError with a message a person can act on."""
from __future__ import annotations
import json, re, secrets
from datetime import date

from .core import parse_dt, valid_email
from .payroll import TAX_CATEGORIES, WALLETS
from .security import CRUD_EDITABLE
from .storage import DEFAULT_SETTINGS
from .web import FriendlyError


def clean(value, limit=200) -> str:
    """Trimmed single-line text without control characters."""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or "")).strip()[:limit]

def safe_profile(profile) -> dict:
    """Profile fields a person may set for themselves (never security fields)."""
    return {str(k)[:40]: str(v)[:2000] for k, v in (profile or {}).items() if not str(k).startswith("totp")} if isinstance(profile, dict) else {}

def clean_cv(cv) -> dict:
    if not isinstance(cv, dict): return {}
    if len(json.dumps(cv)) > 1_500_000: raise FriendlyError("The CV is too large. Use a smaller photo.", 413)
    out = {}
    for k, v in list(cv.items())[:80]:
        if k == "photo" and str(v).startswith("data:") and not re.match(r"^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$", str(v)):
            raise FriendlyError("The photo must be a PNG, JPEG or WebP image")
        out[str(k)[:60]] = v if isinstance(v, (int, float, bool, list, dict)) or k == "photo" else str(v)[:5000]
    return out

def clean_answers(answers) -> dict:
    return {str(k)[:6]: str(v)[:20000] for k, v in list(answers.items())[:300]} if isinstance(answers, dict) else {}

def check_passcode(value) -> str:
    if value and len(str(value)) < 8: raise FriendlyError("The passcode must be at least 8 characters")
    return str(value) if value else secrets.token_urlsafe(9)

def check_job(data, new=False) -> None:
    if (new or "title" in data) and not str(data.get("title") or "").strip(): raise FriendlyError("Enter the job title")
    if data.get("deadline"):
        try: date.fromisoformat(data["deadline"])
        except ValueError: raise FriendlyError("The deadline must be a date like 2027-01-31")
    if data.get("status") and data["status"] not in ("Draft", "Published", "Closed"): raise FriendlyError("Unknown job status")
    if data.get("salary_min") and data.get("salary_max") and float(data["salary_min"]) > float(data["salary_max"]):
        raise FriendlyError("The lowest salary is higher than the highest salary")

def check_exam(data) -> None:
    if not str(data.get("title") or "").strip(): raise FriendlyError("Enter the exam title")
    if not 1 <= int(data.get("duration_min") or 30) <= 600: raise FriendlyError("Duration must be 1 to 600 minutes")
    if data.get("starts_at") and parse_dt(data["starts_at"]) is None: raise FriendlyError("The start time is not valid")
    for n, q in enumerate(data.get("questions") or [], 1):
        if not isinstance(q, dict) or not str(q.get("q") or "").strip(): raise FriendlyError(f"Question {n} has no text")
        if not 0 < float(q.get("marks", 1)) <= 1000: raise FriendlyError(f"Question {n} needs marks above zero")
        if q.get("type", "mcq") == "mcq":
            opts = q.get("options") or []
            if len(opts) < 2: raise FriendlyError(f"Question {n} needs at least two options")
            if q.get("answer") not in opts: raise FriendlyError(f"Question {n}: the answer must be one of the options")


NUMERIC_SETTINGS = {"grace_min": (0, 240), "office_lat": (-90, 90), "office_lng": (-180, 180), "geofence_radius_m": (10, 100000),
                    "auto_checkout_buffer_min": (0, 720), "leave_accrual_per_month": (0, 10), "exam_pass_percent": (0, 100),
                    "examiner_rate_per_copy": (0, 100000), "examiner_divergence_threshold": (0, 100), "payroll_ot_multiplier": (1, 5),
                    "payroll_ot_divisor": (100, 400), "payroll_pf_percent": (0, 25), "payroll_tax_exempt_fraction": (0, 1),
                    "payroll_tax_exempt_cap": (0, 1e9), "payroll_festival_percent": (0, 100)}

def check_setting(key, value) -> None:
    if key not in DEFAULT_SETTINGS or key in ("qr_secret", "leave_accrual_last"): raise FriendlyError(f"Unknown setting: {str(key)[:40]}")
    if key in NUMERIC_SETTINGS:
        lo, hi = NUMERIC_SETTINGS[key]
        try: ok = lo <= float(value) <= hi
        except (TypeError, ValueError): ok = False
        if not ok: raise FriendlyError(f"{key.replace('_', ' ').capitalize()} must be between {lo:g} and {hi:g}")
    if key in ("shift_start", "shift_end", "absent_cutoff") and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(value)): raise FriendlyError("Enter the time like 09:00")
    if key in ("notify_hr_email", "notify_finance_email") and value and not valid_email(str(value)): raise FriendlyError("Enter a valid email address")
    if key == "payroll_festival_months" and not re.fullmatch(r"(\s*\d{4}-(0[1-9]|1[0-2])\s*(,|$))*", str(value or "")): raise FriendlyError("Enter months like 2027-03, 2027-05")

FINANCE_KINDS = ("expense", "loan", "examiner_settlement")
SELF_KINDS = ("expense", "loan", "ticket", "resignation", "letter", "profile_update", "training", "appraisal", "document")
NEEDS_APPROVAL = ("expense", "loan", "resignation", "letter", "profile_update")

API_SCOPES = ("jobs", "employees", "attendance", "leaves", "applications")

def check_month(value: str) -> str:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(value or "")): raise FriendlyError("Enter the month like 2027-01")
    return value

def check_date(value, label="date"):
    """Empty stays empty; anything else must be a real date."""
    if value in (None, ""): return None
    try: return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError: raise FriendlyError(f"The {label} must be a date like 2027-01-31")

EMPLOYEE_DATES = ("dob", "joined", "probation_end", "contract_end")
EMPLOYEE_STATUS = ("Active", "On Leave", "Inactive", "Exited")

def clean_employee(data: dict) -> dict:
    """Validate the employee fields present in ``data`` and return them ready to store."""
    out = {}
    for k in CRUD_EDITABLE["employees"]:
        if k not in data: continue
        v = data[k]
        if k in EMPLOYEE_DATES: v = check_date(v, k.replace("_", " "))
        elif k in ("basic", "allowances", "deductions"):
            v = float(v or 0)
            if not 0 <= v < 1e9: raise FriendlyError(f"{k.title()} must be zero or more")
        elif k == "status" and v not in EMPLOYEE_STATUS: raise FriendlyError("Unknown employee status")
        elif k == "email" and v and not valid_email(str(v)): raise FriendlyError("Enter a valid email address")
        elif k == "wallet_provider" and v and v not in WALLETS: raise FriendlyError("Unknown mobile wallet")
        elif k == "tax_category" and v and v not in TAX_CATEGORIES: raise FriendlyError("Unknown tax category")
        elif k == "name" and not str(v or "").strip(): raise FriendlyError("Enter the employee's name")
        out[k] = v.strip() if isinstance(v, str) else v
    return out
