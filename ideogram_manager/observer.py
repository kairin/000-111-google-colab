"""Read-only status projection. The worker never calls the optional viewer."""

import json
import re
import secrets
import sqlite3
import ssl
import time
from contextlib import asynccontextmanager
from ipaddress import ip_address, ip_network

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .privacy import ObserverGrant, token_digest

_FIELDS = (
    "progress",
    "total",
    "elapsed",
    "remaining",
    "verified_saves",
    "reviews",
    "holds",
    "heartbeat",
)
_STATES = (
    "queued",
    "started",
    "running",
    "verified",
    "hold",
    "held",
    "failed",
    "cancelled",
    "finished",
    "released",
    "interrupted",
    "succeeded",
    "completed",
    "saved",
    "pending",
)
_METHODS = (
    "prepare",
    "preview",
    "batch",
    "generation",
    "sampling",
    "vision",
    "encode",
    "depth",
    "detection",
    "mask",
    "review",
    "recovery",
    "release",
    "validate",
    "dry_run",
    "execute",
    "resume",
)


def _events(db, run, after):
    if type(after) is not int or not 0 <= after < 2**63:
        raise ValueError("invalid cursor")
    events = []
    for cursor, raw in db.execute(
        "SELECT cursor,body FROM events WHERE run_id=? AND cursor>? ORDER BY cursor LIMIT 256",
        (run, after),
    ):
        body = json.loads(raw)
        event = {
            "cursor": cursor,
            "state": body["state"] if body.get("state") in _STATES else "pending",
        }
        if body.get("method") in _METHODS:
            event["method"] = body["method"]
        if body.get("release") in (
            "pending",
            "confirmed",
            "unknown",
            "released",
            "failed",
        ):
            event["release"] = body["release"]
        for key in _FIELDS:
            n = body.get(key)
            if type(n) in (float, int) and 0 <= n < 2**53:
                event[key] = n
        events.append(event)
    return events


def replay(journal, run_id, after=0):
    with journal.transaction(write=False) as db:
        return _events(db, run_id, after)


def _reply(body, status=200):
    return JSONResponse(
        body,
        status_code=status,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _deny():
    return _reply({"error": "observer_denied"}, 403)


def register(app, journal, check_workspace):
    with journal.transaction() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS observer_events(digest TEXT PRIMARY KEY REFERENCES observer_grants ON DELETE CASCADE)"
        )

    def cancelled(db, run):
        return (
            db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cancelled_runs'"
            ).fetchone()
            and db.execute(
                "SELECT 1 FROM cancelled_runs WHERE run_id=?", (run,)
            ).fetchone()
        )

    def issue(run_id, expires_at, *, events=False):
        check_workspace()
        token = secrets.token_urlsafe(32)
        grant = ObserverGrant(
            run_id=run_id,
            expires_at=expires_at,
            scope="redacted_status" if events else "counts",
            token_digest=token_digest(token),
        )
        with journal.transaction() as db:
            if (
                cancelled(db, run_id)
                or type(events) is not bool
                or expires_at <= time.time()
                or db.execute(
                    """INSERT INTO observer_grants SELECT ?,run_id,revision,? FROM runs WHERE run_id=?
                AND NOT EXISTS(SELECT 1 FROM operations WHERE run_id=? AND cancelled=1)""",
                    (grant.token_digest, expires_at, run_id, run_id),
                ).rowcount
                != 1
            ):
                raise ValueError("observer unavailable")
            if events:
                db.execute(
                    "INSERT INTO observer_events VALUES(?)", (grant.token_digest,)
                )
        return token

    def revoke(run_id):
        with journal.transaction() as db:
            db.execute("DELETE FROM observer_grants WHERE run_id=?", (run_id,))

    def observe(request):
        auth = request.headers.getlist("authorization")
        route = re.fullmatch(
            r"/observe/([A-Za-z0-9_-]{16,128})(/events)?", request.url.path
        )
        if (
            not route
            or request.method != "GET"
            or len(auth) != 1
            or not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", auth[0])
        ):
            return _deny()
        query = request.url.query
        if query and (not route[2] or not re.fullmatch(r"after=[0-9]{1,18}", query)):
            return _deny()
        run = route[1]
        key = token_digest(auth[0][7:])
        try:
            check_workspace()
            with journal.transaction(write=False) as db:
                if (
                    cancelled(db, run)
                    or not db.execute(
                        """SELECT 1 FROM observer_grants JOIN runs USING(run_id,revision)
                    WHERE digest=? AND run_id=? AND expires>? AND NOT EXISTS(
                    SELECT 1 FROM operations WHERE run_id=? AND cancelled=1)""",
                        (key, run, time.time(), run),
                    ).fetchone()
                ):
                    return _deny()
                if route[2]:
                    if not db.execute(
                        "SELECT 1 FROM observer_events WHERE digest=?", (key,)
                    ).fetchone():
                        return _deny()
                    events = _events(db, run, int(query[6:]) if query else 0)
                    latest = db.execute(
                        "SELECT body FROM events WHERE run_id=? ORDER BY cursor DESC LIMIT 1",
                        (run,),
                    ).fetchone()
                    beat = json.loads(latest[0]).get("heartbeat") if latest else None
                    stale = (
                        type(beat) not in (float, int)
                        or not 0 <= time.time() - beat <= 30
                    )
                    return _reply({"events": events, "stale": stale})
                counts = {
                    state: count
                    for state, count in db.execute(
                        """SELECT state,count(*) FROM operations WHERE run_id=?
                    AND state IN ('queued','running','succeeded','failed','cancelled','interrupted')
                    GROUP BY state""",
                        (run,),
                    )
                }
                return _reply({"counts": counts})
        except PermissionError:
            return _deny()
        except (sqlite3.Error, ValueError, AttributeError, TypeError):
            return _reply({"error": "observer_unavailable"}, 503)

    app.state.issue_observer = issue
    app.state.revoke_observer = revoke
    app.state.observe = observe
    return observe


def private_viewer(app, *, host, tls):
    """Separate ASGI surface for a trusted TLS listener. Never mount manager routes."""
    if (
        not isinstance(tls, ssl.SSLContext)
        or tls.protocol != ssl.PROTOCOL_TLS_SERVER
        or not any(
            ip_address(host) in ip_network(network)
            for network in (
                "10.0.0.0/8",
                "192.168.0.0/16",
                "172.16.0.0/12",
                "127.0.0.0/8",
            )
        )
    ):
        raise ValueError("private TLS required")
    seen = set()

    @asynccontextmanager
    async def lifespan(_):
        try:
            yield
        finally:
            for run in seen:
                app.state.revoke_observer(run)

    viewer = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan)
    viewer.state.tls = tls

    @viewer.middleware("http")
    async def read_only(request: Request, call_next):
        if (
            request.scope.get("scheme") != "https"
            or request.url.hostname != host
            or request.headers.get("origin") is not None
        ):
            return _deny()
        response = app.state.observe(request)
        if response.status_code == 200:
            seen.add(request.url.path.split("/")[2])
        return response

    return viewer
