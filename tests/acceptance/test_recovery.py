import hashlib
import json

import pytest

from ideogram_manager.journal import Journal
from ideogram_manager.recovery import Recovery
from ideogram_manager.resume import reconcile

pytestmark = pytest.mark.offline


def sha(data):
    return hashlib.sha256(data).hexdigest()


def test_seven_of_twenty(private_root):
    identity = {
        "run_id": "run",
        "attempt_id": "a",
        "revision": 2,
        "plan_digest": "a" * 64,
    }
    snapshot = dict(
        identity,
        inspection_id="fresh",
        endpoint="vm1",
        kernel_id="k1",
        deadline=200,
        items=[],
    )
    obs = dict(
        snapshot,
        session_state="active",
        readiness="verified",
        history=[],
        receipts=[],
        verified_files={},
    )
    for i in range(20):
        key = str(i)
        if i >= 7:
            snapshot["items"].append({"item_id": key, "state": "queued"})
            continue
        job = {
            "item_id": key,
            "job_id": "j" + key,
            "prompt_id": "p" + key,
            "state": "completed",
        }
        snapshot["items"].append(dict(job, expected_file_ids=[key]))
        obs["history"].append(job)
        obs["receipts"].append(
            dict(identity, **job, receipt_id="r" + key, files={key: "b" * 64})
        )
        obs["verified_files"][key] = "b" * 64
    pending = [str(i) for i in range(7, 20)]
    obs["grants"] = [
        dict(identity, action=a, expires_at=210, revoked=False, item_ids=pending)
        for a in ("launch", "batch")
    ]
    result = reconcile(snapshot, obs, now=120)
    assert len(result["verified"]) == 7 and result["ready"] == pending
    from ideogram_manager.batch import dispatch
    from ideogram_manager.journal import ReconciliationRequired

    calls = []

    def send(job, item):
        calls.append(item["item_id"])
        return "prompt-" + job

    def resume():
        return dispatch(
            Journal(private_root / "dispatch.sqlite"),
            snapshot,
            obs,
            clock=lambda: 120,
            authorize=lambda *_: True,
            submit=send,
        )

    assert len(resume()["submitted"]) == 13
    with pytest.raises(ReconciliationRequired):
        resume()
    assert calls == pending
    assert not reconcile(snapshot, obs, now=200)["ready"]


@pytest.mark.parametrize("broken", [True, False])
def test_fallback(private_root, clock, broken):
    files = {"a": b"one", "b": b"two", "c": b"three"}
    files["inventory.json"] = json.dumps(
        {
            "run_id": "run",
            "attempt_id": "a",
            "files": [
                {"relative_path": k, "sha256": sha(v), "size": len(v)}
                for k, v in files.items()
            ],
        }
    ).encode()
    calls = []

    class CLI:
        def download(self, attempt, remote, local, digest):
            key = remote.split("/")[-1]
            calls.append(key)
            if broken and key == "c":
                raise OSError
            local.write_bytes(files[key])

    class Drive:
        down = True

        def __init__(self):
            self.data = {"Results/run/a/a": b"one"}

        def inspect(self, path):
            if path in self.data:
                return {
                    "sha256": sha(self.data[path]),
                    "size": len(self.data[path]),
                    "id": path,
                }

        def check_space(self, size):
            if self.down:
                raise OSError

        def write(self, path, stream, size):
            self.data[path] = stream.read()

        def promote(self, source, path, previous=None):
            self.data[path] = self.data.pop(source)

    drive = Drive()
    journal = Journal(private_root / "state.db")
    queue = Recovery(journal, drive, clock=clock)
    result = queue.capture(CLI(), "run", "a", sha(files["inventory.json"]))
    assert calls == ["inventory.json", "b", "c"]
    assert bool(result["unrecovered"]) == broken
    queue.retry()
    drive.down = False
    restarted = Recovery(Journal(journal.path), drive, clock=clock)
    restarted.retry()
    assert restarted.status("run", "a")["pending"]
    clock.advance(2)
    restarted.retry()
    result = restarted.status("run", "a")
    assert not result["pending"] and len(result["verified"]) == 4 - int(broken)


def test_manager_reports_pending_without_allocation(private_root):
    from fastapi.testclient import TestClient

    from ideogram_manager.api import ORIGIN, create_app
    from ideogram_manager.worker import Worker

    token = "d" * 32
    app = create_app(private_root, token)
    journal = app.state.journal
    run = "e" * 32
    queue = Recovery(journal, None)
    with journal.transaction() as db:
        db.execute("INSERT INTO runs VALUES (?,1,'{}')", (run,))
        db.execute(
            "INSERT INTO recovery VALUES (?,?,?,?,?,'pending',0,0)",
            ("Results/run/a/item", run, "a", "f" * 64, 4),
        )
    with TestClient(app, base_url=ORIGIN) as client:
        path = f"/v1/runs/{run}/recovery"
        headers = {"Authorization": "Bearer " + token}
        assert client.get(path).status_code == 401
        assert client.get(path, headers=headers).json()["pending"] == [
            "Results/run/a/item"
        ]
        assert not Worker(journal, {}, recovery=queue).run_once()
        assert client.get(path, headers=headers).json()["action"] == "review"


def test_rclone_timeout_keeps_recovery_pending_with_backoff(private_root, monkeypatch):
    import subprocess

    from ideogram_manager.adapters.rclone import Rclone

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", timeout)
    journal = Journal(private_root / "state.db")
    recovery = Recovery(journal, Rclone("test:private"), clock=lambda: 10)
    payload = b"recoverable"
    digest = sha(payload)
    (recovery.root / digest).write_bytes(payload)
    with journal.transaction() as db:
        db.execute(
            "INSERT INTO recovery (run, attempt, destination, digest, size, state, due) "
            "VALUES (?, ?, ?, ?, ?, 'pending', 0)",
            ("run", "attempt", "Results/run/attempt/image.png", digest, len(payload)),
        )

    recovery.retry()
    with journal.transaction(write=False) as db:
        row = db.execute("SELECT state, retries, due FROM recovery").fetchone()
    assert tuple(row) == ("pending", 1, 11)
