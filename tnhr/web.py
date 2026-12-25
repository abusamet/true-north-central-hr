"""HTTP plumbing: request parsing, responses, compression, caching, static files and errors."""
from __future__ import annotations
import gzip, hashlib, html, json, logging, mimetypes, os, re, secrets, sqlite3, time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__
from .brand import token
from .integrations import deliver_soon
from .security import SESSION_TTL
from .storage import ROOT, db, ensure_db

log = logging.getLogger("tnhr")
STATIC = ROOT / "static"
MAX_BODY = 4 * 1024 * 1024
MAX_BACKUP_BODY = 64 * 1024 * 1024
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
mimetypes.add_type("application/manifest+json", ".webmanifest")
_STATIC_CACHE: dict[str, tuple[tuple[float, str], bytes, bytes, str]] = {}


class FriendlyError(Exception):
    """An error whose message is safe and useful to show."""

    def __init__(self, message: str, code: int = 400, **extra):
        super().__init__(message)
        self.message, self.code, self.extra = message, code, extra


_VERSION: tuple[float, str] = (0.0, "")


def asset_version() -> str:
    """Short hash of all static files, used to bust caches after an update. Checked at most once a second."""
    global _VERSION
    if time.monotonic() - _VERSION[0] < 1 and _VERSION[1]:
        return _VERSION[1]
    _VERSION = (time.monotonic(), _asset_hash())
    return _VERSION[1]


def _asset_hash() -> str:
    stamp = "".join(f"{p.relative_to(STATIC)}{p.stat().st_mtime_ns}" for p in sorted(STATIC.rglob("*")) if p.is_file())
    return hashlib.sha256(stamp.encode()).hexdigest()[:10]


class WebBase(BaseHTTPRequestHandler):
    """Base handler. Subclasses provide ``dispatch``."""
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "TrueNorthHR", ""
    timeout = 30

    def log_message(self, *a):
        pass

    # ---------- responses ----------
    def _send(self, body: bytes, ctype: str, code: int = 200, headers: dict | None = None):
        headers = dict(headers or {})
        if len(body) > 1024 and "Content-Encoding" not in headers and \
                "gzip" in self.headers.get("Accept-Encoding", "") and not ctype.startswith("image/png"):
            body = gzip.compress(body, 5, mtime=0)
            headers["Content-Encoding"] = "gzip"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=(self)")
        self.send_header("Vary", "Accept-Encoding")
        headers.setdefault("Cache-Control", "no-store")
        if ctype.startswith("text/html"):
            headers.setdefault("Content-Security-Policy", CSP)
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        self._status = code

    def send_json(self, obj, code=200, headers=None):
        self._send(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", code, headers)

    def send_text(self, text, ctype="text/html; charset=utf-8", code=200, headers=None):
        self._send(text.encode(), ctype if "charset" in ctype else ctype + "; charset=utf-8", code, headers)

    def send_static(self, rel: str) -> bool:
        """Serve a file from ``static/`` with an ETag. Returns False when it does not exist."""
        path = (STATIC / rel).resolve()
        if STATIC.resolve() not in path.parents or not path.is_file():
            return False
        mtime = path.stat().st_mtime
        # A page and its modules must carry one version. If any file changed, a file that did not change is stamped again too,
        # or the browser would load core.js twice under two addresses.
        stamped = path.suffix in (".html", ".js", ".webmanifest")
        mtime = (mtime, asset_version() if stamped else "")
        hit = _STATIC_CACHE.get(rel)
        if not hit or hit[0] != mtime:
            raw = path.read_bytes()
            if stamped:
                raw = raw.replace(b"__ASSET_VERSION__", asset_version().encode()).replace(b"__APP_VERSION__", __version__.encode()).replace(b"__THEME_COLOR__", token("bg-chrome").encode()).replace(b"__PUBLIC_URL__", html.escape(os.environ.get("TNHR_PUBLIC_URL", "").rstrip("/")).encode())
            hit = _STATIC_CACHE[rel] = (mtime, raw, gzip.compress(raw, 9, mtime=0), '"' + hashlib.sha256(raw).hexdigest()[:20] + '"')
        _, raw, packed, etag = hit
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            ctype += "; charset=utf-8"
        # version-stamped URLs never change; everything else is revalidated
        cache = "public, max-age=31536000, immutable" if "v=" in urlparse(self.path).query else "no-cache"
        head = {"ETag": etag, "Cache-Control": cache}
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag); self.send_header("Cache-Control", cache); self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        small = len(packed) < len(raw) and "gzip" in self.headers.get("Accept-Encoding", "")
        if small:
            head["Content-Encoding"] = "gzip"
        elif len(raw) <= 1024 or ctype.startswith(("image/png", "font/")):
            pass
        self._send(packed if small else raw, ctype, 200, head)
        return True

    # ---------- request ----------
    def client_ip(self) -> str:
        if os.environ.get("TNHR_TRUST_PROXY") == "1":
            fwd = self.headers.get("X-Forwarded-For", "").split(",")[-1].strip()
            if fwd:
                return fwd
        return self.client_address[0]

    def bearer(self) -> str:
        auth = self.headers.get("Authorization", "")
        return auth[7:].strip() if auth.startswith("Bearer ") else ""

    def raw_body(self, limit: int = MAX_BODY) -> bytes:
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            raise FriendlyError("Invalid request", 400)
        if n < 0 or n > limit:
            self.close_connection = True
            raise FriendlyError("The request is too large", 413)
        return self.rfile.read(n) if n else b""

    def body_json(self, limit: int = MAX_BODY) -> dict:
        raw = self.raw_body(limit)
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except ValueError:
            raise FriendlyError("The request body is not valid JSON", 400)
        if not isinstance(data, dict):
            raise FriendlyError("The request body must be a JSON object", 400)
        return data

    def current_user(self, c):
        """Signed-in user. Tokens are accepted only in the Authorization header, never in a URL."""
        tok = self.bearer()
        if not tok:
            return None
        r = c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.created>=?"
                      " AND COALESCE(u.status,'Active')='Active' AND u.deleted_at IS NULL",
                      (tok, time.time() - SESSION_TTL)).fetchone()
        return dict(r) if r else None

    def require(self, c, roles=None):
        u = self.current_user(c)
        if not u:
            self.send_json({"error": "Login required"}, 401)
            return None
        if roles and u["role"] not in roles:
            self.send_json({"error": "Forbidden for role " + u["role"]}, 403)
            return None
        return u

    # ---------- entry ----------
    def do_GET(self): self.route("GET")
    def do_HEAD(self): self.route("GET")
    def do_POST(self): self.route("POST")
    def do_PUT(self): self.route("PUT")
    def do_DELETE(self): self.route("DELETE")

    def route(self, method):
        started, self._status = time.time(), 0
        parsed = urlparse(self.path)
        path = re.sub(r"/{2,}", "/", parsed.path).rstrip("/") or "/"
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        c = None
        try:
            if method == "GET" and (path == "/" or path.startswith("/static/") or path in ("/sw.js", "/manifest.webmanifest", "/favicon.ico")):
                rel = {"/": "index.html", "/sw.js": "sw.js", "/manifest.webmanifest": "manifest.webmanifest",
                       "/favicon.ico": "icons/icon.svg"}.get(path) or path[8:]
                if not self.send_static(rel):
                    self.send_json({"error": "Not found"}, 404)
                return
            ensure_db()
            c = db()
            self.dispatch(method, path, qs, c)
        except FriendlyError as e:
            self.send_json({"error": e.message, **e.extra}, e.code)
        except KeyError as e:
            self.send_json({"error": f"Missing required field: {str(e.args[0])[:40]}"}, 400)
        except (ValueError, TypeError) as e:
            log.info("bad input on %s %s: %s", method, path, e)
            self.send_json({"error": "Some of the information entered is not valid. Check dates and numbers."}, 400)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except sqlite3.OperationalError as e:
            log.error("database error on %s %s: %s", method, path, e)
            self.send_json({"error": "The database is busy. Please try again."}, 503)
        except Exception:
            ref = secrets.token_hex(4)
            log.exception("unhandled error %s on %s %s", ref, method, path)
            self.send_json({"error": f"Something went wrong. Please try again (reference {ref})."}, 500)
        finally:
            if c is not None:
                c.close()
            if self.__dict__.pop("_deliver", False):
                deliver_soon()
            if log.isEnabledFor(logging.DEBUG):
                log.debug("%s %s %s %.1fms", method, path, self._status, (time.time() - started) * 1000)
