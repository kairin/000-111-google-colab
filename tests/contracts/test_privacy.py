"""Offline contracts for the public-material privacy scanner."""

import base64
import json
import tarfile
import zipfile
from pathlib import Path

import pytest

from tools.privacy_scan import scan_scope

pytestmark = pytest.mark.offline


@pytest.mark.parametrize(
    "name,content,category",
    [
        ("token.py", "HF_TOKEN=hf_fixture_1234567890\n", "credential"),
        ("account.md", "owner@gmail.com\n", "account"),
        ("path.txt", "/home/private-user/photo.png\n", "private_path"),
        ("url.txt", "http://192.168.1.20:8189/view\n", "private_url"),
        ("drive.json", '{"fileId": "abcde1234567890"}\n', "drive_identifier"),
    ],
)
def test_canaries_block_without_echoing_value(tmp_path: Path, name, content, category):
    (tmp_path / name).write_text(content, encoding="utf-8")
    result = scan_scope(tmp_path)
    assert result["status"] == "blocked"
    assert any(row["category"] == category for row in result["findings"])
    rendered = json.dumps(result)
    assert "fixture" not in rendered and "private-user" not in rendered


def test_clean_supported_tree_passes(tmp_path: Path):
    (tmp_path / "README.md").write_text("A sanitized example.\n", encoding="utf-8")
    (tmp_path / "manifest.json").write_text('{"revision": "abc"}\n', encoding="utf-8")
    result = scan_scope(tmp_path)
    assert result["status"] == "passed"
    assert result["findings"] == []


def test_unknown_file_is_held(tmp_path: Path):
    (tmp_path / "payload.weird").write_bytes(b"fixture")
    result = scan_scope(tmp_path)
    assert result["status"] == "held"
    assert result["findings"][0]["category"] == "unknown_type"


def test_symlink_is_blocked(tmp_path: Path):
    target = tmp_path / "target.txt"
    target.write_text("safe", encoding="utf-8")
    (tmp_path / "link.txt").symlink_to(target)
    result = scan_scope(tmp_path)
    assert result["status"] == "blocked"
    assert any(row["category"] == "symlink" for row in result["findings"])


def test_archive_member_canary_is_detected(tmp_path: Path):
    archive = tmp_path / "bundle.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("nested/config.json", '{"api_key": "fixture-secret"}')
    result = scan_scope(tmp_path)
    assert result["status"] == "blocked"
    assert any(row["category"] == "credential" for row in result["findings"])
    assert "fixture-secret" not in json.dumps(result)


def test_archive_traversal_and_tar_symlink_are_blocked(tmp_path: Path):
    zip_path = tmp_path / "bad.zip"
    with zipfile.ZipFile(zip_path, "w") as handle:
        handle.writestr("../escape.txt", "safe")
    tar_path = tmp_path / "bad.tar"
    outside = tmp_path / "outside.txt"
    outside.write_text("safe", encoding="utf-8")
    with tarfile.open(tar_path, "w") as handle:
        info = tarfile.TarInfo("link.txt")
        info.type = tarfile.SYMTYPE
        info.linkname = str(outside)
        handle.addfile(info)
    result = scan_scope(tmp_path)
    assert result["status"] == "blocked"
    assert (
        sum(row["category"] == "unsafe_archive_member" for row in result["findings"])
        == 2
    )


def test_scope_digest_is_deterministic(tmp_path: Path):
    (tmp_path / "a.txt").write_text("same", encoding="utf-8")
    first = scan_scope(tmp_path)
    second = scan_scope(tmp_path)
    assert first["scope_digest"] == second["scope_digest"]
    assert first["scanner_revision"] == "privacy-001"


def test_image_exif_metadata_is_blocked(tmp_path: Path):
    from PIL import Image

    image = Image.new("RGB", (2, 2), "white")
    exif = image.getexif()
    exif[0x010E] = "private location fixture"
    image.save(tmp_path / "photo.jpg", exif=exif)
    result = scan_scope(tmp_path)
    assert result["status"] == "blocked"
    assert result["findings"][0]["category"] == "image_metadata"


def test_notebook_attachment_is_decoded_and_scanned(tmp_path: Path):
    encoded = base64.b64encode(b"api_key=fixture-secret").decode()
    notebook = {
        "cells": [
            {
                "cell_type": "markdown",
                "attachments": {"x.svg": {"image/svg+xml": encoded}},
            }
        ]
    }
    (tmp_path / "review.ipynb").write_text(json.dumps(notebook), encoding="utf-8")
    result = scan_scope(tmp_path)
    assert result["status"] == "blocked"
    assert any(row["category"] == "credential" for row in result["findings"])


def test_unknown_notebook_attachment_encoding_is_held(tmp_path: Path):
    notebook = {
        "cells": [
            {
                "cell_type": "markdown",
                "attachments": {"x.bin": {"application/octet-stream": "abc"}},
            }
        ]
    }
    (tmp_path / "review.ipynb").write_text(json.dumps(notebook), encoding="utf-8")
    result = scan_scope(tmp_path)
    assert result["status"] == "held"
    assert any(
        row["category"] == "unknown_notebook_encoding" for row in result["findings"]
    )


@pytest.mark.parametrize(
    "cells",
    [
        None,
        [{"source": ["api_", "key=synthetic"]}],
        [{"outputs": [{"data": {"image/png": "YWJj"}}]}],
    ],
)
def test_unsafe_notebook_does_not_pass(tmp_path, cells):
    (tmp_path / "case.ipynb").write_text(json.dumps({"cells": cells}))
    assert scan_scope(tmp_path)["status"] != "passed"


def test_stripped_png_passes(tmp_path):
    from PIL import Image, PngImagePlugin

    path = tmp_path / "case.png"
    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", "synthetic")
    Image.new("RGB", (2, 2)).save(path, pnginfo=info)
    assert scan_scope(tmp_path)["status"] == "blocked"
    with Image.open(path) as image:
        clean = Image.frombytes(image.mode, image.size, image.tobytes())
    clean.save(path)
    assert scan_scope(tmp_path)["status"] == "passed"


@pytest.mark.parametrize("category", ["credential", "account"])
@pytest.mark.parametrize("target", ["tracked", "metadata", "archive", "release"])
def test_cross_story_publication(tmp_path, monkeypatch, target, category):
    from types import SimpleNamespace

    from tools import privacy_scan

    marker = (
        "hf_" + "Z" * 22 if category == "credential" else "fixture" + "@example.invalid"
    )
    content = json.dumps({"note": marker})
    staged = []
    bundles = []
    if target == "tracked":
        (tmp_path / ".git").mkdir()

        def fake_git(argv, **kwargs):
            args = argv[3:]
            if args == ["ls-files", "--stage", "-z"]:
                return SimpleNamespace(
                    returncode=0, stdout=b"100644 blob01 0\ttracked.json\0"
                )
            assert args == ["cat-file", "blob", "blob01"]
            return SimpleNamespace(returncode=0, stdout=content.encode())

        monkeypatch.setattr(privacy_scan.subprocess, "run", fake_git)
    elif target == "metadata":
        notebook = tmp_path / "fixture.ipynb"
        notebook.write_text(json.dumps({"metadata": {"note": marker}, "cells": []}))
        staged.append(notebook.name)
    else:
        bundle = tmp_path / "assets.zip"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("profile.json", content)
        if target == "archive":
            staged.append(bundle.name)
        else:
            (tmp_path / "README.md").write_text("Clean release source")
            staged.append("README.md")
            bundles.append(bundle.name)
    result = privacy_scan.scan_publication(
        tmp_path, staged_paths=staged, release_paths=bundles, include_history=False
    )
    assert result["status"] == "blocked"
    assert any(r["category"] == category for r in result["findings"])
    assert marker not in json.dumps(result)


def test_profile_log_report_and_notebook_boundary(private_root):
    from ideogram_manager.journal import Journal
    from ideogram_manager.notebook import validate_profile
    from ideogram_manager.profiles import private_binding
    from ideogram_manager.storage import atomic_write, safe_diagnostic

    marker = "hf_" + "Z" * 22
    account = "fixture" + "@example.invalid"
    payload = {
        "inputs": [{"note": marker, "contact": account}],
        "authorization": marker,
    }
    atomic_write(private_root / "privacy-profile.json", json.dumps(payload).encode())
    with pytest.raises(PermissionError) as error:
        private_binding(private_root)
    with pytest.raises(ValueError) as rejected:
        validate_profile({"run_id": "fixture", "credentials": marker})
    (private_root / "privacy-profile.json").unlink()
    journal = Journal(private_root / "manager.sqlite")
    journal.import_event(
        dict(
            payload,
            schema_version=1,
            run_id="r",
            attempt_id="a",
            sequence=1,
            state="held",
        )
    )
    for text in (
        str(error.value),
        str(rejected.value),
        safe_diagnostic(payload),
        json.dumps(journal.events("r")),
    ):
        assert account not in text and marker not in text


@pytest.mark.parametrize("provider", ["hf", "civitai"])
def test_provider_failure_private(monkeypatch, provider, capsys):
    from ideogram_manager.adapters import providers

    marker = "hf_" + "X" * 21
    monkeypatch.setenv("HF_TOKEN", marker)
    monkeypatch.setenv("CIVITAI_API_KEY", marker)
    monkeypatch.setattr(providers.shutil, "which", lambda *_: "fixture")

    class Offline:
        def open(self, request, timeout):
            assert request.get_header("Authorization") == "Bearer " + marker
            raise OSError(marker)

    monkeypatch.setattr(providers, "build_opener", lambda *_: Offline())
    item = {
        "provider": {
            "kind": provider,
            "access": True,
            "license": True,
            "repo": "example/test",
            "file": "model.dat",
        },
        "revision": "d" * 40 if provider == "hf" else "42",
    }
    with (
        pytest.raises(OSError, match="provider download unavailable") as failed,
        providers.Providers().open(item),
    ):
        pytest.fail("unexpected response")
    captured = capsys.readouterr()
    assert marker not in str(failed.value) + captured.out + captured.err
