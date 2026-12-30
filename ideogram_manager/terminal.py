"""Durable local request admission. All runtime capabilities are injected."""

import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .journal import ReconciliationRequired
from .profiles import Alias, Fingerprint, digest


class Request(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")
    request_id: Alias
    profile_id: Alias
    destination_id: Alias
    run_id: Alias
    attempt_id: Alias
    gpu: Alias
    release_digest: Fingerprint
    settings_digest: Fingerprint
    inputs: tuple[Fingerprint, ...]
    outputs: tuple[Alias, ...]
    variants: int = Field(gt=0)
    disk_bytes: int = Field(gt=0)
    transfer_bytes: int = Field(ge=0)
    compute_seconds: int = Field(gt=0)
    estimated_units: float = Field(gt=0, allow_inf_nan=False)
    max_units: float = Field(gt=0, allow_inf_nan=False)
    deadline: int = Field(gt=0)
    reserve: int = Field(gt=0)
    keep_alive: bool = False

    @property
    def plan_digest(self):
        return digest(self.model_dump(mode="json"))

    @model_validator(mode="after")
    def validate_scope(self):
        if self.estimated_units > self.max_units or len(set(self.outputs)) != len(
            self.outputs
        ):
            raise ValueError("invalid budget or output scope")
        return self


def start(journal, request, cli, *, prepare, approve, clock, services):
    """Return the recorded job on replay. Never repeat an uncertain command."""
    from .lifecycle import run_session

    key = request.request_id
    plan = request.plan_digest
    if not request.inputs or not request.outputs:
        return {"state": "empty"}
    with journal.transaction() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS requests(
            id TEXT PRIMARY KEY, run TEXT UNIQUE, attempt TEXT UNIQUE, plan TEXT,
            snapshot TEXT, state TEXT)""")
        db.execute(
            "CREATE TABLE IF NOT EXISTS request_results(id TEXT PRIMARY KEY, outcome TEXT)"
        )
        row = db.execute(
            "SELECT * FROM requests WHERE id=? OR run=? OR attempt=?",
            (key, request.run_id, request.attempt_id),
        ).fetchone()
        if row:
            if row["plan"] != plan:
                raise ReconciliationRequired("conflicting request")
            saved = db.execute(
                "SELECT outcome FROM request_results WHERE id=?", (key,)
            ).fetchone()
            if saved:
                return json.loads(saved[0])
            return {"run_id": row["run"], "state": row["state"]}
        db.execute(
            "INSERT INTO requests VALUES (?,?,?,?,?,'preparing')",
            (key, request.run_id, request.attempt_id, plan, request.model_dump_json()),
        )

    began = clock()
    sequence = 0

    def transition(state, outcome=None):
        nonlocal sequence
        sequence += 1
        now = clock()
        outcome = outcome or {}
        report = {
            "schema_version": 1,
            "run_id": request.run_id,
            "attempt_id": "supervisor-" + plan,
            "sequence": sequence,
            "state": {
                "allocating": "started",
                "identified": "running",
                "inspect": "hold",
                "expired": "hold",
                "complete": "completed",
            }.get(state, state),
            "method": "execute",
            "heartbeat": now,
            "elapsed": max(0, now - began),
            "remaining": max(0, request.deadline - now),
            "release": outcome.get("release", "pending"),
            "verified_saves": len(outcome.get("recovery", {}).get("verified", [])),
            "holds": int(
                state in {"held", "inspect", "expired"}
                or outcome.get("state") == "hold"
            ),
        }
        with journal.transaction() as db:
            db.execute("UPDATE requests SET state=? WHERE id=?", (state, key))
            if outcome:
                db.execute(
                    "INSERT INTO request_results VALUES (?,?)",
                    (key, json.dumps(outcome, allow_nan=False)),
                )
        journal.import_event(report)
        return {"run_id": request.run_id, "state": state}

    try:
        if not clock() + request.compute_seconds < request.deadline - request.reserve:
            return transition("expired")
        proof = prepare(request)
        if proof.get("completed") is True:
            return transition("complete")
        if (
            proof.get("plan_digest") != plan
            or proof.get("release_digest") != request.release_digest
            or proof.get("profile_id") != request.profile_id
            or proof.get("destination_id") != request.destination_id
            or any(
                proof.get(k) is not True
                for k in ("inventory", "readback", "cli", "account", "quota")
            )
            or cli.reserve != request.reserve
            or not cli.usage()["balance"] >= request.estimated_units
            or approve(request, plan) is not True
            or not clock() + request.compute_seconds
            < request.deadline - request.reserve
        ):
            return transition("held")
        resolved = services() if callable(services) else services
        transition("allocating")
        try:
            cli.allocate(
                request.run_id, request.attempt_id, request.gpu, request.deadline
            )
        except ReconciliationRequired:
            # Only the allocator's confirmed endpoint may be stopped.
            row = cli.record(request.attempt_id)
            if (
                row["run_id"] == request.run_id
                and row["endpoint"]
                and row["observed_gpu"] != request.gpu
                and row["deadline"] == request.deadline
            ):
                cli.stop(request.attempt_id)
            raise
        transition("identified")
        result = run_session(cli, request, clock=clock, services=resolved)
        transition(
            "released" if result.get("release") == "released" else "inspect", result
        )
        return result
    except Exception:  # noqa: BLE001 - persist uncertainty for every adapter failure
        transition("inspect")
        raise ReconciliationRequired(
            "inspect original request before continuing"
        ) from None


def rehearse(root, *, fault=None, full=False):
    """Run one reproducible demonstration in an isolated, synthetic workspace."""
    from .adapters.colab import Colab
    from .journal import Journal
    from .rehearsal import RehearsalCLITransport, synthetic_services
    from .storage import private_root

    root = private_root(root / ("full-rehearsal" if full else "synthetic-rehearsal"))
    journal = Journal(root / "state.sqlite")
    if journal.identity is not None:
        raise ValueError("synthetic workspace required")
    transport = RehearsalCLITransport()

    def clock():
        return 100

    request = Request(
        request_id="offline-demo",
        profile_id="fixture-profile-01",
        destination_id="fixture-destination",
        run_id="offline-run-0001",
        attempt_id="a1",
        gpu="L4",
        release_digest=digest("fixture-release"),
        settings_digest=digest("fixture-settings"),
        inputs=(digest("fixture-input"),),
        outputs=tuple(f"variant-{n}" for n in range(4)) if full else ("result",),
        variants=4 if full else 1,
        disk_bytes=4096,
        transfer_bytes=1024,
        compute_seconds=30,
        estimated_units=1,
        max_units=2,
        deadline=300,
        reserve=30,
    )
    cli = Colab(journal, invoke=transport, authorize=lambda *_: True, clock=clock)

    prepared = None

    def services():
        return prepared

    def prepare(req):
        nonlocal prepared
        if full:
            from pathlib import Path

            from .notebook import execute_local

            notebook = Path(__file__).resolve().parents[1] / "notebooks/ideogram.ipynb"
            result = execute_local(
                notebook,
                {"run_id": req.run_id},
                private_root(root / "local"),
                emit=lambda _: None,
                job_id=req.run_id,
                attempt_id=req.attempt_id,
            )
        prepared = synthetic_services(
            cli, request, root, clock=clock, fault=fault, recursive=full
        )
        from .preflight import synthetic_preflight
        from .storage import atomic_write, safe_child

        staged = prepared.staged(req)
        raw = staged["manifest_bytes"]
        if hashlib.sha256(raw).hexdigest() != staged["expected_digest"]:
            return {}
        manifest = safe_child(staged["mounted"], "manifest.json")
        atomic_write(manifest, raw)
        if fault == "changed_asset":
            atomic_write(safe_child(staged["mounted"], "encoder"), b"changed")
        if fault == "missing_model":
            safe_child(staged["mounted"], "model").rename(
                safe_child(staged["mounted"], "omitted-model")
            )
        try:
            prepared, proof = synthetic_preflight(
                cli, req, prepared, manifest_path=manifest, clock=clock, fault=fault,
                notebook_digest=result["prepared_sha256"] if full else None,
            )
        except (ValueError, KeyError, OSError, TypeError):
            return {}
        return proof

    job = start(
        journal,
        request,
        cli,
        prepare=prepare,
        approve=lambda *_: True,
        clock=clock,
        services=services,
    )
    return {
        "synthetic": True,
        "run_id": request.run_id,
        "job": job,
        "allocations": sum(command[1] == "new" for command in transport.calls),
    }
