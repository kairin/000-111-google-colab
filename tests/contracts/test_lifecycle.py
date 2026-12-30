"""No live transport. Exercise the session supervisor from persisted CLI intent."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from ideogram_manager.adapters.colab import Colab
from ideogram_manager.journal import Journal
from ideogram_manager.lifecycle import run_session
from ideogram_manager.rehearsal import RehearsalCLITransport, synthetic_services

pytestmark = pytest.mark.offline


@pytest.fixture
def allocated(private_root, clock):
    transport = RehearsalCLITransport()
    cli = Colab(
        Journal(private_root / "db.sqlite"),
        invoke=transport,
        clock=clock,
        authorize=lambda *_: True,
    )
    request = SimpleNamespace(
        run_id="run",
        attempt_id="a1",
        gpu="L4",
        reserve=30,
        deadline=clock() + 120,
        plan_digest="a" * 64,
        release_digest="b" * 64,
    )
    cli.allocate(request.run_id, request.attempt_id, request.gpu, request.deadline)
    return cli, request


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "nonce",
        "reverse",
        "cuda",
        "manifest",
        "schema",
        "runner",
        "drive",
        "download",
        "stop",
    ],
)
def test_lifecycle(allocated, private_root, clock, fault):
    cli, request = allocated
    services = synthetic_services(cli, request, private_root, clock=clock, fault=fault)
    result = run_session(cli, request, clock=clock, services=services)
    assert result["release"] == ("unknown" if fault == "stop" else "released")
    assert result["state"] == ("completed" if fault is None else "hold")
    if fault in ("nonce", "reverse", "cuda", "manifest", "schema"):
        assert result["execution"] == "held" and not cli.invoke.files
    if fault == "drive":
        assert result["delivery"] == "pending"
        assert services.recovery.status("run", "a1")["pending"]
    if fault == "download":
        assert result["delivery"] == "unrecovered"
    assert sum(row[1] == "new" for row in cli.invoke.calls) == 1
    assert all(row[-1] == "ep-local" for row in cli.invoke.calls if row[1] == "stop")


def test_wrong_owner_never_stopped(allocated, private_root, clock):
    cli, request = allocated
    services = synthetic_services(cli, request, private_root, clock=clock)
    request.run_id = "foreign"
    result = run_session(cli, request, clock=clock, services=services)
    assert result["release"] == "unknown"
    assert not any(row[1] == "stop" for row in cli.invoke.calls)


def test_lease_rechecked_after_staging(allocated, private_root, clock):
    cli, request = allocated
    services = synthetic_services(cli, request, private_root, clock=clock)

    def delayed(req):
        result = services.staged(req)
        clock.advance(90)
        return result

    result = run_session(
        cli, request, clock=clock, services=replace(services, staged=delayed)
    )
    assert result["execution"] == "held" and result["release"] == "released"
    assert not cli.invoke.files


def test_missing_output_never_completes(allocated, private_root, clock):
    cli, request = allocated
    services = synthetic_services(
        cli, request, private_root, clock=clock, fault="missing"
    )
    result = run_session(cli, request, clock=clock, services=services)
    assert result["state"] == "hold" and result["delivery"] == "unrecovered"
    assert result["release"] == "released"


def test_competing_supervisor_cannot_stop_or_dispatch(allocated, private_root, clock):
    cli, request = allocated
    services = synthetic_services(cli, request, private_root, clock=clock)
    observed = []

    def competing(req, paths, deadline):
        observed.append(run_session(cli, request, clock=clock, services=services))
        return services.runner(req, paths, deadline)

    result = run_session(
        cli, request, clock=clock, services=replace(services, runner=competing)
    )
    assert result["state"] == "completed"
    assert observed[0]["reason"] == "inspection_required"
    assert sum(row[1] == "stop" for row in cli.invoke.calls) == 1


def test_runtime_reuses_exact_release_fingerprints(allocated, private_root, clock):
    import json
    from hashlib import sha256

    from ideogram_manager.lifecycle import _resources
    from ideogram_manager.profiles import digest
    from ideogram_manager.releases import check_parity

    cli, request = allocated
    services = synthetic_services(cli, request, private_root, clock=clock)
    staged = services.staged(request)
    with pytest.raises(KeyError):
        _resources(request, services)
    report = json.loads(staged["manifest_bytes"])
    graph = json.loads((staged["mounted"] / "workflow").read_bytes())
    candidate = {
        "commits": dict.fromkeys(("ComfyUI", "DA3", "SAM"), "c" * 40),
        "compatibility": staged["compatibility"],
        "workflow_digest": digest(graph),
        "schema_digest": digest(staged["locked"]),
        "nodes": {"Fixture": {"kind": "builtin"}},
        "models": [
            {**a, "license": "fixture"}
            for a in report["assets"]
            if a["role"] in ("model", "encoder")
        ],
    }
    parity = {
        "candidate": candidate,
        "reviewed": json.loads(json.dumps(candidate)),
        "outputs": staged["outputs"],
        "locked": staged["locked"],
    }
    staged["parity"] = parity
    report["parity"] = check_parity(parity, graph, staged["object_info"])
    request.release_digest = report["release_digest"] = digest(candidate)
    staged["manifest_bytes"] = json.dumps(report).encode()
    staged["expected_digest"] = sha256(staged["manifest_bytes"]).hexdigest()
    paths, expected = _resources(request, services)
    assert paths["runner"].is_file() and expected == {"result.bin"}
    candidate["commits"]["SAM"] = "d" * 40
    with pytest.raises(ValueError):
        _resources(request, services)


@pytest.mark.parametrize(
    "condition,elapsed",
    [
        ("default", 0),
        ("cancel", 5),
        ("release", 5),
        ("expiry", 7),
        ("reserve", 90),
        ("unknown", 0),
        ("clock_stuck", 0),
        ("callback_error", 0),
        ("revoked", 5),
        ("pending", 0),
        ("runner_failed", 0),
        ("nonfinite", 0),
    ],
)
def test_interactive_keep_alive(allocated, private_root, clock, condition, elapsed):
    from ideogram_manager.lifecycle import KeepAlive

    cli, request = allocated
    request.keep_alive = condition != "default"
    start = clock()
    fault = {"pending": "drive", "runner_failed": "runner"}.get(condition)
    services = synthetic_services(cli, request, private_root, clock=clock, fault=fault)
    approvals = []

    def decision(req):
        assert services.recovery.status(req.run_id, req.attempt_id)["verified"]
        assert cli.record(req.attempt_id)["state"] == "active"
        approvals.append(clock())
        if condition == "callback_error":
            raise OSError("synthetic failure")
        if condition == "unknown":
            return None
        if condition in ("cancel", "release") and clock() > start:
            return condition
        return "continue"

    until = start + 7
    if condition == "reserve":
        until = request.deadline + 100
    if condition == "nonfinite":
        until = float("nan")
    policy = KeepAlive(
        until,
        decision,
        (lambda _: None) if condition == "clock_stuck" else clock.advance,
    )
    result = run_session(
        cli,
        request,
        clock=clock,
        services=replace(
            services,
            keep_alive=policy,
            authorize=lambda req: condition != "revoked" or clock() == start,
        ),
    )
    assert clock() == start + elapsed
    assert result["release"] == "released"
    assert cli.record("a1")["deadline"] == start + 120
    assert sum(row[1] == "stop" for row in cli.invoke.calls) == 1
    if condition in ("default", "pending", "runner_failed"):
        assert not approvals
    if condition in ("cancel", "release", "revoked"):
        assert result["keep_alive"] == condition
