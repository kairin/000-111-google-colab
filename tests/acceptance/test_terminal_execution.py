"""One synthetic CLI session, replay and uncertain allocation behavior."""

import pytest

from ideogram_manager.journal import Journal, ReconciliationRequired
from ideogram_manager.terminal import Request, rehearse, start

pytestmark = pytest.mark.offline


def test_once(private_root):
    first = rehearse(private_root)
    assert first["allocations"] == 1
    assert first["job"]["release"] == "released"
    assert first["job"]["execution"] == "completed"
    second = rehearse(private_root)
    assert second["run_id"] == first["run_id"]
    assert second["allocations"] == 0
    assert second["job"] == first["job"]


def test_wrong_nonce(private_root):
    result = rehearse(private_root, fault="nonce")
    assert result["job"]["execution"] != "completed"
    assert result["job"]["release"] == "released"


@pytest.mark.parametrize(
    "fault", ["empty", "completed", "expired", "stale", "denied", "lost"]
)
def test_no_duplicate(private_root, fault):
    journal = Journal(private_root / "state.sqlite")
    req = Request(
        request_id="demo",
        profile_id="profile",
        destination_id="destination",
        run_id="run",
        attempt_id="a1",
        gpu="L4",
        release_digest="a" * 64,
        settings_digest="b" * 64,
        inputs=() if fault == "empty" else ("f" * 64,),
        outputs=("image",),
        variants=1,
        disk_bytes=100,
        transfer_bytes=10,
        compute_seconds=1,
        estimated_units=1,
        max_units=2,
        deadline=100 if fault == "expired" else 300,
        reserve=30,
    )
    calls = []

    class CLI:
        reserve = 30

        def usage(self):
            return {"balance": 5}

        def allocate(self, *args):
            calls.append(args)
            raise TimeoutError

    def submit():
        return start(
            journal,
            req,
            CLI(),
            clock=lambda: 100,
            services=None,
            prepare=lambda q: {
                "completed": fault == "completed",
                "plan_digest": q.plan_digest,
                "release_digest": q.release_digest,
                "profile_id": q.profile_id,
                "destination_id": q.destination_id,
                "inventory": fault != "stale",
                "readback": True,
                "cli": True,
                "account": True,
                "quota": True,
            },
            approve=lambda *_: fault != "denied",
        )

    if fault == "lost":
        with pytest.raises(ReconciliationRequired):
            submit()
    else:
        submit()
    submit()
    assert len(calls) == int(fault == "lost")


@pytest.mark.parametrize(
    "fault", ["nonce", "reverse", "drive", "download", "runner", "stop"]
)
def test_replay_retains_hold(private_root, fault):
    from ideogram_manager.observer import replay

    first = rehearse(private_root, fault=fault)
    second = rehearse(private_root)
    assert first["job"]["state"] == "hold"
    assert first["job"] == second["job"] and second["allocations"] == 0
    journal = Journal(private_root / "synthetic-rehearsal" / "state.sqlite")
    events = replay(journal, first["run_id"])
    assert events[-1]["holds"] == 1
    assert replay(journal, first["run_id"], events[0]["cursor"]) == events[1:]


def test_notebook_to_recursive_delivery(private_root):
    from ideogram_manager.queue import BatchQueue

    first = rehearse(private_root, full=True)
    assert first["job"]["state"] == "completed"
    assert len(first["job"]["recovery"]["verified"]) == 5
    base = private_root / "full-rehearsal"
    assert (base / "local/ideogram.out.ipynb").is_file()
    queue = BatchQueue(Journal(base / "state.sqlite"))
    assert queue.status(first["run_id"])["verified"] == 4
    assert sum(bool(item["parent"]) for item in queue.items(first["run_id"])) == 2
    assert rehearse(private_root, full=True)["allocations"] == 0


def test_preflight_bad_digest_no_new(private_root):
    report = rehearse(private_root, fault="manifest")
    assert report["allocations"] == 0 and report["job"]["state"] == "held"


def test_rehearsal_operator(private_root):
    from fastapi.testclient import TestClient

    from ideogram_manager.api import ORIGIN, create_app
    from ideogram_manager.worker import Worker, rehearsal_handler

    app = create_app(private_root, "z" * 32)
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get("/batch").status_code == 200
        headers = {"Authorization": "Bearer " + "z" * 32, "Origin": ORIGIN}
        headers["x-csrf-token"] = client.get("/v1/session", headers=headers).json()[
            "csrf"
        ]
        endpoint = "/v1/rehearsal"
        assert (
            client.post(endpoint, headers=headers, json={"paid": True}).status_code
            == 403
        )
        first = client.post(endpoint, headers=headers)
        assert first.status_code == 202
        assert client.post(endpoint, headers=headers).json() == first.json()
        worker = Worker(app.state.journal, {"rehearse": rehearsal_handler})
        assert worker.run_once() and not worker.run_once()
        report = client.get(endpoint, headers=headers).json()
        assert report["paid"] is False
        assert report["operation"]["result"]["job"]["release"] == "released"
