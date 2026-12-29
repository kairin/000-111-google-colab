import threading

import pytest

from ideogram_manager.journal import Journal
from ideogram_manager.lookahead import Lookahead
from ideogram_manager.preparation import visual_plan
from ideogram_manager.worker import home_distributed
from tools.benchmark_home import summarize

ITEMS = list("abcdef")


@pytest.fixture
def journal(private_root):
    return Journal(private_root / "queue.sqlite")


def plan(caption, conflict=False):
    return visual_plan(
        "1" * 64, "spark", caption, confidence=0.9, threshold=0.8, conflict=conflict
    )


@pytest.mark.parametrize("limit", [1, 3])
@pytest.mark.parametrize("capacity", [600, 1200])
def test_six(journal, limit, capacity):
    queue = Lookahead(journal, "run", ITEMS, limit=limit, clock=lambda: 100)
    routes = {
        role: {
            "device_id": "spark",
            "address": "127.0.0.1",
            "alias": role,
            "revision": "v1",
            "required_bytes": 500,
        }
        for role in ("vision", "encoder")
    }
    event = threading.Event()
    sampled = []

    def probe(role, route):
        return dict(
            route,
            role=role,
            hardware="test",
            available_bytes=capacity,
            authenticated=True,
            last_check=100,
        )

    def prepare(item, correction, route):
        if item == "b":
            if capacity < 1000:
                assert sampled == ["a"]
            event.set()
        assert (
            sum(r["state"] in ("preparing", "ready") for r in queue.status()) <= limit
        )
        return item, plan(item)

    def sample(item, caption, data, route):
        if item == "a" and capacity >= 1000:
            assert event.wait(3)
        assert data is None
        sampled.append(item)

    results = home_distributed(
        queue,
        None,
        routes=routes,
        probe=probe,
        prepare=prepare,
        sample=sample,
        authorize=lambda *_: True,
        provenance=lambda *_: {},
    )
    assert sampled == ITEMS
    assert all(
        r["state"] == "done" and ("serial" in r["reason"]) == (capacity < 1000)
        for r in results
    )


@pytest.mark.parametrize("bound", [0, 9, True, 1.5])
def test_invalid(journal, bound):
    with pytest.raises(ValueError):
        Lookahead(journal, "run", ITEMS, limit=bound)


def test_recover(journal):
    q = Lookahead(journal, "run", ITEMS)
    for item in "abc":
        assert q.reserve()[0] == item
    q = Lookahead(journal, "run", ITEMS)
    assert not q.reserve()
    q.prepared("a", "a", plan("a", True), {})
    assert not q.consume()
    q.review("a", reviewer="owner", correction="fixed")
    assert q.reserve() == ("a", "fixed")
    q.prepared("a", "fixed", plan("fixed"), {})
    assert q.consume()["caption"] == "fixed"
    q.reconcile()
    assert all(r["state"] == "held" for r in q.status()[:3])
    q.review("c", reviewer="owner")
    assert q.status()[2]["state"] == "cancelled"


def test_report():
    trials = [
        {
            "devices": ["spark", "gpu"],
            "input_digest": "sample",
            "settings_digest": "fixture",
            "mode": mode,
            "temperature": temp,
            "items": [
                {
                    "item": item,
                    "started": n * 4,
                    "prepared": n * 4 + 1,
                    "sampling": n * 4 + 1,
                    "finished": n * 4 + 4,
                    "transfer": 0.2,
                    "peak_bytes": 20,
                    "failure": None,
                    "review": "pending",
                }
                for n, item in enumerate(ITEMS)
            ],
        }
        for mode in ("sequential", "overlap")
        for temp in ("cold", "warm")
        for _ in range(3)
    ]
    assert summarize(trials)["trials"][0]["idle"] == 6
    trials[-1]["input_digest"] = "changed"
    with pytest.raises(ValueError):
        summarize(trials)


def test_private_review(private_root):
    from fastapi.testclient import TestClient

    from ideogram_manager.api import ORIGIN, create_app

    app = create_app(private_root, "a" * 48)
    q = Lookahead(app.state.journal, "r", ITEMS)
    q.reserve()
    q.prepared("a", "a", plan("a", True), {})
    with TestClient(app, base_url=ORIGIN) as client:
        auth = {"Authorization": "Bearer " + "a" * 48}
        assert client.get("/v1/devices").status_code == 401
        data = client.get("/v1/devices", headers=auth).json()[0]
        assert data["reason"] == "conflicting plans"
        post = {
            "run": "r",
            "item": "a",
            "snapshot": data["snapshot"],
            "correction": "fixed",
        }
        path = "/v1/devices/review"
        assert client.post(path, headers=auth, json=post).status_code == 403
        headers = auth | {
            "Origin": ORIGIN,
            "X-CSRF-Token": client.get("/v1/session", headers=auth).json()["csrf"],
        }
        assert client.post(path, headers=headers, json=post).status_code == 200
        assert client.post(path, headers=headers, json=post).status_code == 409
        assert q.reserve() == ("a", "fixed")


def test_idle_retry(journal):
    from unittest.mock import Mock

    from ideogram_manager.worker import Worker

    queue = Mock()
    assert not Worker(journal, {}, recovery=queue).run_once()
    queue.retry.assert_called_once_with()
