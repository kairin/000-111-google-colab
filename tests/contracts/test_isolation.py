"""Exercise the two-way isolation matrix using only synthetic profiles."""

import hashlib
import json

import pytest

from ideogram_manager.adapters.rclone import Rclone
from ideogram_manager.approvals import Approvals
from ideogram_manager.inventory import Inventory
from ideogram_manager.journal import Journal
from ideogram_manager.profiles import require_binding
from ideogram_manager.staging import stage
from ideogram_manager.storage import atomic_write
from ideogram_manager.storage import private_root as make_root


def register(root, name, revision=1):
    binding = {
        "profile_id": name * 16,
        "destination_id": name * 20,
        "rclone_remote_alias": "shared",
        "config_revision": revision,
    }
    doc = {"binding": binding, "drive_root": "shared:" + name}
    atomic_write(root / "privacy-profile.json", json.dumps(doc).encode())
    return doc


def snapshot(root):
    return {
        f.relative_to(root): hashlib.sha256(f.read_bytes()).digest()
        for f in root.rglob("*")
        if f.is_file()
    }


@pytest.mark.parametrize("source,target", [("A", "B"), ("B", "A")])
@pytest.mark.parametrize(
    "operation",
    [
        "inventory",
        "reader",
        "stage",
        "run",
        "resume",
        "grant",
        "session",
        "result",
        "viewer",
        "allocation",
    ],
)
def test_denied_matrix(private_root, source, target, operation, monkeypatch):
    caller = make_root(private_root / source)
    owner = make_root(private_root / target)
    request = register(caller, source)
    resource = register(owner, target)
    Inventory(caller)
    Inventory(owner)
    calls = []
    monkeypatch.setattr("subprocess.run", lambda *a, **k: calls.append(a))
    if operation not in {"inventory", "reader", "stage"}:
        exercise_real_boundary(owner, source, resource, operation, calls)
        return
    before = snapshot(private_root)
    with pytest.raises(PermissionError, match="profile unavailable"):
        if operation == "inventory":
            Inventory(owner, binding=request["binding"]).ready("same")
        elif operation == "reader":
            with Inventory(owner, binding=request["binding"]).reader("same"):
                calls.append(operation)
        elif operation == "stage":
            stage(caller, resource | {"run_id": "same", "assets": [{}]})
        else:
            pytest.fail("unexpected operation")
    assert not calls and snapshot(private_root) == before


def test_no_implicit_remote(private_root):
    with pytest.raises(PermissionError):
        stage(private_root, {"run_id": "run", "drive_root": "shared:A", "assets": [{}]})


@pytest.mark.parametrize(
    "change", ["switch", "revision", "removed", "public", "duplicate"]
)
def test_stale_before_action(private_root, change, monkeypatch):
    doc = register(private_root, "A")
    inventory = Inventory(private_root, binding=doc["binding"])
    journal = Journal(private_root / "journal.sqlite")
    grants = Approvals(journal)
    drive = Rclone(doc["drive_root"], workspace=private_root, binding=doc["binding"])
    path = private_root / "privacy-profile.json"
    if change == "switch":
        register(private_root, "B")
    elif change == "revision":
        register(private_root, "A", 2)
    elif change == "removed":
        path.unlink()
    elif change == "public":
        path.chmod(0o644)
    else:
        path.write_text('{"binding":null,' + json.dumps(doc)[1:])
    monkeypatch.setattr(
        "subprocess.run", lambda *a, **k: pytest.fail("unexpected call")
    )
    with pytest.raises(PermissionError):
        drive.inspect("photo.png")
    with pytest.raises(PermissionError):
        inventory.ready("same")
    with pytest.raises(PermissionError):
        Inventory(private_root)
    with pytest.raises(PermissionError), journal.transaction() as db:
        grants.cancel(db, "same")
    with pytest.raises(PermissionError):
        Approvals(journal)


def test_reject_foreign_folder(private_root):
    doc = register(private_root, "A")
    with pytest.raises(PermissionError):
        require_binding(private_root, doc["binding"], destination="shared:B")


def exercise_real_boundary(owner, source, resource, operation, calls):
    from time import time

    from fastapi.testclient import TestClient

    from ideogram_manager.adapters.colab import Colab
    from ideogram_manager.api import ORIGIN, create_app
    from ideogram_manager.approvals import GrantRequest, Readiness
    from ideogram_manager.worker import Worker

    app = create_app(owner, "a" * 48, registrations={"same": {"manifest": resource}})
    journal = app.state.journal
    run = "r" * 20
    with journal.transaction() as db:
        db.execute("INSERT INTO runs VALUES(?,1,'{}')", (run,))
        journal.enqueue(db, run, "resume", {})
    bearer = app.state.issue_observer(run, int(time()) + 600)
    agent = Worker(journal, {"resume": lambda *_: calls.append("dispatch")})
    cli = Colab(
        journal, invoke=lambda *_: calls.append("cli"), authorize=lambda *_: True
    )
    grants = Approvals(journal)
    scope = {
        "revision": 1,
        "digest": "a" * 64,
        "budget_seconds": 120,
        "destination": resource["binding"]["destination_id"],
    }
    ready = Readiness(**scope, run_id=run, fresh=True)
    request = GrantRequest(**scope, action="launch", count=1, expiry=time() + 600)
    with journal.transaction() as db:
        grant = grants.issue(db, actor="owner", current=ready, request=request)
    register(owner, source)
    before = snapshot(owner.parent)
    if operation in ("run", "viewer"):
        viewer = operation == "viewer"
        route = "/observe/" if viewer else "/v1/runs/"
        token = bearer if viewer else "a" * 48
        with TestClient(app, base_url=ORIGIN) as client:
            response = client.get(
                route + run, headers={"Authorization": "Bearer " + token}
            )
            assert response.status_code == 403
            assert run not in response.text
    else:
        with pytest.raises(PermissionError, match="profile unavailable"):
            if operation == "resume":
                agent.run_once()
            elif operation == "grant":
                with journal.transaction() as db:
                    grants.consume(
                        db,
                        grant_id=grant,
                        current=ready,
                        action="launch",
                        submission_id="s",
                        elapsed_seconds=0,
                    )
            elif operation == "session":
                cli.status("a1")
            elif operation == "result":
                journal.operations(run)
            elif operation == "allocation":
                cli.allocate(run, "a1", "L4", time() + 120)
            else:
                pytest.fail("unexpected operation")
    assert not calls and snapshot(owner.parent) == before
    with pytest.raises(PermissionError):
        Journal(journal.path)
