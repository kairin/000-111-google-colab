"""Synthetic, process-local CLI and staged fixture for terminal rehearsals."""

import json
from hashlib import sha256
from pathlib import Path

from .lifecycle import SessionServices
from .parity import verify_graph
from .recovery import Recovery
from .storage import atomic_write, private_root


class RehearsalCLITransport:
    def __init__(self):
        self.calls = []
        self.files = {}
        self.name = None
        self.gpu = None
        self.fault = None

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        if argv[0] != "colab" or timeout <= 0:
            raise OSError("invalid rehearsal")
        op = argv[1]
        listing = f"[{self.name}] ep-local | Hardware: {self.gpu} | Shape: Standard | Variant: GPU"
        if op == "sessions":
            return (
                listing if self.name else "[colab] No active sessions found on server."
            )
        if op == "version":
            return "Version: 0.8.1"
        if op == "usage":
            return f"Current balance: 100.00 compute units\nUsage rate: 1.00/hr\nActive assignments: {int(bool(self.name))}"
        if op == "new" and self.name is None:
            self.name, self.gpu = argv[3], argv[5]
            return f"[colab] Creating session '{self.name}'...\n[colab] Session READY."
        if not self.name or argv[2:4] != [
            "-s",
            "ep-local" if op == "stop" else self.name,
        ]:
            raise OSError("foreign rehearsal session")
        if op == "status":
            return listing + " | Status: IDLE"
        if op == "stop":
            if self.fault != "stop":
                self.name = None
            return ""
        if op == "drivemount":
            return ""
        if op == "download" and self.fault != "download" and argv[4] in self.files:
            Path(argv[5]).write_bytes(self.files[argv[4]])
            return ""
        raise OSError("unsupported rehearsal operation")


class _Copies:
    def __init__(self, transport):
        self.transport = transport

    def inspect(self, path):
        if self.transport.fault == "drive":
            raise OSError("simulated outage")
        data = self.transport.files.get("/content/" + path)
        if data is not None:
            return {"size": len(data), "sha256": sha256(data).hexdigest()}


def synthetic_services(cli, request, root, *, clock, fault=None, recursive=False):
    """Provide an in-process simulation. Never accept a real transport."""
    transport = cli.invoke
    if type(transport) is not RehearsalCLITransport:
        raise ValueError("synthetic transport required")
    transport.fault = fault
    base = private_root(
        Path(root) / "rehearsal" / sha256(request.attempt_id.encode()).hexdigest()
    )
    mounted = private_root(base / "mount")
    vm = private_root(base / "vm")
    probe = {}
    schema = {"Fixture": {"input": {"required": {}}, "output": [], "output_node": True}}
    graph = {"1": {"class_type": "Fixture", "inputs": {}}}
    lock = {"python": "3.12", "platform": "linux", "cuda": "12.6", "torch": "2.7"}
    assets = []
    for role in [
        "runner",
        "input",
        "model",
        "encoder",
        "node",
        "library",
        "workflow",
        "notebook",
    ]:
        raw = {"workflow": json.dumps(graph).encode(), "notebook": b'{"cells":[]}'}.get(
            role, b"pass"
        )
        if role == "notebook" and recursive:
            raw = (root / "local" / "ideogram.prepared.ipynb").read_bytes()
        atomic_write(mounted / role, raw)
        assets.append(
            {
                "role": role,
                "path": role,
                "name": role,
                "size": len(raw),
                "sha256": sha256(raw).hexdigest(),
                "schema": "v1",
                "revision": "fixture",
                "compatibility": lock,
            }
        )
    names = [f"variant-{n}.bin" for n in range(4)] if recursive else ["result.bin"]
    manifest = {
        "run_id": request.run_id,
        "attempt_id": request.attempt_id,
        "release_digest": request.release_digest,
        "plan_digest": request.plan_digest,
        "compatibility": lock,
        "assets": assets,
        "schema_version": 2,
        "requires_reference": False,
        "expected_outputs": names
        if fault != "missing"
        else ["result.bin", "other.bin"],
        "parity": {
            "release_digest": request.release_digest,
            "nodes": verify_graph(graph, schema, schema, ["1"]),
        },
    }
    raw = json.dumps(manifest).encode()
    staged = {
        "manifest_bytes": raw,
        "expected_digest": sha256(raw).hexdigest() if fault != "manifest" else "0" * 64,
        "mounted": mounted,
        "vm": vm,
        "compatibility": lock,
        "locked": schema,
        "outputs": ["1"],
        "object_info": {} if fault == "schema" else schema,
    }
    prefix = f"/content/Results/{request.run_id}/{request.attempt_id}/"

    def runner(req, paths, until):
        if (
            req != request
            or clock() >= until
            or paths["runner"].read_bytes() != b"pass"
        ):
            return False
        if recursive:
            from .batch import process
            from .queue import BatchQueue

            def task(index):
                return {
                    "source": "fixture",
                    "references": ["donor"],
                    "edit": "fixture",
                    "variant": index,
                    "seed": 100 + index,
                    "selection": "fixture",
                }

            queue = BatchQueue(cli.journal, clock=clock)
            queue.start(req.run_id, [task(0), task(1)], limit=4)
            queue.close_producer(req.run_id)
            checked = set()

            def submit(row):
                transport.files[prefix + names[row["variant"]]] = row[
                    "item_id"
                ].encode()
                return "prompt-" + row["item_id"]

            def verify(row, prompt):
                if (
                    prompt != "prompt-" + row["item_id"]
                    or transport.files.get(prefix + names[row["variant"]])
                    != row["item_id"].encode()
                ):
                    return False
                checked.add(row["variant"])
                return True

            def approve(action, row):
                if action == "batch" and 0 not in checked:
                    return False
                return (
                    row["variant"] in range(4)
                    and cli.authorize(req.run_id, req.attempt_id, action) is True
                )

            status = process(
                queue,
                req.run_id,
                clock=clock,
                until=until,
                authorize=approve,
                submit=submit,
                verify=verify,
                followups=lambda row: [task(2), task(3)] if row["variant"] == 1 else [],
            )
            if not status["complete"] or len(checked) != 4:
                return False
        else:
            transport.files[prefix + "result.bin"] = b"synthetic-output"
        transport.files[prefix + "inventory.json"] = json.dumps(
            {
                "run_id": req.run_id,
                "attempt_id": req.attempt_id,
                "files": [
                    {
                        "relative_path": name,
                        "size": len(transport.files[prefix + name]),
                        "sha256": sha256(transport.files[prefix + name]).hexdigest(),
                    }
                    for name in names
                ],
            }
        ).encode()
        return fault != "runner"

    return SessionServices(
        local_write=lambda req, value: probe.update(local=value),
        remote_read=lambda req: "wrong" if fault == "nonce" else probe["local"],
        remote_write=lambda req, value: probe.update(remote=value),
        local_read=lambda req: "wrong" if fault == "reverse" else probe["remote"],
        compute=lambda req: {"gpu": req.gpu, "cuda": fault != "cuda"},
        staged=lambda req: staged,
        runner=runner,
        inventory_digest=lambda req: sha256(
            transport.files[prefix + "inventory.json"]
        ).hexdigest(),
        recovery=Recovery(cli.journal, _Copies(transport), clock=clock),
        authorize=lambda req: (
            req == request and cli.authorize(req.run_id, req.attempt_id, "exec") is True
        ),
    )
