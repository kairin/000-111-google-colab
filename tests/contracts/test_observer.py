import time

import pytest
from fastapi.testclient import TestClient

from ideogram_manager.api import ORIGIN, create_app

pytestmark = pytest.mark.offline


def test_observer_isolated(private_root, monkeypatch):
    app = create_app(private_root, "a" * 32)
    client = TestClient(app, base_url=ORIGIN)
    journal = app.state.journal
    run = "b" * 32
    with journal.transaction() as db:
        db.execute("INSERT INTO runs VALUES (?,1,'{}')", (run,))
        journal.enqueue(db, run, "validate", {})
    original = journal.operations(run)
    expires = int(time.time()) + 100
    key = app.state.issue_observer(run, expires)
    path = "/observe/" + run
    headers = {"Authorization": "Bearer " + key}
    assert client.get(path, headers=headers).json() == {"counts": {"queued": 1}}
    with journal.transaction(write=False) as db:
        assert key not in str(
            tuple(db.execute("SELECT * FROM observer_grants").fetchone())
        )
    assert client.get(path).status_code == 403
    for method in ("POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS"):
        assert client.request(method, path, headers=headers).status_code == 403
    for other in (
        path + "/extra",
        "/observe/" + "c" * 32,
        "/v1/runs",
        path + "?raw=true",
    ):
        assert client.get(other, headers=headers).status_code in (401, 403)
    monkeypatch.setattr(time, "time", lambda: expires)
    assert client.get(path, headers=headers).status_code == 403
    with journal.transaction() as db:
        db.execute("DROP TABLE observer_grants")
    assert client.get(path, headers=headers).status_code == 503
    assert journal.operations(run) == original
    assert journal.claim() is not None


def test_events_replay_private_surface(private_root):
    import ssl

    from ideogram_manager.observer import private_viewer, replay

    app = create_app(private_root, "a" * 32)
    journal = app.state.journal
    run = "r" * 32
    with journal.transaction() as db:
        db.execute("INSERT INTO runs VALUES (?,1,'{}')", (run,))
        journal.enqueue(db, run, "validate", {})
    expires = int(time.time()) + 100
    counts = app.state.issue_observer(run, expires)
    full = app.state.issue_observer(run, expires, events=True)
    path = "/observe/" + run + "/events"
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with pytest.raises(ValueError):
        private_viewer(app, host="127.0.0.1", tls=None)
    with pytest.raises(ValueError):
        private_viewer(app, host="8.8.8.8", tls=tls)
    for n in range(1, 4):
        journal.import_event(
            {
                "schema_version": 1,
                "run_id": run,
                "attempt_id": "a",
                "sequence": n,
                "state": "running",
                "progress": n,
                "total": 3,
                "method": "private-example",
                "heartbeat": time.time(),
                "note": "private-example",
                "elapsed": 4,
                "remaining": 20,
                "verified_saves": 2,
                "reviews": 1,
                "holds": 0,
                "release": "pending",
            }
        )
    viewer = private_viewer(app, host="127.0.0.1", tls=tls)
    headers = {"Authorization": "Bearer " + full}
    assert (
        TestClient(viewer, base_url=ORIGIN).get(path, headers=headers).status_code
        == 403
    )
    with TestClient(viewer, base_url="https://127.0.0.1") as client:
        assert (
            client.get(path, headers={"Authorization": "Bearer " + counts}).status_code
            == 403
        )
        for other in ("/", "/v1/runs", path + "/preview", path + "?after=0&after=1"):
            assert client.get(other, headers=headers).status_code == 403
        assert client.post(path, headers=headers).status_code == 403
        response = client.get(path + "?after=1", headers=headers)
        assert response.status_code == 200
        assert "private-example" not in response.text and full not in response.text
        assert [e["cursor"] for e in response.json()["events"]] == [2, 3]
        assert response.json() == {"events": replay(journal, run, 1), "stale": False}
        assert client.get(path + "?after=3", headers=headers).json()["events"] == []
    assert (
        TestClient(app, base_url=ORIGIN).get(path, headers=headers).status_code == 403
    )


@pytest.mark.parametrize("stop", ["cancel", "revoke"])
def test_revoke_counts(private_root, stop):
    app = create_app(private_root, "a" * 32)
    journal = app.state.journal
    run = "d" * 32
    with journal.transaction() as db:
        db.execute("INSERT INTO runs VALUES (?,1,'{}')", (run,))
        journal.enqueue(db, run, "validate", {})
    auth = {
        "Authorization": "Bearer "
        + app.state.issue_observer(run, int(time.time()) + 100)
    }
    if stop == "cancel":
        with journal.transaction() as db:
            journal.cancel(db, run)
    else:
        app.state.revoke_observer(run)
    assert (
        TestClient(app, base_url=ORIGIN)
        .get("/observe/" + run, headers=auth)
        .status_code
        == 403
    )
