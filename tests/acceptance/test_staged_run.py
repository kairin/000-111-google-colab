"""Strict release path with synthetic storage only."""

import hashlib
import json

import pytest

from ideogram_manager.adapters.resources import resolve
from ideogram_manager.inventory import Inventory
from ideogram_manager.staging import stage_release
from ideogram_manager.storage import atomic_write

pytestmark = pytest.mark.offline


class Store:
    def __init__(self):
        self.data = {"unrelated": b"keep"}
        self.free = 10**7
        self.writes = []
        self.fault = None

    def inspect(self, path):
        if path in self.data:
            data = self.data[path]
            return {
                "id": path,
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }

    def check_space(self, size):
        if size > self.free:
            raise OSError("capacity")

    def write(self, path, source, size):
        self.writes.append(path)
        self.data[path] = source.read()
        if self.fault == "delay":
            self.fault = None
            raise OSError("delayed")

    def promote(self, temp, path, *, previous):
        self.data[path] = self.data.pop(temp)
        if self.fault == "promote":
            self.fault = None
            raise OSError("lost response")


@pytest.fixture
def release(private_root, monkeypatch):
    monkeypatch.setattr(
        "ideogram_manager.adapters.providers.shutil.which", lambda _: "/fake/hf"
    )
    doc = {
        "binding": {
            "profile_id": "p" * 20,
            "destination_id": "d" * 20,
            "config_revision": 1,
            "rclone_remote_alias": "shared",
        },
        "drive_root": "shared:A",
    }
    atomic_write(private_root / "privacy-profile.json", json.dumps(doc).encode())
    lock = {"python": "3.12", "platform": "linux", "torch": "2.7", "cuda": "12.6"}
    assets = []
    for role in [
        "model",
        "encoder",
        "input",
        "runner",
        "library",
        "node",
        "workflow",
        "notebook",
    ]:
        data = b"pass" if role != "workflow" else b"{}"
        source = role
        if role == "notebook":
            source = "fixture.ipynb"
            data = b'{"cells":[]}'
        (private_root / source).write_bytes(data)
        assets.append(
            {
                "role": role,
                "name": role,
                "revision": "v1",
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "path": "assets/" + role,
                "source": source,
                "compatibility": lock,
                "schema": "v1",
            }
        )
    return doc | {
        "run_id": "job",
        "attempt_id": "a1",
        "plan_digest": "a" * 64,
        "release_digest": "b" * 64,
        "compatibility": lock,
        "expected_outputs": ["out.png"],
        "assets": assets,
        "limits": {
            "vm_free": 1000,
            "scratch": 20,
            "outputs": 40,
            "reserve": 20,
            "retries": 1,
            "expanded": 0,
        },
    }


@pytest.mark.parametrize(
    "fault", ["lock", "pin", "capacity", "role", "duplicate", "credential", "external"]
)
def test_preflight(private_root, release, fault):
    drive = Store()
    item = release["assets"][0]
    if fault == "lock":
        item["compatibility"] = {}
    if fault == "pin":
        del item["schema"]
    if fault == "capacity":
        release["limits"]["vm_free"] = 1
    if fault == "role":
        release["assets"].pop()
    if fault == "duplicate":
        item["path"] = release["assets"][1]["path"]
    if fault == "credential":
        item["path"] = "profile/rclone.conf"
    if fault == "external":
        item["name"] = "G64"
    with pytest.raises((OSError, ValueError)):
        stage_release(private_root, release, drive=drive)
    assert not drive.writes


def test_delta_and_vm(private_root, release, tmp_path):
    drive = Store()
    result = stage_release(private_root, release, drive=drive)
    assert result["transfers"] == 8
    release["attempt_id"] = "a2"
    assert stage_release(private_root, release, drive=drive)["transfers"] == 0
    release.update(attempt_id="a3", run_id="other", release_digest="c" * 64)
    (private_root / "model").write_bytes(b"next")
    release["assets"][0].update(
        revision="v2", sha256=hashlib.sha256(b"next").hexdigest()
    )
    with Inventory(private_root).reader("job"), pytest.raises(ValueError):
        stage_release(private_root, release, drive=drive)
    result = stage_release(private_root, release, drive=drive)
    assert result["transfers"] == 1 and not Inventory(private_root).ready("job")
    assert drive.data["unrelated"] == b"keep"
    body = drive.data[result["manifest_path"]]
    expected = json.loads(drive.data[result["receipt_path"]])["sha256"]
    mounted = tmp_path / "mounted"
    vm = tmp_path / "vm"
    for item in result["assets"]:
        path = mounted / item["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(drive.data[item["path"]])
    args = {
        "mounted": mounted,
        "vm": vm,
        "mount_verified": True,
        "compatibility": release["compatibility"],
    }
    cold = resolve(body, expected, **args)
    assert cold["metrics"]["provider_bytes"] == 0 and len(cold["paths"]) == 8
    assert resolve(body, expected, **args)["metrics"]["drive_bytes"] == 0
    for changes in ({"mount_verified": False}, {"compatibility": {}}):
        with pytest.raises(ValueError):
            resolve(body, expected, **(args | changes))
    (mounted / "assets/model").write_bytes(b"bad")
    (vm / "assets/model").write_bytes(b"bad")
    with pytest.raises(ValueError):
        resolve(body, expected, **args)


@pytest.mark.parametrize("fault", ["delay", "promote"])
def test_resume(private_root, release, fault):
    drive = Store()
    drive.fault = fault
    with pytest.raises(OSError):
        stage_release(private_root, release, drive=drive)
    assert not Inventory(private_root).ready("job")
    stage_release(private_root, release, drive=drive)
    assert Inventory(private_root).ready("job") and len(drive.writes) == 10


def test_planned_never_confers_readiness(private_root, release):
    from ideogram_manager.staging import stage

    drive = Store()
    item = release["assets"][0]
    del item["source"]
    item.update(
        planned_download=True,
        revision="a" * 40,
        provider={
            "kind": "hf",
            "access": True,
            "license": True,
            "repo": "org/model",
            "file": "asset",
        },
    )
    with pytest.raises(ValueError):
        stage_release(private_root, release, drive=drive)
    del release["release_digest"]
    release["assets"] = [item]
    result = stage(private_root, release, drive=drive)
    assert result["planned_downloads"] and not drive.writes
    assert not Inventory(private_root).ready("job")
    assert result["receipt_path"] not in drive.data


def test_control_replay(private_root, release):
    drive = Store()
    old = drive.promote

    def lost(temp, path, *, previous):
        old(temp, path, previous=previous)
        if path.endswith("manifest.json"):
            raise OSError("manifest response lost")

    drive.promote = lost
    with pytest.raises(OSError):
        stage_release(private_root, release, drive=drive)
    drive.promote = old
    assert not Inventory(private_root).ready("job")
    stage_release(private_root, release, drive=drive)
    assert Inventory(private_root).ready("job") and len(drive.writes) == 10
