"""Offline publication boundary acceptance checks."""

import json
from pathlib import Path

import pytest

from tools.privacy_scan import scan_publication

pytestmark = pytest.mark.offline


def test_staged_ignored_secret_is_blocked_without_echo(tmp_path: Path):
    (tmp_path / ".gitignore").write_text("secret.json\n", encoding="utf-8")
    secret = "refresh_token=fixture-private-value"
    (tmp_path / "secret.json").write_text(secret, encoding="utf-8")
    result = scan_publication(
        tmp_path, staged_paths=["secret.json"], include_history=False
    )
    rendered = json.dumps(result)
    assert result["status"] == "blocked"
    assert "fixture-private-value" not in rendered


def test_release_bundle_unknown_type_is_held(tmp_path: Path):
    (tmp_path / "release.bin").write_bytes(b"opaque fixture")
    result = scan_publication(
        tmp_path, release_paths=["release.bin"], include_history=False
    )
    assert result["status"] == "held"
    assert any(row["category"] == "unknown_type" for row in result["findings"])


def test_git_history_scans_supported_content_and_holds_unknown(
    tmp_path: Path, monkeypatch
):
    from tools import privacy_scan

    class Result:
        returncode = 0
        stderr = b""

        def __init__(self, stdout):
            self.stdout = stdout

    def fake_run(command, **kwargs):
        if command[3] == "rev-list":
            return Result(b"commit-a\n")
        if command[3] == "ls-tree":
            return Result(b"100644 blob abc\told.py\000100644 blob def\told.bin\0")
        if command[3:] == ["cat-file", "blob", "abc"]:
            return Result(b"api_key=fixture-history-secret\n")
        if command[3] == "show":
            return Result(b"binary fixture")
        raise AssertionError(command)

    monkeypatch.setattr(privacy_scan.subprocess, "run", fake_run)
    result = scan_publication(tmp_path, include_history=True)
    rendered = json.dumps(result)
    assert result["status"] in {"blocked", "held"}
    assert "fixture-history-secret" not in rendered
    assert any(row["category"] == "credential" for row in result["findings"])
    assert any(row["category"] == "unknown_type" for row in result["findings"])


def test_clean_publication_fixture_passes_without_history(tmp_path: Path):
    (tmp_path / "README.md").write_text(
        "Sanitized release fixture.\n", encoding="utf-8"
    )
    result = scan_publication(tmp_path, include_history=False)
    assert result["status"] == "passed"
    assert result["findings"] == []


def test_release_digest_binds_clean_bytes(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("one")
    before = scan_publication(tmp_path, include_history=False)
    doc.write_text("two")
    assert (
        before["scope_digest"]
        != scan_publication(tmp_path, include_history=False)["scope_digest"]
    )


def test_index_content_overrides_clean_worktree(tmp_path, monkeypatch):
    from subprocess import CompletedProcess

    from tools import privacy_scan

    (tmp_path / ".git").mkdir()
    (tmp_path / "clean.md").write_text("safe")

    def fake_git(cmd, **kwargs):
        if cmd[3] == "ls-files":
            return CompletedProcess(cmd, 0, b"100644 abc 0\tclean.md\0")
        assert cmd[3:] == ["cat-file", "blob", "abc"]
        return CompletedProcess(cmd, 0, b"api_key=synthetic")

    monkeypatch.setattr(privacy_scan.subprocess, "run", fake_git)
    assert scan_publication(tmp_path, include_history=False)["status"] == "blocked"


def test_outgoing_range_holds_failed_blob_read(tmp_path, monkeypatch):
    import subprocess

    from tools import privacy_scan

    def fake_git(cmd, **kwargs):
        if cmd[3] == "rev-list":
            assert cmd[4:] == ["--end-of-options", "base..tip"]
            return subprocess.CompletedProcess(cmd, 0, b"tip\n")
        if cmd[3] == "ls-tree":
            return subprocess.CompletedProcess(cmd, 0, b"100644 blob abc\tignored.md\0")
        raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(privacy_scan.subprocess, "run", fake_git)
    report = scan_publication(tmp_path, include_history=False, outgoing=["base..tip"])
    assert report["status"] == "held"
    assert report["findings"][0]["category"] == "git_inspection_failed"
