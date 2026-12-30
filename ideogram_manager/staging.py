"""Prepare a trusted registered inventory without allocating a Colab session."""

import hashlib
import io
import json
import re
import time
from pathlib import Path

from .adapters.providers import Providers
from .adapters.rclone import Rclone, relative
from .inventory import Inventory, publisher
from .profiles import digest, private_binding, require_binding
from .storage import atomic_write, opaque_id, safe_child


def _matches(info, asset):
    return info and info["size"] == asset["size"] and info["sha256"] == asset["sha256"]


def _put(drive, path, source, item, previous=None):
    drive.check_space(item["size"])
    if isinstance(drive, _ReleaseStore):
        temporary = drive.prepare(path, item, previous, source)
    else:
        temporary = ".staging/" + opaque_id()
        drive.write(temporary, source, item["size"])
    if not _matches(drive.inspect(temporary), item):
        raise OSError("staged file integrity failure")
    if drive.inspect(path) != previous:
        raise ValueError("Drive destination changed during transfer")
    drive.promote(temporary, path, previous=previous)
    result = drive.inspect(path)
    if not _matches(result, item):
        raise OSError("published file integrity failure")
    return result


def _document(drive, path, body):
    data = json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()
    info = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    previous = drive.inspect(path)
    if previous is None:
        _put(drive, path, io.BytesIO(data), info)
    elif not _matches(previous, info):
        raise ValueError("attempt already published with different evidence")
    return info["sha256"]


def _validate(root, item, providers):
    for field in ("role", "name", "revision"):
        if not isinstance(item.get(field), str) or not item[field].strip():
            raise ValueError("incomplete asset identity")
    if (
        type(item.get("size")) is not int
        or item["size"] < 0
        or not re.fullmatch("[a-f0-9]{64}", item.get("sha256", ""))
    ):
        raise ValueError("invalid asset size or fingerprint")
    relative(item["path"])
    for alternate in item.get("alternates", []):
        relative(alternate)
    if "provider" in item:
        if "source" in item:
            raise ValueError("ambiguous source")
        providers.resolve(item)
    elif item.get("planned_download"):
        raise ValueError("only registered providers can defer acquisition")
    elif "source" in item:
        safe_child(root, item["source"])


def _stage_item(root, key, item, db, drive, providers):
    old = db.execute("SELECT * FROM assets WHERE key=?", (key,)).fetchone()
    paths = [item["path"], *item.get("alternates", [])]
    if old:
        paths.append(old["location"])
    result = {
        k: item[k] for k in ("role", "name", "revision", "size", "sha256", "path")
    }
    if isinstance(drive, _ReleaseStore):
        result.update(schema=item["schema"], compatibility=item["compatibility"])
        if "alternates" in item:
            result["alternates"] = [relative(name) for name in item["alternates"]]
        if item["role"] == "bundle":
            result["members"] = item["members"]
    if "provider" in item and not isinstance(drive, _ReleaseStore):
        provider = item["provider"]
        result["provider"] = {
            k: provider[k] for k in ("kind", "repo", "file") if k in provider
        }
    changed = old and (old["revision"], old["sha"]) != (
        item["revision"],
        item["sha256"],
    )
    if changed:
        Inventory.check_update(db, key, previous=old, paths=paths)
    observed = {}
    for path in dict.fromkeys(paths):
        info = drive.inspect(path)
        observed[path] = info
        if _matches(info, item):
            result.update(path=path, disposition="reused")
            break
    else:
        if item.get("planned_download"):
            return dict(result, disposition="planned_download")
        Inventory.check_update(db, key, previous=old, paths=(result["path"],))
        if old:
            result["path"] = old["location"]
        existing = observed[result["path"]]
        if existing and (not old or old["object_id"] != existing["id"]):
            raise ValueError("destination belongs to an unrecognized Drive object")
        if existing and (existing["size"], existing["sha256"]) != (
            old["size"],
            old["sha"],
        ):
            raise ValueError("managed Drive object changed since verification")
        if old:
            # Drive replacement is external to SQLite.  Commit the readiness
            # fence first so a crash after publication cannot leave old runs ready.
            Inventory.invalidate(db, key, previous=old, paths=paths)
            db.commit()
        if "source" in item:
            path = safe_child(root, item["source"])
            with path.open("rb") as source:
                if (
                    path.stat().st_size != item["size"]
                    or hashlib.file_digest(source, "sha256").hexdigest()
                    != item["sha256"]
                ):
                    raise ValueError("local asset integrity failure")
                source.seek(0)
                info = _put(drive, result["path"], source, item, existing)
        elif "provider" in item:
            drive.check_space(item["size"])
            with providers.open(item) as source:
                info = _put(drive, result["path"], source, item, existing)
        else:
            raise ValueError("required asset missing or mismatched")
        result["disposition"] = "transferred"
    result.update(object_id=info["id"], persistence="drive")
    Inventory.publish(db, key, result, info, previous=old, paths=paths)
    return result


def stage(root: Path, manifest: dict, *, drive=None) -> dict:
    """Stage approved files. Relative local sources are rooted in the private workspace."""
    if drive is None or isinstance(drive, Rclone) or "release_digest" in manifest:
        return stage_release(root, manifest, drive=drive)
    return _stage(root, manifest, drive=drive)


def _stage(root, manifest, *, drive, release=None):
    # Character batches have their own acquisition policy. Never restore R13 weights from Drive.
    if (
        manifest.get("workflow", "ideogram-person-transfer")
        != "ideogram-person-transfer"
    ):
        raise ValueError("unsupported workflow for Drive staging")
    run = manifest["run_id"]
    attempt = manifest.get("attempt_id", opaque_id())
    if any(
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", x) for x in (run, attempt)
    ):
        raise ValueError("invalid run or attempt")
    if not manifest["assets"]:
        raise ValueError("empty inventory")
    remote = manifest["drive_root"]
    binding = manifest.get("binding")
    if (
        drive is None
        or isinstance(drive, Rclone)
        or binding is not None
        or private_binding(root)
    ):
        binding = require_binding(root, binding, destination=remote)
    if drive is None or isinstance(drive, Rclone):
        drive = Rclone(remote, workspace=root, binding=binding)
    else:
        Rclone(remote)  # Validate destination syntax for injected offline storage.
    providers = Providers()
    entries = {}
    paths = set()
    for item in manifest["assets"]:
        _validate(root, item, providers)
        scope = item["path"] if item["path"].startswith(("Runs/", "Results/")) else ""
        key = digest([remote, scope, item["role"], item["name"]])
        if key in entries or item["path"] in paths:
            raise ValueError("duplicate asset identity or path")
        entries[key] = item
        paths.add(item["path"])
    plan = manifest.get("plan_digest") or digest(
        [
            [a[k] for k in ("role", "name", "revision", "size", "sha256")]
            for a in entries.values()
        ]
    )
    if not re.fullmatch("[a-f0-9]{64}", plan):
        raise ValueError("invalid plan digest")
    with publisher(root):
        if release is not None:
            drive = _ReleaseStore(root, drive, manifest, release)
        try:
            if release is not None:
                drive.preflight(entries)
            return _publish(
                root, drive, providers, run, attempt, entries, plan, binding
            )
        finally:
            if release is not None:
                drive.save_metrics()


def _publish(root, drive, providers, run, attempt, entries, plan, binding):
    inventory = Inventory(root, binding=binding)
    inventory.begin(run)
    assets = []
    for key, item in entries.items():
        with inventory.transaction() as db:
            assets.append(_stage_item(root, key, item, db, drive, providers))
    folder = f"Runs/{run}/{attempt}"
    report = {
        "schema_version": 1,
        "run_id": run,
        "attempt_id": attempt,
        "plan_digest": plan,
        "assets": assets,
        "planned_downloads": [
            a for a in assets if a["disposition"] == "planned_download"
        ],
        "transfers": sum(a["disposition"] == "transferred" for a in assets),
        "manifest_path": folder + "/manifest.json",
        "receipt_path": folder + "/receipt.json",
    }
    if report["planned_downloads"]:
        return report
    if isinstance(drive, _ReleaseStore):
        report = drive.freeze(report)
    with inventory.transaction() as db:
        for key, item in zip(entries, assets, strict=True):
            if (
                item["disposition"] != "planned_download"
                and not db.execute(
                    "SELECT 1 FROM assets WHERE key=? AND revision=? AND sha=? AND location=?",
                    (key, item["revision"], item["sha256"], item["path"]),
                ).fetchone()
            ):
                raise ValueError("inventory changed during preparation")
        checksum = _document(drive, report["manifest_path"], report)
        _document(
            drive,
            report["receipt_path"],
            {
                "schema_version": 1,
                "run_id": run,
                "attempt_id": attempt,
                "plan_digest": plan,
                "sha256": checksum,
            },
        )
        Inventory.snapshot(db, run, entries, report)
    return report


def stage_remote_package(root, manifest, approved, artifacts, *, publish, **challenge):
    """Freeze the control package before the first destination write."""
    from .package_gate import RemoteGate

    def current():
        return require_binding(
            root, manifest["binding"], destination=manifest["drive_root"]
        )

    gate = RemoteGate(
        manifest["run_id"],
        manifest["attempt_id"],
        current(),
        approved,
        artifacts,
        **challenge,
    )
    current()
    publish(gate.manifest)
    current()
    return gate


def stage_release(root, manifest, *, drive=None, limits=None):
    """Strict entry for registered Prepare, also usable with a fake store."""
    from .packages import preflight

    binding = require_binding(
        root, manifest.get("binding"), destination=manifest["drive_root"]
    )
    if not manifest.get("attempt_id"):
        raise ValueError("attempt required")
    limits = limits if limits is not None else manifest.get("limits")
    peak = preflight(root, manifest, limits)
    release = {
        "schema_version": 2,
        "scope_digest": digest([binding.model_dump(), manifest["drive_root"]]),
        "release_digest": manifest["release_digest"],
        "compatibility": manifest["compatibility"],
        "expected_outputs": manifest["expected_outputs"],
        "requires_reference": manifest.get("requires_reference", False),
        "expanded": limits["expanded"],
    }
    if "parity" in manifest or drive is None or isinstance(drive, Rclone):
        from .releases import staged_parity

        release["parity"] = staged_parity(root, manifest)
    if drive is None or isinstance(drive, Rclone):
        drive = Rclone(manifest["drive_root"], workspace=root, binding=binding)
    return _stage(root, manifest, drive=drive, release=(release, limits, peak))


class _ReleaseStore:
    """Private intent log. A lost response requires inspection before replay."""

    def __init__(self, root, drive, manifest, release):
        self.drive = drive
        self.root = root
        self.manifest = manifest
        self.release, self.limits, peak = release
        self.start = time.monotonic()
        self.metrics = {
            "operations": 0,
            "asset_bytes": 0,
            "control_bytes": 0,
            "peak_disk": peak,
            "failures": 0,
        }
        self.folder = safe_child(
            root,
            "stage-intents/" + digest([manifest["run_id"], manifest["attempt_id"]]),
        )
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.snapshot = digest([manifest, self.release, self.limits])
        record = safe_child(self.folder, "snapshot")
        if record.exists() and record.read_text() != self.snapshot:
            raise ValueError("attempt requires original snapshot")
        atomic_write(record, self.snapshot.encode())

    def _check(self):
        require_binding(
            self.root, self.manifest["binding"], destination=self.manifest["drive_root"]
        )
        self.metrics["operations"] += 1

    def inspect(self, path):
        self._check()
        return self.drive.inspect(path)

    def check_space(self, size):
        self._check()
        self.drive.check_space(size + self.limits["reserve"])

    def preflight(self, entries):
        delta = []
        for item in entries.values():
            paths = [item["path"], *item.get("alternates", [])]
            if not any(_matches(self.inspect(path), item) for path in paths):
                delta.append(item["size"])
        self.check_space(
            sum(delta)
            + max(delta, default=0) * (1 + self.limits["retries"])
            + 2 * len(json.dumps(self.manifest))
        )

    def prepare(self, path, item, previous, source):
        file = safe_child(self.folder, digest([path]) + ".json")
        if file.exists():
            intent = json.loads(file.read_bytes())
            temporary = relative(intent["temp"])
            if intent["previous"] != previous or intent["sha256"] != item["sha256"]:
                raise ValueError("uncertain destination requires reconciliation")
            staged = self.inspect(temporary)
            if _matches(staged, item):
                return temporary
            raise ValueError("unverified temporary requires reconciliation")
        temporary = ".staging/" + opaque_id()
        intent = {"temp": temporary, "previous": previous, "sha256": item["sha256"]}
        atomic_write(file, json.dumps(intent).encode())
        self._check()
        self.drive.write(temporary, source, item["size"])
        kind = "asset_bytes" if "role" in item else "control_bytes"
        self.metrics[kind] += item["size"]
        return temporary

    def promote(self, temp, path, *, previous):
        self._check()
        self.drive.promote(temp, path, previous=previous)

    def freeze(self, report):
        report.update(self.release)
        file = safe_child(self.folder, "report.json")
        if file.exists():
            old = json.loads(file.read_bytes())
            for prior, current in zip(old["assets"], report["assets"], strict=True):
                if prior | {"disposition": current["disposition"]} != current:
                    raise ValueError("published evidence changed")
            return old
        atomic_write(file, json.dumps(report).encode())
        return report

    def save_metrics(self):
        import sys

        self.metrics["failures"] = int(sys.exc_info()[0] is not None)
        self.metrics["verification_seconds"] = time.monotonic() - self.start
        atomic_write(
            safe_child(self.folder, "metrics-" + opaque_id() + ".json"),
            json.dumps(self.metrics).encode(),
        )
