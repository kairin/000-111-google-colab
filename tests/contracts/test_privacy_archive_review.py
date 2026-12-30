"""Regression contracts for privacy scanner archive and scope boundaries."""

import json
import zipfile
from pathlib import Path

import pytest

from tools.privacy_scan import scan_scope

pytestmark = pytest.mark.offline


def test_unsupported_archive_member_is_held(tmp_path: Path):
    archive = tmp_path / "payload.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("private.bin", b"password=fixture-secret")
    result = scan_scope(tmp_path)
    assert result["status"] in {"blocked", "held"}
    assert result["status"] != "passed"


def test_nested_archive_is_scanned(tmp_path: Path):
    nested = tmp_path / "nested.zip"
    with zipfile.ZipFile(nested, "w") as handle:
        handle.writestr("secret.txt", "api_" + "key=fix" + "ture-secret")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as handle:
        handle.write(nested, "nested.zip")
    nested.unlink()
    result = scan_scope(tmp_path)
    assert result["status"] == "blocked"
    assert any(row["category"] == "credential" for row in result["findings"])


def test_archive_member_locator_does_not_echo_private_name(tmp_path: Path):
    archive = tmp_path / "payload.zip"
    private_name = "users/alice/private-drive-token.txt"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("../" + private_name, "safe")
    result = scan_scope(tmp_path)
    rendered = json.dumps(result)
    assert result["status"] == "blocked"
    assert private_name not in rendered


def test_absolute_path_outside_scope_is_rejected(tmp_path: Path):
    scope = tmp_path / "scope"
    scope.mkdir()
    outside = tmp_path / "outside-privacy-fixture.txt"
    outside.write_text("safe", encoding="utf-8")
    result = scan_scope(scope, [outside])
    assert result["status"] in {"blocked", "held"}
    assert result["status"] != "passed"


def test_archive_expansion_budget_is_cumulative(tmp_path: Path, monkeypatch):
    # The implementation contract uses this aggregate budget name. A small
    # fixture threshold keeps the test independent of the production default.
    archive = tmp_path / "many.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as handle:
        for index in range(4):
            handle.writestr(f"{index}.txt", "safe\n" * 200)
    assert scan_scope(tmp_path)["status"] == "passed"
    monkeypatch.setattr("tools.privacy_scan.MAX_ARCHIVE_EXPANDED_BYTES", 1024)
    result = scan_scope(tmp_path)
    assert result["status"] in {"blocked", "held"}
    assert any("archive" in row["category"] for row in result["findings"])


def test_corrupt_archive_is_held(tmp_path: Path):
    (tmp_path / "bad.zip").write_bytes(b"PK\x03\x04corrupt")
    result = scan_scope(tmp_path)
    assert result["status"] in {"blocked", "held"}
    assert result["status"] != "passed"
