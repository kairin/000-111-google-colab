"""Single-operator, loopback-only manager. No external clients at import time."""

import json
import re
import secrets
import sqlite3
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from .batch_view import register_batch
from .devices import register_devices
from .inventory import Inventory
from .journal import Journal
from .observer import register as register_observer
from .profiles import RunProfile, digest, private_binding, require_binding
from .storage import private_root

ORIGIN = "http://127.0.0.1:8765"


def problem(status, code, action="Check the request and current run state."):
    return JSONResponse(
        {
            "code": code,
            "message": code.replace("_", " "),
            "affected_ids": [],
            "retryable": status == 503,
            "next_action": action,
        },
        status_code=status,
    )


def mutate(request, body, callback):
    """Commit replay evidence, revision and queued work in one transaction."""
    key = request.headers.get("idempotency-key", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", key):
        return problem(422, "invalid_idempotency_key")
    fingerprint = digest({"path": request.url.path, "body": body})
    with request.app.state.journal.transaction() as db:
        prior = db.execute("SELECT * FROM replays WHERE key=?", (key,)).fetchone()
        if prior:
            if prior["fingerprint"] != fingerprint:
                return problem(409, "idempotency_conflict")
            return JSONResponse(
                json.loads(prior["response"]), status_code=prior["status"]
            )
        status, result = callback(db)
        if status >= 400:
            return problem(status, result)
        db.execute(
            "INSERT INTO replays VALUES(?,?,?,?)",
            (key, fingerprint, status, json.dumps(result)),
        )
    return JSONResponse(result, status_code=status)


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_revision: int = Field(ge=1)
    mode: Literal["validate", "dry_run", "prepare", "execute", "resume"]
    grant_ids: list[str] = Field(default_factory=list)


def _display_state(inventory, run_id, operation):
    """A historical success is not authority for the current inventory."""
    result = operation.get("result") or {}
    state = operation.get("state", "draft")
    if state != "succeeded":
        return state
    if result.get("state") != "ready":
        return result.get("state", state)
    if operation["mode"] != "prepare" or not result.get("plan_digest"):
        return "stale"
    with inventory.transaction() as db:
        row = db.execute(
            "SELECT body FROM snapshots WHERE run=? AND ready=1", (run_id,)
        ).fetchone()
    if row is None:
        return "stale"
    try:
        evidence = json.loads(row["body"])
    except (ValueError, TypeError):
        return "stale"
    expected = {
        "run_id": run_id,
        "plan_digest": result["plan_digest"],
        "attempt_id": operation["operation_id"],
    }
    return (
        "ready"
        if isinstance(evidence, dict)
        and all(evidence.get(k) == v for k, v in expected.items())
        else "stale"
    )


def create_app(
    root: Path,
    token: str,
    *,
    input_sets=("fixture-a",),
    registrations=None,
    resume_inspection=None,
    devices=("local", "colab-l4", "spark", "rtx5090"),
):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", token):
        raise ValueError(
            "Use a random URL-safe manager token of at least 32 characters"
        )
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    journal = Journal(private_root(root) / "manager.sqlite")
    app.state.journal = journal
    inventory = Inventory(root)
    registrations = registrations or {}
    csrf = secrets.token_urlsafe(32)
    with journal.transaction() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS runs (
            run_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, profile TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS replays (
            key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, status INTEGER NOT NULL,
            response TEXT NOT NULL)""")

        db.execute("""CREATE TABLE IF NOT EXISTS observer_grants (
            digest TEXT PRIMARY KEY, run_id TEXT, revision INTEGER, expires INTEGER)""")

    def check_workspace():
        journal.check_profile()
        if private_binding(root) != inventory.identity:
            raise PermissionError("profile changed")

        if registrations:
            for registration in registrations.values():
                manifest = registration.get("manifest", {})
                require_binding(root, manifest.get("binding"),
                                destination=manifest.get("drive_root"))


    observe = register_observer(app, journal, check_workspace)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        h = request.headers
        if h.get("host") != ORIGIN.split("//")[1] or h.get("origin", ORIGIN) != ORIGIN:
            return problem(403, "invalid_origin")
        try:
            check_workspace()
        except PermissionError:
            return problem(403, "profile_required")
        if request.url.path.startswith("/observe"):
            try:
                return observe(request)
            except sqlite3.Error:
                return problem(503, "observer_unavailable")
        shells = {"/batch": "batch.html", "/": "readiness.html", "/devices": "devices.html", "/recovery": "recovery.html"}
        if request.method == "GET" and request.url.path in shells:
            return FileResponse(
                Path(__file__).parent / "ui" / shells[request.url.path],
                headers={
                    "Cache-Control": "no-store",
                    "X-Frame-Options": "DENY",
                    "Referrer-Policy": "no-referrer",
                },
            )
        if not secrets.compare_digest(
            h.get("authorization", "").encode(), ("Bearer " + token).encode()
        ):
            return problem(401, "authentication_required")
        if request.method != "GET" and (
            h.get("origin") != ORIGIN
            or not secrets.compare_digest(
                h.get("x-csrf-token", "").encode(), csrf.encode()
            )
        ):
            return problem(403, "invalid_csrf")
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    register_devices(app, journal)
    register_batch(app, journal, problem)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return problem(422, "invalid_request")

    @app.exception_handler(HTTPException)
    async def missing(request, exc):
        return problem(exc.status_code, "request_rejected")

    @app.exception_handler(PermissionError)
    async def profile_denied(request, exc):
        return problem(403, "profile_required")

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request, exc):
        return problem(503, "journal_unavailable", "Check workspace storage and retry.")

    @app.get("/v1/session")
    def session():
        return {
            "csrf": csrf,
            "inputs": list(input_sets),
            "prepared_inputs": list(registrations),
        }

    @app.post("/v1/runs")
    def create(request: Request, profile: RunProfile):
        data = profile.model_dump(mode="json")
        if (
            data["workflow"] != "ideogram-person-transfer"
            or data["input_set"] not in input_sets
            or not set(data["devices"]).issubset(devices)
        ):
            return problem(422, "unknown_alias")

        def insert(db):
            run_id = uuid4().hex
            db.execute("INSERT INTO runs VALUES(?,1,?)", (run_id, json.dumps(data)))
            return 201, {"run_id": run_id, "revision": 1, "state": "draft"}

        return mutate(request, data, insert)

    def lookup(run_id):
        with journal.transaction(write=False) as db:
            row = db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            raise HTTPException(404)
        return row

    @app.get("/v1/runs/{run_id}/resume-preview")
    def resume_preview(run_id: str):
        """Read-only preview. The browser supplies neither evidence nor grants."""
        from .resume import inspect_resume

        run = lookup(run_id)
        unavailable = {"state": "hold", "reasons": ["inspection_unavailable"],
                       "verified": 0, "active": 0, "ready": 0, "held": 1}
        try:
            if resume_inspection is None:
                return unavailable
            snapshot = resume_inspection.snapshot(run_id)
            if snapshot["run_id"] != run_id or snapshot["revision"] != run["revision"]:
                return unavailable
            result = inspect_resume(
                snapshot, discover=resume_inspection.discover,
                refresh=resume_inspection.refresh, clock=resume_inspection.clock,
            )
            check_workspace()
            if lookup(run_id)["revision"] != run["revision"]:
                return unavailable
        except Exception:  # noqa: BLE001 - suppress private inspection details
            return unavailable
        return {
            "state": result["state"], "reasons": sorted(set(result["held"].values())),
            **{key: len(result[key]) for key in ("verified", "active", "ready", "held")},
        }

    @app.get("/v1/runs/{run_id}/recovery")
    def recovery(run_id: str):
        lookup(run_id)
        with journal.transaction(write=False) as db:
            rows = []
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='recovery'").fetchone():
                rows = db.execute(
                    "SELECT destination,state FROM recovery WHERE run=? ORDER BY destination",
                    (run_id,),
                ).fetchall()
        return {
            "verified": sum(r["state"] == "verified" for r in rows),
            "pending": [r["destination"] for r in rows if r["state"] == "pending"],
            "unrecovered": [r["destination"] for r in rows if r["state"] == "unrecovered"],
            "action": "review" if any(r["state"] == "unrecovered" for r in rows)
            else "local_retry" if any(r["state"] == "pending" for r in rows)
            else "verified" if rows else "inspect",
        }

    @app.get("/v1/runs")
    def history():
        with journal.transaction(write=False) as db:
            return {
                "runs": [
                    dict(row)
                    for row in db.execute(
                        "SELECT run_id,revision FROM runs ORDER BY rowid DESC"
                    )
                ]
            }

    @app.get("/v1/runs/{run_id}")
    def status(run_id: str):
        row = lookup(run_id)
        operations = journal.operations(run_id)
        latest = operations[-1] if operations else {}
        return {
            "run_id": run_id,
            "revision": row["revision"],
            "profile": json.loads(row["profile"]),
            "state": _display_state(inventory, run_id, latest),
            "operations": operations,
            "paid_launch_enabled": False,
        }

    @app.get("/v1/runs/{run_id}/events")
    def events(run_id: str, after: int = 0):
        lookup(run_id)
        if after < 0:
            return problem(422, "invalid_cursor")
        items = journal.events(run_id, after)
        return {"events": items, "next_cursor": items[-1]["cursor"] if items else after}

    @app.post("/v1/runs/{run_id}/actions")
    def action(run_id: str, request: Request, body: Action):
        def submit(db):
            row = db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if not row:
                return 404, "unknown_run"
            if row["revision"] != body.expected_revision:
                return 409, "stale_revision"
            profile = json.loads(row["profile"])
            if body.mode in ("execute", "resume") or body.grant_ids:
                return 403, "hosted_execution_disabled"
            config = registrations.get(profile["input_set"])
            if body.mode == "prepare" and not config:
                return 403, "local_configuration_required"
            if db.execute(
                "SELECT 1 FROM operations WHERE run_id=? AND state IN ('queued','running','interrupted')",
                (run_id,),
            ).fetchone():
                return 409, "reconcile_active_operation"
            payload = {
                "profile": profile,
                "mode": body.mode,
                "config_digest": digest(config)
                if config and body.mode == "prepare"
                else None,
            }
            operation = journal.enqueue(db, run_id, body.mode, payload)
            db.execute("UPDATE runs SET revision=revision+1 WHERE run_id=?", (run_id,))
            return 202, {
                "operation_id": operation,
                "revision": row["revision"] + 1,
                "state": "queued",
                "evidence": f"/v1/runs/{run_id}/events",
            }

        return mutate(request, body.model_dump(), submit)

    return app
