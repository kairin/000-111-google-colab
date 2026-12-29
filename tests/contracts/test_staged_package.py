"""Synthetic private staging contracts."""

import hashlib
import io
import json
import zipfile

import pytest

from ideogram_manager.adapters.rclone import Rclone
from ideogram_manager.packages import build_bundle, unpack_bundle
from ideogram_manager.staging import stage_release
from ideogram_manager.storage import atomic_write
from ideogram_manager.storage import private_root as workspace

pytestmark = pytest.mark.offline


def test_two_profiles_same_alias_no_calls(private_root):
    for source, target in (("a", "b"), ("b", "a")):
        root = workspace(private_root / source)
        binding = {
            "profile_id": source * 20,
            "destination_id": source * 20,
            "rclone_remote_alias": "shared",
            "config_revision": 1,
        }
        doc = {"drive_root": "shared:" + source, "binding": binding}
        atomic_write(root / "privacy-profile.json", json.dumps(doc).encode())
        for requested in (None, binding | {"profile_id": target * 20}):
            with pytest.raises(PermissionError):
                stage_release(root, doc | {"binding": requested}, drive=object())


def test_deterministic_bundle():
    files = {"lib.py": b"pass", "workflow.json": b"{}"}
    bundle = build_bundle(files)
    assert bundle == build_bundle(dict(reversed(files.items())))
    assert unpack_bundle(bundle, limit=6) == files
    with pytest.raises(ValueError):
        unpack_bundle(bundle, limit=5)


@pytest.mark.parametrize(
    "name,data",
    [
        ("../lib.py", b"pass"),
        ("weights.bin", b"x"),
        ("lib.py", b"oauth=fixture"),
        ("rclone.conf", b"fixture"),
    ],
)
def test_bundle_rejects_unsafe_members(name, data):
    with pytest.raises(ValueError):
        build_bundle({name: data})
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(name, data)
    with pytest.raises(ValueError):
        unpack_bundle(stream.getvalue(), limit=100)


def test_reported_hash_cannot_replace_readback(monkeypatch):
    digest = hashlib.sha256(b"ok").hexdigest()

    def run(self, *args):
        if args[0] == "lsjson":
            return json.dumps({"ID": "id", "Size": 2, "Hashes": {"sha256": digest}})
        assert args[0] == "hashsum" and "--download" in args
        return "0" * 64 + " object"

    monkeypatch.setattr(Rclone, "_run", run)
    with pytest.raises(OSError):
        Rclone("shared:root").inspect("file")
