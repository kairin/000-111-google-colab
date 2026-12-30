"""Exercise the hosted trial protocol without a transport or credentials."""

import hashlib
from pathlib import Path

import pytest


def _check(ok):
    if ok is not True:
        raise PermissionError("trial evidence incomplete")


def trial(adapter, *, scope, grants, evidence):
    """Trusted test adapter supplies observations. A launch grant never covers a batch."""
    for key in (
        "targeting",
        "recovery",
        "consent",
        "models",
        "isolated_root",
        "offline_home",
        "staged",
    ):
        _check(evidence.get(key))
    run, plan, destination, deadline = scope
    _check(
        all(isinstance(s, str) and bool(s.strip()) for s in (run, plan, destination))
    )
    _check(type(deadline) is int and deadline > 0)

    def allow(action):
        _check(adapter.now < deadline and grants(action) == (scope, action))

    allow("launch")
    allow("preview")
    _check(adapter.probe(destination))
    session = adapter.launch(run)
    try:
        _check(adapter.challenge(session, destination))
        _check(adapter.provider_bytes == 0)
        allow("preview")
        preview = adapter.preview(session)
        _check(adapter.reopen_and_review(preview))
        allow("batch")
        adapter.batch(session)
        _check(adapter.provider_bytes == 0)
        expected = adapter.inventory(session)
        _check(bool(expected) and preview in expected)
    finally:
        _check(adapter.owned(run, session))
        adapter.stop(session)
        _check(session not in adapter.sessions())
    _check(adapter.independent_readback(destination) == expected)


class Synthetic:
    now = 100
    provider_bytes = 0
    released = False

    def __init__(self, root):
        self.root = root
        self.events = []
        self.outputs = {}

    def probe(self, destination):
        return self.root.name == destination and not any(self.root.iterdir())

    def launch(self, run):
        self.events.append("launch")
        return "owned"

    def challenge(self, session, destination):
        return self.root.name == destination and session == "owned"

    def write(self, name, data):
        (self.root / name).write_bytes(data)
        self.outputs[name] = (len(data), hashlib.sha256(data).hexdigest())

    def preview(self, session):
        self.events.append("preview")
        self.write("preview", b"image")
        return "preview"

    def reopen_and_review(self, name):
        self.events.append("review")
        return (self.root / name).read_bytes() == b"image"

    def batch(self, session):
        self.events.append("batch")
        for name in ("intermediate", "final", "report"):
            self.write(name, name.encode())

    def inventory(self, session):
        return dict(self.outputs)

    def owned(self, run, session):
        return (run, session) == ("run", "owned")

    def stop(self, session):
        self.events.append("stop")
        self.released = True

    def sessions(self):
        return ["foreign"] if self.released else ["foreign", "owned"]

    def independent_readback(self, destination):
        self.events.append("readback")
        result = {}
        for file in Path(self.root.parent, destination).iterdir():
            data = file.read_bytes()
            result[file.name] = (len(data), hashlib.sha256(data).hexdigest())
        return result


SCOPE = ("run", "a" * 64, "isolated", 120)
PROOFS = dict.fromkeys(
    (
        "targeting",
        "recovery",
        "consent",
        "models",
        "isolated_root",
        "offline_home",
        "staged",
    ),
    True,
)


@pytest.mark.offline
@pytest.mark.parametrize(
    "fault",
    [
        None,
        *PROOFS,
        "launch",
        "preview",
        "batch",
        "expired",
        "mount",
        "release",
        "corrupt",
        "review",
        "provider",
        "ownership",
    ],
)
def test_hosted_protocol(tmp_path, fault):
    root = tmp_path / "isolated"
    root.mkdir()
    sim = Synthetic(root)

    def grants(action):
        if action == "batch":
            assert "review" in sim.events
        return (("other",) if fault == action else SCOPE, action)

    if fault == "expired":
        sim.now = 120
    if fault == "mount":
        sim.challenge = lambda *_: False
    if fault == "ownership":
        sim.owned = lambda *_: False
    if fault == "release":
        sim.sessions = lambda: ["owned"]
    if fault == "review":
        sim.reopen_and_review = lambda *_: False
    if fault == "provider":
        sim.provider_bytes = 1
    if fault == "corrupt":
        sim.independent_readback = lambda *_: {}

    def run():
        trial(sim, scope=SCOPE, grants=grants, evidence=PROOFS | {fault: False})

    if fault is None:
        run()
        assert sim.events == [
            "launch",
            "preview",
            "review",
            "batch",
            "stop",
            "readback",
        ]
        assert sim.sessions() == ["foreign"]
        return
    with pytest.raises(PermissionError):
        run()
    if fault in PROOFS or fault in ("expired", "launch", "preview"):
        assert not sim.events
    if fault in ("mount", "review", "batch", "provider"):
        assert "batch" not in sim.events and sim.released
    if fault == "ownership":
        assert "stop" not in sim.events
    if fault == "release":
        assert "readback" not in sim.events


@pytest.mark.live
def test_authorized_hosted_trial():
    pytest.skip(
        "No production hosted entrypoint. A fresh scoped launch and review are required."
    )
