"""Payroll engine.

Every amount comes from one pure function, :func:`compute_pay`, which returns explained lines so a
payslip can show *why* the figure is what it is. Statutory rules are data (``data/tax_bd.json``) or
settings. Anything RESEARCH.md marks CONFIRM is off until the company switches it on.
"""
from __future__ import annotations
import calendar, json
from dataclasses import dataclass, field, asdict
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

TAX_CATEGORIES = ("general", "women_or_65plus", "disabled_or_third_gender", "gazetted_injured_fighter")

PAYROLL_SETTINGS = {
    "payroll_prorate_joining": "1",
    "payroll_deduct_absence": "0",
    "payroll_overtime": "0",
    "payroll_ot_multiplier": "2",
    "payroll_ot_divisor": "208",
    "payroll_pf_percent": "0",
    "payroll_tax": "0",
    "payroll_tax_exempt_fraction": "0.3333",
    "payroll_tax_exempt_cap": "500000",
    "payroll_festival_months": "",      # e.g. "2027-03,2027-05"
    "payroll_festival_percent": "100",
}


@lru_cache(maxsize=1)
def tax_tables() -> list[dict]:
    path = Path(__file__).with_name("data") / "tax_bd.json"
    return json.loads(path.read_text(encoding="utf-8"))["tables"]


def tax_year(month: str) -> str:
    """Bangladesh tax year of the *assessment* that income in ``month`` (YYYY-MM) falls into.

    Income from 1 July 2025 to 30 June 2026 is assessed in tax year 2026-27.
    """
    y, m = int(month[:4]), int(month[5:7])
    start = y + 1 if m >= 7 else y
    return f"{start}-{(start + 1) % 100:02d}"


def tax_table_for(month: str) -> dict | None:
    year = tax_year(month)
    return next((t for t in tax_tables() if year in t["tax_years"]), None)


def income_tax(annual_taxable: float, table: dict, category: str = "general") -> float:
    """Yearly tax before rebate, with the minimum tax once income passes the tax-free limit."""
    limit = table["tax_free"].get(category, table["tax_free"]["general"])
    left = float(annual_taxable) - limit
    if left <= 0:
        return 0.0
    tax = 0.0
    for width, rate in table["slabs"]:
        part = left if width is None else min(left, width)
        tax += part * rate / 100
        left -= part
        if left <= 0:
            break
    return round(max(tax, table["minimum_tax"]), 2)


@dataclass
class PayLine:
    code: str
    label: str
    amount: float          # positive = earning, negative = deduction
    basis: str = ""        # human-readable calculation


@dataclass
class PayResult:
    basic: float
    allowances: float
    deductions: float
    net: float
    lines: list[PayLine] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    eligible: bool = True

    def as_dict(self) -> dict:
        return asdict(self)


def employed_days(month: str, joined: str | None) -> tuple[int, int]:
    """(days employed in month, days in month)."""
    y, m = int(month[:4]), int(month[5:7])
    total = calendar.monthrange(y, m)[1]
    try:
        j = date.fromisoformat((joined or "")[:10])
    except ValueError:
        return total, total
    if j > date(y, m, total):
        return 0, total
    return (total - j.day + 1, total) if (j.year, j.month) == (y, m) else (total, total)


def _on(settings: dict, key: str) -> bool:
    return str(settings.get(key, PAYROLL_SETTINGS.get(key, "0"))) == "1"


def _num(settings: dict, key: str) -> float:
    try:
        return float(settings.get(key, PAYROLL_SETTINGS[key]) or 0)
    except ValueError:
        return float(PAYROLL_SETTINGS[key] or 0)


def compute_pay(emp: dict, month: str, settings: dict | None = None, absent_days: int = 0,
                overtime_min: int = 0, loan_emi: float = 0.0, unpaid_leave_days: int = 0) -> PayResult:
    """Pay for one employee and month. Pure: same input, same result."""
    s = {**PAYROLL_SETTINGS, **(settings or {})}
    basic_full, allow_full = float(emp.get("basic") or 0), float(emp.get("allowances") or 0)
    days, total = employed_days(month, emp.get("joined"))
    if days == 0:
        return PayResult(0, 0, 0, 0, [], [f"Joins after {month}"], eligible=False)
    lines: list[PayLine] = []
    warnings: list[str] = []
    ratio = days / total if _on(s, "payroll_prorate_joining") else 1.0
    basic, allow = round(basic_full * ratio, 2), round(allow_full * ratio, 2)
    note = f"{days} of {total} days" if ratio < 1 else "Full month"
    lines.append(PayLine("basic", "Basic", basic, note))
    if allow:
        lines.append(PayLine("allowances", "Allowances", allow, note))

    if overtime_min:
        hours = overtime_min / 60
        if _on(s, "payroll_overtime"):
            hourly = basic_full / max(1.0, _num(s, "payroll_ot_divisor"))
            mult = _num(s, "payroll_ot_multiplier")
            lines.append(PayLine("overtime", "Overtime", round(hourly * mult * hours, 2),
                                 f"{hours:.2f} h × {hourly:.2f} × {mult:g}"))
        else:
            warnings.append(f"{hours:.1f} overtime hours not paid (overtime is off in settings)")

    months = {m.strip() for m in str(s["payroll_festival_months"]).split(",") if m.strip()}
    if month in months:
        joined = (emp.get("joined") or "")[:10]
        last = date(int(month[:4]), int(month[5:7]), total)
        try:
            served = (last - date.fromisoformat(joined)).days
        except ValueError:
            served = 0
        if served >= 365:
            pct = min(100.0, _num(s, "payroll_festival_percent"))  # Rule 111(5): never above monthly basic
            lines.append(PayLine("festival", "Festival bonus", round(basic_full * pct / 100, 2), f"{pct:g}% of basic"))
        else:
            warnings.append("No festival bonus: under one year of service")

    if unpaid_leave_days:
        per_day = basic_full / 30
        lines.append(PayLine("unpaid_leave", "Unpaid leave", -round(min(per_day * unpaid_leave_days, basic), 2),
                             f"{unpaid_leave_days} day(s) × {per_day:.2f} (basic ÷ 30)"))
    if absent_days:
        if _on(s, "payroll_deduct_absence"):
            per_day = basic_full / 30
            lines.append(PayLine("absence", "Absence", -round(per_day * absent_days, 2),
                                 f"{absent_days} day(s) × {per_day:.2f}"))
        else:
            warnings.append(f"{absent_days} absent day(s) not deducted (absence deduction is off in settings)")
    if float(emp.get("deductions") or 0):
        lines.append(PayLine("fixed", "Other deductions", -float(emp["deductions"]), "Fixed monthly"))
    if loan_emi:
        lines.append(PayLine("loan", "Loan instalment", -round(loan_emi, 2), "Approved loan"))
    pf = _num(s, "payroll_pf_percent")
    if pf:
        lines.append(PayLine("pf", "Provident fund", -round(basic * pf / 100, 2), f"{pf:g}% of basic"))
    if _on(s, "payroll_tax"):
        table = tax_table_for(month)
        if table is None:
            warnings.append("No tax table for this month, so tax was not estimated")
        else:
            yearly = (basic_full + allow_full) * 12
            exempt = min(yearly * _num(s, "payroll_tax_exempt_fraction"), _num(s, "payroll_tax_exempt_cap"))
            tax = income_tax(yearly - exempt, table, emp.get("tax_category") or "general")
            if tax:
                lines.append(PayLine("tax", "Income tax (estimate)", -round(tax / 12, 2),
                                     f"Tax year {tax_year(month)}: {tax:,.0f} ÷ 12"))
    earned = sum(x.amount for x in lines if x.amount > 0)
    deducted = -sum(x.amount for x in lines if x.amount < 0)
    net = round(earned - deducted, 2)
    if net < 0:
        warnings.append("Deductions are higher than earnings")
    return PayResult(basic, round(earned - basic, 2), round(deducted, 2), net, lines, warnings)


def loan_installment(principal: float, months: int, paid_so_far: float) -> float:
    """This month's instalment; never more than what is still owed."""
    owed = round(float(principal or 0) - float(paid_so_far or 0), 2)
    if owed <= 0:
        return 0.0
    emi = round(float(principal) / max(1, int(months or 1)), 2)
    # absorb rounding so the last instalment clears the loan
    return owed if owed - emi < 1 else emi


def wage_deadline(month: str, weekly_off: str = "Friday", holidays: set[str] | None = None) -> str:
    """Last lawful payment day: the 7th working day after the wage period (Labour Act s.123)."""
    y, m = int(month[:4]), int(month[5:7])
    d = date(y, m, calendar.monthrange(y, m)[1])
    left = 7
    while left:
        d += timedelta(days=1)
        if d.strftime("%A") != weekly_off and d.isoformat() not in (holidays or set()):
            left -= 1
    return d.isoformat()


WALLETS = ("bKash", "Nagad", "Rocket", "Upay")


def disbursement_rows(items: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split unpaid items into (ready, missing details). Never guesses an account."""
    ready, missing = [], []
    for i in items:
        base = {"employee_id": f"TN-EMP-{i['employee_id']:04d}", "name": i["name"], "amount": round(i["net"], 2)}
        if i["net"] <= 0:
            missing.append({**base, "reason": "Net pay is not above zero"})
        elif i.get("bank_account") and i.get("bank_name"):
            routing = "".join(ch for ch in str(i.get("bank_routing") or "") if ch.isdigit())
            if routing and len(routing) != 9:
                missing.append({**base, "reason": "Routing number must have 9 digits"})
                continue
            ready.append({**base, "channel": "bank", "provider": i["bank_name"], "branch": i.get("bank_branch") or "",
                          "routing": routing, "account": i["bank_account"]})
        elif i.get("wallet_number") and i.get("wallet_provider"):
            num = "".join(ch for ch in str(i["wallet_number"]) if ch.isdigit())
            if len(num) == 13 and num.startswith("880"):
                num = num[2:]
            if len(num) not in (11, 12) or not num.startswith("01"):
                missing.append({**base, "reason": "Wallet number is not a valid mobile number"})
                continue
            ready.append({**base, "channel": "wallet", "provider": i["wallet_provider"], "branch": "", "routing": "",
                          "account": num})
        else:
            missing.append({**base, "reason": "No bank account or wallet on file"})
    return ready, missing
