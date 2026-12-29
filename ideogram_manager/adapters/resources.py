"""Offline VM-first resolution of verified private release bytes."""

import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from ..packages import unpack_bundle, validate_assets
from ..storage import safe_child


def _valid(path, item):
    if not path.is_file() or path.stat().st_size != item["size"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"]


def resolve(
    manifest_bytes, expected_digest, *, mounted, vm, mount_verified, compatibility
):
    start = time.monotonic()
    if (
        mount_verified is not True
        or hashlib.sha256(manifest_bytes).hexdigest() != expected_digest
    ):
        raise ValueError("missing mount or manifest proof")
    report = json.loads(manifest_bytes)
    if (
        report.get("schema_version") != 2
        or report.get("planned_downloads")
        or report.get("compatibility") != compatibility
    ):
        raise ValueError("incompatible staged inventory")
    validate_assets(
        report["assets"], compatibility, reference=report["requires_reference"]
    )
    vm, mounted = Path(vm), Path(mounted)
    if vm.resolve().is_relative_to(
        mounted.resolve()
    ) or mounted.resolve().is_relative_to(vm.resolve()):
        raise ValueError("VM must be separate from mounted storage")
    paths = {}
    metrics = {
        "provider_bytes": 0,
        "drive_bytes": 0,
        "vm_bytes": 0,
        "operations": 0,
        "failures": 0,
        "extraction_seconds": 0.0,
        "peak_disk": 0,
    }
    for item in report["assets"]:
        target = safe_child(vm, item["path"])
        if _valid(target, item):
            metrics["vm_bytes"] += item["size"]
        else:
            source = safe_child(mounted, item["path"])
            if not _valid(source, item):
                # Only locations bound by the trusted manifest may replace a moved file.
                choices = {
                    safe_child(mounted, name) for name in item.get("alternates", [])
                }
                verified = [path for path in choices if _valid(path, item)]
                if len(verified) != 1:
                    raise ValueError("unverified dependency")
                source = verified[0]
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
                copy = Path(tmp) / "asset"
                shutil.copyfile(source, copy)
                if not _valid(copy, item):
                    raise ValueError("VM copy mismatch")
                os.replace(copy, target)
            metrics["drive_bytes"] += item["size"]
        if item["role"] == "bundle":
            before = time.monotonic()
            files = unpack_bundle(target.read_bytes(), limit=report["expanded"])
            if {k: hashlib.sha256(v).hexdigest() for k, v in files.items()} != item[
                "members"
            ]:
                raise ValueError("incompatible members")
            for name, data in files.items():
                child = safe_child(vm, "expanded/" + item["name"] + "/" + name)
                child.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=child.parent) as tmp:
                    copy = Path(tmp) / "member"
                    copy.write_bytes(data)
                    os.replace(copy, child)
                metrics["peak_disk"] += len(data)
            metrics["extraction_seconds"] += time.monotonic() - before
        metrics["operations"] += 1
        metrics["peak_disk"] += item["size"]
        paths[item["name"]] = target
    metrics["verification_seconds"] = (
        time.monotonic() - start - metrics["extraction_seconds"]
    )
    # Return a fresh, run-local loader map only after the whole inventory passes.
    # Mount paths never become loader paths, even after a move.
    aliases = {
        a["name"]: paths[a["name"]]
        for a in report["assets"]
        if a["role"] in {"model", "encoder"}
    }
    return {"paths": paths, "metrics": metrics, "aliases": aliases}
