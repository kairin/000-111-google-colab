"""Offline contracts for typed privacy records and safe serialization."""

import hashlib

import pytest
from pydantic import ValidationError

from ideogram_manager.privacy import (
    ObserverGrant,
    PrivacyProfile,
    ProfileBoundRun,
    PublicationFinding,
    PublicationScan,
    RemotePackage,
    safe_json,
    token_digest,
)
from ideogram_manager.storage import safe_diagnostic

pytestmark = pytest.mark.offline


def test_profile_and_finding_reject_private_path_shapes():
    profile = PrivacyProfile(profile_id="profile-fixture-001", destination_id="dest-fixture-001", rclone_remote_alias="drive", config_revision=0)
    assert profile.rclone_remote_alias == "drive"
    with pytest.raises(ValidationError):
        PublicationFinding(relative_path="/home/private/file", category="private_path", severity="block", redacted_locator="file")


def test_scan_and_package_are_immutable_and_typed():
    finding = PublicationFinding(relative_path="notebook.ipynb", category="credential", severity="block", redacted_locator="cell-1")
    scan = PublicationScan(scan_id="scan-fixture-001", scope_digest="a" * 64, scanner_revision="privacy-001", status="blocked", findings=[finding])
    assert scan.findings[0].category == "credential"
    with pytest.raises(ValidationError):
        RemotePackage(manifest_digest="a" * 64, artifact_ids=["artifact"], profile_binding="profile-fixture-001", credential_transfer=True)


def test_observer_and_run_bind_opaque_ids():
    digest = hashlib.sha256(b"plan").hexdigest()
    grant = ObserverGrant(run_id="run-fixture-001-opaque", token_digest=token_digest("secret-fixture"), scope="counts", expires_at=2_000_000_000)
    bound = ProfileBoundRun(run_id="run-fixture-001-opaque", profile_id="profile-fixture-001-opaque", plan_digest=digest, destination_id="dest-fixture-001-opaque")
    assert grant.write_access is False
    assert bound.profile_id != bound.destination_id


def test_safe_serializers_do_not_echo_secret():
    payload = {"token": "fixture-secret-value", "path": "/home/private/photo.png"}
    assert "fixture-secret-value" not in safe_json(payload)
    assert "fixture-secret-value" not in safe_diagnostic(payload)


def test_private_names_and_diagnostics(tmp_path):
    import json

    from tools.privacy_scan import scan_scope

    email = "fixture" + "@example.invalid"
    key = "hf_" + "x"*22
    (tmp_path / (email+".txt")).write_text("clean")
    (tmp_path / "key.txt").write_text(key)
    report = scan_scope(tmp_path)
    assert {item["category"] for item in report["findings"]} >= {"account", "credential"}
    assert email not in json.dumps(report)
    for serialize in (safe_json, safe_diagnostic):
        output = serialize({"token": "dummy", "contacts": [email, key]})
        assert json.loads(output)["token"] == "[REDACTED]"
        assert email not in output and key not in output
