"""Offline package and provider-boundary regression cases."""

from hashlib import sha256

import pytest

from ideogram_manager.journal import ReconciliationRequired
from ideogram_manager.package_gate import RemoteGate
from ideogram_manager.privacy import PrivacyProfile

pytestmark = pytest.mark.offline


def package(store, content=b"pass", name="runner.py"):
    profile = PrivacyProfile(
        profile_id="fixture-profile-01",
        destination_id="fixture-destination",
        rclone_remote_alias="fixture",
        config_revision=1,
    )
    return RemoteGate(
        "run",
        "attempt",
        profile,
        {name: sha256(content).hexdigest()},
        {name: content},
        write_challenge=lambda endpoint, dest, nonce: store.update({dest: nonce}),
        read_challenge=lambda dest: store.get("replay", store.get(dest)),
        read_manifest=lambda endpoint, dest: store["manifest"],
    )


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("rclone.conf", b"config"),
        ("profile.json", b"{}"),
        ("../runner.py", b"pass"),
        ("runner.py", b"refresh_token='fixture'"),
        ("runner.py", b"fixture@example.invalid"),
        ("runner.py", b"/home/fixture"),
        ("runner.py", b".colab/credentials"),
        ("parameters.json", rb'{"to\u006ben":"fixture"}'),
        ("workflow.json", b'{"oauth":"fixture"}'),
    ],
)
def test_forbidden_even_when_pinned(name, data):
    with pytest.raises(ValueError) as error:
        package({}, data, name)
    assert "fixture" not in str(error.value)


@pytest.mark.parametrize("fault", ["replay", "manifest", "session", "source", "remote"])
def test_challenge_is_fresh_and_manifest_bound(tmp_path, fault):
    store = {}
    gate = package(store)
    store["manifest"] = gate.manifest
    assert b"fixture" not in gate.manifest
    session = {
        "run_id": "run",
        "attempt_id": "attempt",
        "state": "active",
        "endpoint": "endpoint",
    }
    source = tmp_path / "runner.py"
    source.write_bytes(b"pass")
    remote = "/content/runner.py"
    with gate.checked(session, source, remote) as copy:
        source.write_bytes(b"changed")
        assert copy.read_bytes() == b"pass"
    assert not copy.exists()
    source.write_bytes(b"pass")
    if fault == "replay":
        store["replay"] = store["fixture-destination"]
    elif fault == "manifest":
        store["manifest"] = b"wrong"
    elif fault == "session":
        session["attempt_id"] = "other"
    elif fault == "source":
        source.write_bytes(b"changed")
    else:
        remote = "/content/other.py"
    with pytest.raises(ReconciliationRequired), gate.checked(session, source, remote):
        pytest.fail("unsafe transfer")


@pytest.mark.parametrize("ids", ["../foo", ["../foo"], ["runner.py"] * 2, {}, None, []])
def test_package_artifact_ids_require_unique_safe_members(ids):
    from ideogram_manager.privacy import RemotePackage

    with pytest.raises(ValueError):
        RemotePackage(
            manifest_digest="a" * 64, profile_binding="b" * 64, artifact_ids=ids
        )


@pytest.mark.parametrize("field", ["account_name", "session_cookie", "private_key", "privateKey"])
def test_nested_private_fields(field):
    import json

    with pytest.raises(ValueError):
        package({}, json.dumps({"rows": [{field: "fixture"}]}).encode(), "parameters.json")
    with pytest.raises(ValueError):
        package({}, b"-----BEGIN PRIVATE KEY-----")


def test_staging_checks_before_publish(private_root):
    import json

    from ideogram_manager.staging import stage_remote_package
    from ideogram_manager.storage import atomic_write

    binding = {"profile_id": "p"*16, "destination_id": "d"*16,
               "rclone_remote_alias": "fixture", "config_revision": 1}
    config = {"binding": binding, "drive_root": "fixture:Work"}
    atomic_write(private_root/"privacy-profile.json", json.dumps(config).encode())
    manifest = {**config, "run_id": "run", "attempt_id": "attempt"}
    sent = []

    def stage(data):
        return stage_remote_package(private_root, manifest,
            {"runner.py": sha256(data).hexdigest()}, {"runner.py": data},
            publish=sent.append, write_challenge=lambda *_: None,
            read_challenge=lambda *_: None, read_manifest=lambda *_: sent[0])

    with pytest.raises(ValueError):
        stage(b"session_cookie='fixture'")
    assert not sent
    gate = stage(b"pass")
    assert sent == [gate.manifest]
