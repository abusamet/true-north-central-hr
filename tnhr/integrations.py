"""Outbound delivery (email, webhooks) and inbound device push.

Rule: an outbox row is marked ``Sent`` only after a real transport accepted it.
"""
from __future__ import annotations
import base64, hashlib, hmac, ipaddress, json, os, re, smtplib, socket, sqlite3, threading, time, urllib.request
from datetime import datetime
from email.message import EmailMessage
from urllib.parse import urlencode, urlparse

from .brand import token
from .core import esc
from .storage import db, rows

MAX_ATTEMPTS = 5
WEBHOOK_EVENTS = ("application.created", "application.stage_changed", "offer.accepted", "offer.declined",
                  "leave.decided", "payroll.generated", "exam.submitted")
_SENDING = threading.Lock()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------- webhooks ----------
def check_webhook_url(url: str) -> str | None:
    """Reason a URL is refused, or None. Blocks non-HTTPS and private-network targets (SSRF)."""
    lab = os.environ.get("TNHR_WEBHOOK_ALLOW_PRIVATE") == "1"
    try:
        p = urlparse(url)
        port = p.port or (443 if p.scheme == "https" else 80)
    except ValueError:
        return "The webhook address is not valid"
    if p.scheme != "https" and not (lab and p.scheme == "http"):
        return "The webhook address must start with https://"
    if not p.hostname or p.username or p.password:
        return "The webhook address is not valid"
    if lab:
        return None
    try:
        infos = socket.getaddrinfo(p.hostname, port, proto=socket.IPPROTO_TCP)
    except OSError:
        return "The webhook host could not be found"
    if any(not ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos):
        return "The webhook address points to a private network"
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a redirect could lead to a private address
        return None


def sign_payload(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def emit(c: sqlite3.Connection, event: str, payload: dict) -> int:
    """Queue ``event`` for every active webhook subscribed to it (no list = all events)."""
    queued = 0
    for hook in rows(c, "SELECT * FROM hr_records WHERE kind='webhook' AND status='Active' AND deleted_at IS NULL"):
        data = json.loads(hook["data"] or "{}")
        if data.get("events") and event not in data["events"]:
            continue
        body = json.dumps({"event": event, "created": _now(), "data": payload}, sort_keys=True)
        c.execute("INSERT INTO outbox(channel,recipient,subject,body,created) VALUES('webhook',?,?,?,?)",
                  (str(hook["id"]), event, body, _now()))
        queued += 1
    return queued


def _send_webhook(c: sqlite3.Connection, item: dict) -> str | None:
    hook = c.execute("SELECT * FROM hr_records WHERE id=? AND kind='webhook' AND status='Active'"
                     " AND deleted_at IS NULL", (item["recipient"],)).fetchone()
    if not hook:
        return "Webhook was removed"
    data = json.loads(hook["data"] or "{}")
    refused = check_webhook_url(data.get("url", ""))
    if refused:
        return refused
    body = item["body"].encode()
    req = urllib.request.Request(data["url"], data=body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": "TrueNorthHR-Webhook/1",
        "X-TNHR-Event": item["subject"], "X-TNHR-Delivery": str(item["id"]),
        "X-TNHR-Signature": sign_payload(data.get("secret", ""), body)})
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=8) as r:
        return None if 200 <= r.status < 300 else f"HTTP {r.status}"


# ---------- email ----------
def smtp_configured() -> bool:
    return bool(os.environ.get("TNHR_SMTP_HOST"))


def email_html(subject: str | None, body: str | None) -> str:
    """Branded version of a plain message. Styles are inline because mail apps drop style sheets."""
    c, font = token, "Arial,'Noto Sans Bengali',Vrinda,sans-serif"
    paras = "".join(f'<p style="margin:0 0 14px">{esc(p).replace(chr(10), "<br>")}</p>' for p in re.split(r"\n{2,}", (body or "").strip()) if p)
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;background:{c('bg-page')}"><table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center" style="padding:20px 10px">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:{c('bg-surface')};border:1px solid {c('border-subtle')}">
<tr><td style="background:{c('bg-chrome')};border-bottom:3px solid {c('accent')};padding:16px 24px;font:bold 17px {font};color:{c('text-on-chrome-strong')}">TRUE NORTH <span style="color:{c('accent-on-chrome')}">CENTRAL HR</span></td></tr>
<tr><td style="padding:24px;font:16px/1.7 {font};color:{c('text-primary')}"><h1 style="margin:0 0 14px;font:bold 19px/1.5 {font};color:{c('text-heading')}">{esc(subject)}</h1>{paras}</td></tr>
<tr><td style="padding:14px 24px;border-top:1px solid {c('border-subtle')};font:13px/1.6 {font};color:{c('text-muted')}">True North Digital, Human Resources</td></tr>
</table></td></tr></table></body></html>"""


def _send_email(item: dict) -> str | None:
    msg = EmailMessage()
    msg["Subject"] = re.sub(r"[\r\n]+", " ", item["subject"] or "")
    msg["From"] = os.environ.get("TNHR_SMTP_FROM") or os.environ.get("TNHR_SMTP_USER") or "hr@localhost"
    msg["To"] = re.sub(r"[\r\n]+", "", item["recipient"] or "")
    msg.set_content(item["body"] or "")
    msg.add_alternative(email_html(item["subject"], item["body"]), subtype="html")
    port = int(os.environ.get("TNHR_SMTP_PORT", "587"))
    cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with cls(os.environ["TNHR_SMTP_HOST"], port, timeout=15) as s:
        if port != 465 and os.environ.get("TNHR_SMTP_STARTTLS", "1") == "1":
            s.starttls()
        if os.environ.get("TNHR_SMTP_USER"):
            s.login(os.environ["TNHR_SMTP_USER"], os.environ.get("TNHR_SMTP_PASSWORD", ""))
        s.send_message(msg)
    return None


def deliver_outbox(channels: tuple[str, ...] = ("email", "sms", "webhook"), limit: int = 50) -> dict:
    """Try queued items once. Items without a configured transport stay ``Queued`` and untouched."""
    out = {"sent": 0, "failed": 0, "waiting_for_setup": 0}
    with _SENDING:
        c = db()
        try:
            for item in rows(c, "SELECT * FROM outbox WHERE status IN ('Queued','Retry') ORDER BY id LIMIT ?", (limit,)):
                if item["channel"] not in channels:
                    continue
                if item["channel"] == "webhook":
                    send = lambda: _send_webhook(c, item)  # noqa: E731
                elif item["channel"] == "email" and smtp_configured():
                    send = lambda: _send_email(item)  # noqa: E731
                else:  # SMS has no built-in provider adapter
                    out["waiting_for_setup"] += 1
                    continue
                try:
                    error = send()
                except Exception as exc:  # network and server errors are expected here
                    error = f"{type(exc).__name__}: {exc}"[:200]
                tries = (item["attempts"] or 0) + 1
                status = "Sent" if error is None else ("Failed" if tries >= MAX_ATTEMPTS else "Retry")
                c.execute("UPDATE outbox SET status=?,attempts=?,sent_at=?,last_error=? WHERE id=?",
                          (status, tries, _now() if error is None else None, error, item["id"]))
                c.commit()
                out["sent" if error is None else "failed"] += 1
        finally:
            c.close()
    return out


def deliver_soon() -> None:
    """Deliver webhooks (and email when set up) without holding up the request."""
    threading.Thread(target=deliver_outbox, daemon=True).start()


# ---------- device push (ZKTeco "ADMS" style) ----------
_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


def parse_attlog(body: str) -> list[dict]:
    """Parse ATTLOG lines: ``PIN <tab> YYYY-MM-DD HH:MM:SS <tab> state <tab> verify ...``.

    The field order follows common ADMS firmware. It has not been tested here against a physical
    device, so confirm it with yours before relying on it for pay.
    """
    out = []
    for line in body.splitlines():
        parts = [p.strip() for p in line.split("\t")]
        if len(parts) < 2 or not parts[0] or not _STAMP.match(parts[1]):
            continue
        try:
            datetime.fromisoformat(parts[1])
        except ValueError:
            continue
        out.append({"pin": parts[0][:24], "at": parts[1], "state": parts[2] if len(parts) > 2 else ""})
    return out


# ---------- Google sign-in (OAuth 2.0 authorization code flow) ----------
def google_redirect_uri() -> str:
    return os.environ.get("TNHR_PUBLIC_URL", "").rstrip("/") + "/api/auth/google/callback"


def google_auth_url(state: str) -> str:
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "redirect_uri": google_redirect_uri(), "response_type": "code",
        "scope": "openid email profile", "state": state, "prompt": "select_account"})


def google_exchange(code: str) -> dict:
    """Swap the code for an ID token directly with Google and check who it is for.

    The token arrives over TLS from Google itself, which OpenID Connect Core 3.1.3.7 accepts in place
    of a signature check for this flow. Audience, issuer, expiry and verified email are still checked.
    """
    body = urlencode({"code": code, "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
                      "redirect_uri": google_redirect_uri(), "grant_type": "authorization_code"}).encode()
    with urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=body), timeout=10) as r:
        token = json.loads(r.read())["id_token"]
    part = token.split(".")[1]
    info = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    if info.get("aud") != os.environ["GOOGLE_CLIENT_ID"]: raise ValueError("token is for another application")
    if info.get("iss") not in ("https://accounts.google.com", "accounts.google.com"): raise ValueError("unexpected issuer")
    if float(info.get("exp", 0)) < time.time(): raise ValueError("token has expired")
    if info.get("email_verified") is not True or not info.get("email"): raise ValueError("email is not verified")
    return info
