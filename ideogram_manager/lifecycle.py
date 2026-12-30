"""Supervise one already allocated session with injected, bounded services."""

import json
import math
import secrets
from collections.abc import Callable
from dataclasses import dataclass

from .adapters.resources import resolve
from .parity import verify_graph
from .recovery import Recovery
from .releases import check_parity


@dataclass(frozen=True)
class KeepAlive:
    """Trusted operator policy. Wait must return within the supplied seconds."""

    until: float
    decision: Callable
    wait: Callable


@dataclass(frozen=True)
class SessionServices:
    local_write: Callable
    remote_read: Callable
    remote_write: Callable
    local_read: Callable
    compute: Callable
    staged: Callable
    runner: Callable
    inventory_digest: Callable
    recovery: Recovery
    authorize: Callable
    keep_alive: KeepAlive | None = None


def _interactive(request, services, clock, until, checkpoint):
    policy = services.keep_alive
    if policy is None or getattr(request, "keep_alive", False) is not True:
        return "disabled"
    if type(policy.until) not in (float, int) or not math.isfinite(policy.until):
        return "invalid"
    limit = min(policy.until, until)
    while clock() < limit:
        if services.authorize(request) is not True:
            return "revoked"
        decision = policy.decision(request)
        if decision in ("cancel", "release"):
            return decision
        if decision != "continue":
            return "invalid"
        checkpoint()
        before = clock()
        if before >= limit:
            break
        policy.wait(min(5, limit - before))
        if not clock() > before:
            return "clock_stalled"
    return "expired"


def _check(ok):
    if not ok:
        raise ValueError("session evidence incomplete")


def _resources(req, services, *, fixture=False):
    staged = services.staged(req)
    report = json.loads(staged["manifest_bytes"])
    for key in ("run_id", "attempt_id", "plan_digest", "release_digest"):
        _check(report[key] == getattr(req, key))
    resolved = resolve(
        staged["manifest_bytes"],
        staged["expected_digest"],
        mounted=staged["mounted"],
        vm=staged["vm"],
        compatibility=staged["compatibility"],
        mount_verified=True,
    )
    paths = resolved["paths"]
    (workflow,) = [a for a in report["assets"] if a["role"] == "workflow"]
    graph = json.loads(paths[workflow["name"]].read_bytes())
    evidence = report["parity"]
    _check(evidence["release_digest"] == req.release_digest)
    if fixture and "parity" not in staged:
        # Only the synthetic transport supplies the minimal rehearsal graph.
        actual = verify_graph(
            graph, staged["locked"], staged["object_info"], staged["outputs"]
        )
        _check(actual == evidence["nodes"])
    else:
        parity = staged["parity"]
        _check(parity["candidate"]["compatibility"] == staged["compatibility"])
        # check_parity applies the same reviewed pins, graph and release dependency
        # mapping as Prepare. The object_info observation must be fresh.
        _check(check_parity(parity, graph, staged["object_info"]) == evidence)
    expected = report["expected_outputs"]
    _check(
        isinstance(expected, list) and expected and len(expected) == len(set(expected))
    )
    return paths, set(expected)


def run_session(cli, request, *, clock, services):
    """Use only the caller's existing attempt. Never replay an uncertain action."""
    run, attempt = request.run_id, request.attempt_id
    result = {
        "state": "hold",
        "reason": "ownership",
        "execution": "held",
        "delivery": "none",
        "release": "unknown",
        "recovery": {"verified": [], "pending": [], "unrecovered": []},
    }
    owned = False
    dispatched = False
    expected = set()

    def checkpoint():
        _check(clock() < until and services.authorize(request) is True)
        status = cli.status(attempt)
        _check(status["endpoint"] == row["endpoint"] and not status["busy"])
        _check(cli.usage(until=until)["balance"] > 0)
        _check(clock() < until)

    def challenge():
        first, second = secrets.token_hex(32), secrets.token_hex(32)
        checkpoint()
        services.local_write(request, first)
        _check(services.remote_read(request) == first)
        checkpoint()
        services.remote_write(request, second)
        _check(services.local_read(request) == second)
        return clock() < until

    try:
        row = cli.record(attempt)
        _check(
            row["run_id"] == run and row["attempt_id"] == attempt and row["endpoint"]
        )
        if row["state"] == "released":
            result["release"] = "released"
            return result
        _check(row["state"] in ("identified", "active"))
        # A duplicate supervisor cannot dispatch or stop the first supervisor's session.
        # An interrupted owner must reconcile its persisted intent before any replay.
        result["reason"] = "inspection_required"
        with cli.journal.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS session_supervision(
                attempt TEXT PRIMARY KEY, run TEXT NOT NULL, plan TEXT NOT NULL,
                release_digest TEXT NOT NULL, endpoint TEXT NOT NULL)""")
            inserted = db.execute(
                "INSERT OR IGNORE INTO session_supervision VALUES(?,?,?,?,?)",
                (
                    attempt,
                    run,
                    request.plan_digest,
                    request.release_digest,
                    row["endpoint"],
                ),
            )
            _check(inserted.rowcount == 1)
        owned = True
        result["reason"] = "lease"
        _check(
            row["deadline"] == request.deadline
            and request.reserve == cli.reserve
            and math.isfinite(request.deadline)
            and 0 < request.reserve < math.inf
        )
        until = row["deadline"] - request.reserve
        _check(row["observed_gpu"] == row["gpu"] == request.gpu)
        checkpoint()
        result["reason"] = "mount"
        if row["state"] == "identified":
            cli.mount(attempt, verify=challenge)
        else:
            _check(challenge())
        checkpoint()
        result["reason"] = "compute"
        proof = services.compute(request)
        _check(proof["gpu"] == request.gpu and proof["cuda"] is True)
        checkpoint()
        result["reason"] = "parity"
        from .rehearsal import RehearsalCLITransport

        paths, expected = _resources(
            request, services, fixture=type(cli.invoke) is RehearsalCLITransport
        )
        checkpoint()
        result["reason"] = "runner"
        result["execution"] = "unknown"
        dispatched = True
        _check(services.runner(request, paths, until) is True and clock() < until)
        result["execution"] = "completed"
        result["reason"] = "delivery"
    except Exception:  # noqa: BLE001 - never expose provider exceptions
        result["state"] = "hold"
    finally:
        if owned:
            if dispatched:
                result["delivery"] = "unrecovered"
                try:
                    _check(clock() < row["deadline"])
                    checksum = services.inventory_digest(request)
                    _check(clock() < row["deadline"])
                    captured = services.recovery.capture(cli, run, attempt, checksum)
                    result["recovery"] = captured
                    prefix = f"Results/{run}/{attempt}/"
                    delivered = set(captured["verified"]) | set(captured["pending"])
                    _check({prefix + name for name in expected} <= delivered)
                    if not captured["unrecovered"] and (
                        captured["verified"] or captured["pending"]
                    ):
                        result["delivery"] = (
                            "pending" if captured["pending"] else "verified"
                        )
                except Exception:  # noqa: BLE001 - recovery cannot suppress targeted release
                    result["reason"] = "recovery"
            if result["execution"] == "completed" and result["delivery"] == "verified":
                try:
                    result["keep_alive"] = _interactive(
                        request, services, clock, until, checkpoint
                    )
                except Exception:  # noqa: BLE001 - operator or status loss must still release
                    result["keep_alive"] = "unavailable"
            try:
                cli.stop(attempt)
                if cli.record(attempt)["state"] == "released":
                    result["release"] = "released"
            except Exception:  # noqa: BLE001 - a missing response never certifies shutdown
                result["reason"] = "release"
    if (result["execution"], result["delivery"], result["release"]) == (
        "completed",
        "verified",
        "released",
    ):
        result.update(state="completed", reason=None)
    return result
