"""Reopen staged evidence before allocation. All rehearsal data stays local."""

import hashlib
import json
import secrets
import tempfile
from dataclasses import replace
from pathlib import Path

from .packages import validate_assets
from .parity import verify_graph
from .releases import check_parity
from .storage import atomic_write, private_root, safe_child


def _require(condition):
    if not condition:
        raise ValueError("preflight evidence mismatch")


def computation_proof(gpu, kernel):
    """Challenge the injected compute endpoint and verify a fresh dot product."""
    nonce = secrets.token_hex(32)
    x, y = ([secrets.randbelow(127) + 1 for _ in range(8)] for _ in range(2))
    expected = sum(a * b for a, b in zip(x, y, strict=True))
    result = kernel(gpu, nonce, x, y)
    _require(
        isinstance(result, dict)
        and result.get("nonce") == nonce
        and result.get("gpu") == gpu
        and type(result.get("value")) is int
        and result["value"] == expected
        and result.get("synchronized") is True
    )
    return {
        "gpu": gpu,
        "cuda": True,
        "challenge_digest": hashlib.sha256(nonce.encode()).hexdigest(),
    }


def synthetic_kernel(gpu, nonce, x, y):
    """CPU arithmetic for offline protocol tests only. No hardware claim."""
    value = 0
    for i, element in enumerate(x):
        value += element * y[i]
    return {"nonce": nonce, "gpu": gpu, "value": value, "synchronized": True}


def refresh(request, staged, manifest_path, *, notebook_digest=None, fixture=False):
    """Require the independently pinned manifest and all current staged files."""
    raw = manifest_path.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == staged["expected_digest"])
    report = json.loads(raw)
    _require(report["schema_version"] == 2 and not report.get("planned_downloads"))
    for key in ("run_id", "attempt_id", "plan_digest", "release_digest"):
        _require(report[key] == getattr(request, key))
    _require(report["compatibility"] == staged["compatibility"])
    validate_assets(
        report["assets"],
        report["compatibility"],
        reference=report["requires_reference"],
    )
    graphs = []
    for item in report["assets"]:
        source = safe_child(staged["mounted"], item["path"])
        _require(source.is_file() and source.stat().st_size == item["size"])
        with source.open("rb") as stream:
            _require(
                hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"]
            )
        if item["role"] == "workflow":
            graphs.append(json.loads(source.read_bytes()))
        if item["role"] == "notebook" and notebook_digest is not None:
            _require(item["sha256"] == notebook_digest)
    (graph,) = graphs
    _require(report["parity"]["release_digest"] == request.release_digest)
    if fixture and "parity" not in staged:
        _require(
            verify_graph(
                graph, staged["locked"], staged["object_info"], staged["outputs"]
            )
            == report["parity"]["nodes"]
        )
    else:
        _require(
            check_parity(staged["parity"], graph, staged["object_info"])
            == report["parity"]
        )
    return raw


def check_writers(first_write, second_read, second_write, first_read):
    """Use independent callbacks so neither writer can self-certify readback."""
    first, second = secrets.token_bytes(32), secrets.token_bytes(32)
    first_write(first)
    _require(second_read() == first)
    second_write(second)
    _require(first_read() == second)


def synthetic_preflight(
    cli, req, services, *, manifest_path, clock, fault=None, notebook_digest=None
):
    """Verify the local storage rehearsal and install its runtime challenge."""
    from .rehearsal import RehearsalCLITransport

    _require(type(cli.invoke) is RehearsalCLITransport)
    staged = services.staged(req)
    raw = refresh(
        req, staged, manifest_path, notebook_digest=notebook_digest, fixture=True
    )
    with tempfile.TemporaryDirectory(dir=private_root(staged["mounted"])) as tmp:
        outbound, inbound = Path(tmp) / "out", Path(tmp) / "in"
        check_writers(
            lambda value: atomic_write(outbound, value),
            lambda: b"" if fault == "probe_write" else outbound.read_bytes(),
            lambda value: atomic_write(inbound, value),
            lambda: b"" if fault == "probe_return" else inbound.read_bytes(),
        )
    until = req.deadline - req.reserve
    _require(clock() < until)
    version = cli.invoke(["colab", "version"], until - clock())
    usage = cli.usage(until=until)
    # Only these two synthetic aliases are authorized in the offline demo.
    account = (req.profile_id, req.destination_id) == (
        "fixture-profile-01",
        "fixture-destination",
    )
    proof = {
        "plan_digest": req.plan_digest,
        "release_digest": req.release_digest,
        "profile_id": req.profile_id,
        "destination_id": req.destination_id,
        "inventory": bool(raw),
        "readback": manifest_path.read_bytes() == raw,
        "cli": version == "Version: 0.8.1" and fault != "capability",
        "quota": usage["balance"] >= req.estimated_units and fault != "quota",
        "account": account and fault != "wrong_account",
    }

    def compute(request):
        observed = services.compute(request)
        _require(observed["gpu"] == request.gpu and observed["cuda"] is True)

        def kernel(*args):
            result = synthetic_kernel(*args)
            if fault == "calculation":
                result["value"] += 1
            return result

        return computation_proof(request.gpu, kernel)

    def reopen(request):
        return services.staged(request) | {"manifest_bytes": manifest_path.read_bytes()}

    return replace(services, compute=compute, staged=reopen), proof
