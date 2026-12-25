#!/usr/bin/env python3
# Copyright (c) 2026 Abu Samet Ibna Haque. All rights reserved.
"""True North Central HR — original central HR & career portal (sandbox).

Zero-install Python 3.11+ stdlib full-stack: http.server + SQLite.
Run: python3 app.py  ->  http://127.0.0.1:8801

Code lives in the ``tnhr`` package:
  core          pure domain helpers        payroll       pay engine and tax tables
  storage       schema, migrations, seed   security      sign-in, throttling, field access
  services      attendance, automation, AI integrations  email, webhooks, device push
  routes_*      HTTP endpoints             web           HTTP plumbing and static files
Helpers are re-exported here so ``app.<helper>`` keeps working.
"""
from __future__ import annotations
import argparse, logging, os, sqlite3, sys, threading, time
from http.server import ThreadingHTTPServer
from pathlib import Path

from tnhr.core import *      # noqa: F401,F403
from tnhr.core import _RATE, _mins  # noqa: F401
from tnhr.printing import *  # noqa: F401,F403
from tnhr.storage import *   # noqa: F401,F403
from tnhr.queries import *   # noqa: F401,F403
from tnhr.payroll import *   # noqa: F401,F403
from tnhr.security import *  # noqa: F401,F403
from tnhr.integrations import *  # noqa: F401,F403
from tnhr.services import Services
from tnhr.routes_public import PublicRoutes
from tnhr.routes_staff import StaffRoutes
from tnhr.web import WebBase

PORT = int(os.environ.get("TNHR_PORT", "8801"))
HOST = os.environ.get("TNHR_HOST", "127.0.0.1")
log = logging.getLogger("tnhr")


class Handler(PublicRoutes, StaffRoutes, Services, WebBase):
    """All endpoints on one handler; each mixin owns one area."""


def run_due_jobs(actor: str = "scheduler") -> list:
    """Run every automation job that is due. One failing job does not stop the rest."""
    ensure_db()
    c, service, out = db(), Services(), []
    try:
        for j in rows(c, "SELECT * FROM automation_jobs WHERE enabled=1"):
            if job_due(j["last_run"], j["interval_min"], time.time(), True):
                try:
                    out.append(service.run_automation_job(c, j["name"], actor))
                except Exception:
                    log.exception("automation job %s failed", j["name"])
                    c.rollback()
    finally:
        c.close()
    return out


def _scheduler() -> None:
    def loop():
        while True:
            time.sleep(60)
            try:
                run_due_jobs()
                deliver_outbox()
            except Exception:
                log.exception("scheduler pass failed")
    threading.Thread(target=loop, daemon=True).start()


def backup_database(target: str) -> Path:
    """Consistent copy of the whole database, safe while the server is running."""
    dest = Path(target)
    if dest.exists():
        raise SystemExit(f"{dest} already exists; choose another name")
    src = db()
    out = sqlite3.connect(dest)
    with out:
        src.backup(out)
    out.close(); src.close()
    return dest


def main() -> None:
    ap = argparse.ArgumentParser(description="True North Central HR")
    ap.add_argument("--backup", metavar="FILE", help="write a full database copy and exit")
    args = ap.parse_args()
    logging.basicConfig(level=os.environ.get("TNHR_LOG_LEVEL", "INFO").upper(), stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    init_db()
    if args.backup:
        print("Backup written to", backup_database(args.backup))
        return
    if os.environ.get("TNHR_AUTOMATION") == "1":
        _scheduler()
    c = db(); demo = demo_active(c); c.close()
    print(f"True North Central HR -> http://{HOST}:{PORT}{'  (sandbox demo)' if demo else ''}", flush=True)
    if demo and HOST not in ("127.0.0.1", "localhost", "::1"):
        log.warning("Demo accounts with published passwords are active and this server accepts other machines. See TNHR_DEMO in .env.example.")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()
