"""Authentication, throttling and field-level access rules."""
from __future__ import annotations
import os, secrets, sqlite3, time

from .core import _RATE, _mins, rate_limited, verify_password, verify_totp

SESSION_TTL = float(os.environ.get("TNHR_SESSION_HOURS", "12")) * 3600
HR_ROLES = ("Super Admin", "HR Admin", "HR")
PAY_ROLES = HR_ROLES + ("Finance",)
#: roles a plain HR user may hand out; the rest need a Super Admin
DELEGABLE_ROLES = ("Employee", "Dept Head", "Finance")

#: employee columns only HR/Finance (or the employee themself) may see
PRIVATE_EMPLOYEE_FIELDS = (
    "basic", "allowances", "deductions", "bank", "bank_name", "bank_account", "bank_branch", "bank_routing",
    "wallet_provider", "wallet_number", "tax_category", "dob", "emergency", "device_pin")


def is_hr(user: dict) -> bool:
    return user["role"] in HR_ROLES


def employee_view(user: dict, emp: dict) -> dict:
    """Employee row with private fields removed unless the viewer may see them."""
    own = emp.get("user_id") == user["id"] or (emp.get("email") or "").lower() == user["email"].lower()
    if own or user["role"] in PAY_ROLES:
        return dict(emp)
    return {k: v for k, v in emp.items() if k not in PRIVATE_EMPLOYEE_FIELDS}


# ---------- throttling ----------
def failures(key: str, window: int = 300) -> int:
    now = time.time()
    hits = [t for t in _RATE.get(key, []) if now - t < window]
    if hits:
        _RATE[key] = hits
    else:
        _RATE.pop(key, None)
    return len(hits)


def sign_in_blocked(kind: str, ident: str, ip: str) -> bool:
    """True once an identity (10) or an address (60) has too many recent failures."""
    return failures(f"fail:{kind}:{ident.lower()}") >= 10 or failures(f"fail:ip:{ip}") >= 60


def note_failure(kind: str, ident: str, ip: str) -> None:
    rate_limited(f"fail:{kind}:{ident.lower()}")
    rate_limited(f"fail:ip:{ip}")
    if len(_RATE) > 5000:  # keep the in-memory table bounded
        for key in [k for k, v in _RATE.items() if time.time() - v[-1] > 600]:
            _RATE.pop(key, None)


def clear_failures(kind: str, ident: str) -> None:
    _RATE.pop(f"fail:{kind}:{ident.lower()}", None)


# ---------- accounts ----------
def find_login_user(c: sqlite3.Connection, ident: str) -> dict | None:
    """Exact email, then username, then an *unambiguous* email local part."""
    ident = (ident or "").strip().lower()
    if not ident:
        return None
    for sql in ("SELECT * FROM users WHERE lower(email)=? AND deleted_at IS NULL",
                "SELECT * FROM users WHERE lower(username)=? AND deleted_at IS NULL",
                "SELECT * FROM users WHERE lower(substr(email,1,instr(email,'@')-1))=? AND deleted_at IS NULL"):
        found = c.execute(sql, (ident,)).fetchall()
        if len(found) == 1:
            return dict(found[0])
        if found:
            return None
    return None


def new_session(c: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM sessions WHERE created<?", (time.time() - SESSION_TTL,))
    c.execute("INSERT INTO sessions(token,user_id,created) VALUES(?,?,?)", (token, user_id, time.time()))
    c.commit()
    return token


def session_owner(c: sqlite3.Connection, table: str, column: str, token: str) -> int | None:
    """Owner id of an unexpired guest/panel/examiner session (table and column are constants)."""
    if not token:
        return None
    r = c.execute(f"SELECT {column} FROM {table} WHERE token=? AND created>=?",
                  (token, time.time() - SESSION_TTL)).fetchone()
    return r[0] if r else None


# ---------- generic CRUD policy ----------
#: columns the generic editor may change, per table. Anything else has its own guarded endpoint.
CRUD_EDITABLE = {
    "employees": {"name", "email", "department", "designation", "company", "status", "phone", "bank", "emergency",
                  "dob", "joined", "probation_end", "contract_end", "weekly_off", "basic", "allowances",
                  "deductions", "bank_name", "bank_account", "bank_branch", "bank_routing", "wallet_provider",
                  "wallet_number", "tax_category", "device_pin"},
    "jobs": {"title", "company", "department", "location", "type", "vacancy", "deadline", "salary_min",
             "salary_max", "description", "requirements", "status"},
    "applications": {"status"},
    "departments": {"name", "company"},
    "companies": {"name", "code", "category"},
    "notices": {"title", "body", "audience", "target_company", "target_department"},
    "exams": {"title", "duration_min", "set_name", "status", "starts_at", "venue", "revised", "company",
              "pass_marks"},
    "panelists": {"name"},
    "examiners": {"name"},
    "hr_records": {"title", "status", "data"},
    "users": {"name", "department", "username", "status"},
    "automation_rules": {"enabled"},
}
CRUD_HIDDEN = ("pw", "passcode", "hall_pin", "profile", "questions", "master_cv")


def may_crud(user: dict, table: str) -> bool:
    if table == "users":
        return user["role"] == "Super Admin"
    return is_hr(user)
