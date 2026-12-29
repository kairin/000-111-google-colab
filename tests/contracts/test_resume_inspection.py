"""No infrastructure, credentials or execution adapters required."""

import pytest
from fastapi.testclient import TestClient

from ideogram_manager.api import ORIGIN, create_app
from ideogram_manager.resume import inspect_resume

pytestmark = pytest.mark.offline


class Inspection:
    def __init__(self):
        self.run = "a" * 32
        self.kernel = "old"
        self.ids = []
        self.now = 20
        self.fault = ""
        self.rebuilds = []
        self.refreshes = 0

    def clock(self):
        return self.now

    def snapshot(self, run_id):
        return {
            "run_id": self.run,
            "revision": 1,
            "attempt_id": "private-attempt",
            "plan_digest": "e" * 64,
            "kernel_id": "old",
            "endpoint": "private-endpoint",
            "deadline": 40,
            "items": [{"item_id": "private-item", "state": "queued"}],
        }

    def discover(self, saved):
        self.ids.append(saved["inspection_id"])
        result = {
            **saved,
            "kernel_id": self.kernel,
            "history": [],
            "receipts": [],
            "verified_files": {},
            "session_state": "active",
            "readiness": "verified",
        }
        if self.fault == "two":
            return [result, result]
        if self.fault == "exception":
            raise OSError("private-provider-error")
        if self.fault == "foreign":
            result["endpoint"] = "changed"
        if self.fault == "stale":
            result["inspection_id"] = "previous"
        if self.fault == "unknown":
            result["history"] = [
                {
                    "item_id": "private-item",
                    "job_id": "j",
                    "prompt_id": "p",
                    "state": "running",
                }
            ]
        return [result]

    def refresh(self, saved, observed):
        self.refreshes += 1
        return [
            {
                **saved,
                "action": a,
                "item_ids": ["private-item"],
                "revoked": False,
                "expires_at": 35,
            }
            for a in ("launch", "batch")
        ]

    def rebuild(self, saved, steps):
        assert saved["deadline"] == 40 and saved["kernel_id"] == "new"
        self.rebuilds.append(steps)
        if self.fault == "expired":
            self.now = 41
        if self.fault == "restarted":
            self.kernel = "another"
        return True

    def inspect(self):
        return inspect_resume(
            self.snapshot(self.run),
            discover=self.discover,
            refresh=self.refresh,
            clock=self.clock,
            rebuild=self.rebuild,
        )


def test_rebuild_before_ready():
    case = Inspection()
    case.kernel = "new"
    assert case.inspect()["ready"] == ["private-item"]
    assert len(set(case.ids)) == case.refreshes == 2
    assert case.rebuilds == [
        ("environment", "storage", "dependencies", "models", "workflow")
    ]


@pytest.mark.parametrize(
    "fault", ["two", "foreign", "exception", "stale", "unknown", "expired", "restarted"]
)
def test_held(fault):
    case = Inspection()
    case.kernel = "new"
    case.fault = fault
    result = case.inspect()
    assert result["held"] and not result["ready"]
    assert len(case.rebuilds) == int(fault in {"expired", "restarted"})


def test_preview(private_root):
    case = Inspection()
    token = "c" * 32
    app = create_app(private_root, token, resume_inspection=case)
    with app.state.journal.transaction() as db:
        db.execute("INSERT INTO runs VALUES (?,1,'{}')", (case.run,))
    with TestClient(app, base_url=ORIGIN) as client:
        route = f"/v1/runs/{case.run}/resume-preview"
        assert client.get(route).status_code == 401
        assert not case.ids
        headers = {"Authorization": "Bearer " + token}
        assert client.post(route, headers=headers).status_code in {403, 405}
        assert client.get(route, headers=headers).json()["ready"] == 1
        case.kernel = "new"
        response = client.get(route + "?ready=100", headers=headers)
        assert response.json()["reasons"] == ["rebuild_kernel"]
        assert response.json()["ready"] == 0 and "private-" not in response.text
        assert not case.rebuilds
        case.fault = "exception"
        assert client.get(route, headers=headers).json()["reasons"] == [
            "inspection_unavailable"
        ]
