"""Offline, immutable conditioning packages. The expected digest comes from the manager."""

import hashlib
import io
import json
import re
import stat
import zipfile
from pathlib import Path

from .adapters.rclone import relative
from .compatibility import check_evidence
from .privacy import inspect_remote_artifact
from .profiles import digest
from .storage import atomic_write, private_root, safe_child

_MANIFEST = "manifest.json"
_RECEIPT = "receipt.json"
_CONDITIONING = "conditioning.json"


def _binding(run_id, attempt_id, plan_digest):
    if (
        not all(
            isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", value)
            for value in (run_id, attempt_id)
        )
        or not isinstance(plan_digest, str)
        or not re.fullmatch("[a-f0-9]{64}", plan_digest)
    ):
        raise ValueError("invalid package identity")
    return {
        "schema_version": 1,
        "run_id": run_id,
        "attempt_id": attempt_id,
        "plan_digest": plan_digest,
    }


def _encode(data):
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _describe(artifacts):
    if not isinstance(artifacts, dict) or _CONDITIONING not in artifacts:
        raise ValueError("conditioning is missing")
    files = {}
    for name, data in artifacts.items():
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name)
            or name in (_MANIFEST, _RECEIPT)
            or not isinstance(data, bytes)
            or not data
        ):
            raise ValueError("invalid package file")
        files[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return files


def _check_provenance(evidence, provenance, artifacts):
    check_evidence(evidence, provenance, artifacts[_CONDITIONING])
    if (
        "caption.txt" in artifacts
        and hashlib.sha256(artifacts["caption.txt"]).hexdigest()
        != provenance["caption_sha256"]
    ):
        raise ValueError("caption mismatch")


def export_package(
    root: Path, *, run_id, attempt_id, plan_digest, provenance, artifacts, evidence
) -> str:
    binding = _binding(run_id, attempt_id, plan_digest)
    files = _describe(artifacts)
    _check_provenance(evidence, provenance, artifacts)
    manifest = {
        **binding,
        "provenance": provenance,
        "evidence": evidence,
        "files": files,
    }
    expected = digest(manifest)
    private_root(root.parent)
    root.mkdir(mode=0o700)
    for name, data in artifacts.items():
        atomic_write(root / name, data)
    atomic_write(root / _MANIFEST, _encode(manifest))
    atomic_write(root / _RECEIPT, _encode({**binding, "manifest_sha256": expected}))
    return expected


def _read(root, name):
    file = safe_child(root, name)
    if not file.is_file():
        raise ValueError("missing package file")
    return file.read_bytes()


def verify_package(
    root: Path, *, run_id, attempt_id, plan_digest, provenance, manifest_digest
) -> dict[str, bytes]:
    """Return the exact verified bytes, avoiding a second read from mutable storage."""
    binding = _binding(run_id, attempt_id, plan_digest)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("missing package directory")
    if _read(root, _RECEIPT) != _encode(
        {**binding, "manifest_sha256": manifest_digest}
    ):
        raise ValueError("package receipt mismatch")
    raw = _read(root, _MANIFEST)
    if hashlib.sha256(raw).hexdigest() != manifest_digest:
        raise ValueError("untrusted package manifest")
    manifest = json.loads(raw)
    if (
        not isinstance(manifest, dict)
        or manifest.get("provenance") != provenance
        or not isinstance(manifest.get("files"), dict)
        or any(manifest.get(k) != v for k, v in binding.items())
    ):
        raise ValueError("incompatible package identity or destination")
    names = manifest["files"].keys()
    if {p.name for p in root.iterdir()} != set(names) | {_MANIFEST, _RECEIPT}:
        raise ValueError("unexpected or missing package entries")
    artifacts = {name: _read(root, name) for name in names}
    if _describe(artifacts) != manifest["files"]:
        raise ValueError("corrupt package file")
    _check_provenance(manifest.get("evidence"), provenance, artifacts)
    return artifacts


ROLES = frozenset(
    ["model", "encoder", "input", "runner", "library", "node", "workflow", "notebook"]
)
MAX_EXPANDED = 32 * 1024 * 1024


def _name(value):
    relative(value)
    if re.search(
        r"(?i)(?:g64|rclone|credential|profile|oauth|secret|\.env|private.key|\.ssh|@|(?:^|/)nas(?:/|$))",
        value,
    ):
        raise ValueError("held or private package entry")


def _source(name, data):
    _name(name)
    if Path(name).suffix not in (".py", ".json"):
        raise ValueError("unsupported source type")
    inspect_remote_artifact(
        "runner.py" if name.endswith(".py") else "workflow.json", data
    )


def build_bundle(files):
    if not files or len(files) > 1024 or sum(map(len, files.values())) > MAX_EXPANDED:
        raise ValueError("source bundle limit")
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w") as archive:
        for name, data in sorted(files.items()):
            _source(name, data)
            archive.writestr(zipfile.ZipInfo(name), data)
    return result.getvalue()


def unpack_bundle(raw, *, limit):
    files = {}
    if type(limit) is not int or limit < 0 or len(raw) > MAX_EXPANDED + 1024 * 1024:
        raise ValueError("bundle limit")
    remaining = min(limit, MAX_EXPANDED)
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if not 0 < len(archive.infolist()) <= 1024:
                raise ValueError("member count")
            for member in archive.infolist():
                remaining -= member.file_size
                if (
                    remaining < 0
                    or member.filename in files
                    or member.is_dir()
                    or stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG)
                ):
                    raise ValueError("unsafe package member")
                data = archive.read(member)
                _source(member.filename, data)
                files[member.filename] = data
    except (zipfile.BadZipFile, RuntimeError) as exc:
        raise ValueError("invalid bundle") from exc
    return files


def validate_assets(assets, compatibility, *, reference=False):
    if (
        not isinstance(compatibility, dict)
        or set(compatibility) != {"python", "platform", "torch", "cuda"}
        or any(
            not isinstance(x, str)
            or not re.fullmatch(r"[A-Za-z0-9_.+-]+", x)
            or x.lower() in ("latest", "unknown", "any")
            for x in compatibility.values()
        )
    ):
        raise ValueError("unsupported lock")
    roles = set()
    paths = set()
    names = set()
    for item in assets:
        role = item.get("role")
        if role not in ROLES | {"reference", "bundle"}:
            raise ValueError("unrecognized role")
        roles.add(role)
        for field in ("name", "revision", "schema", "path"):
            _name(item.get(field))
        if item["revision"].lower() in ("main", "latest", "master", "unknown"):
            raise ValueError("unpinned asset")
        if (
            item.get("compatibility") != compatibility
            or type(item.get("size")) is not int
            or item["size"] <= 0
            or not re.fullmatch("[a-f0-9]{64}", item.get("sha256", ""))
        ):
            raise ValueError("incomplete pin")
        if (
            item["name"] in names
            or item["path"] in paths
            or item.get("planned_download")
        ):
            raise ValueError("ambiguous or incomplete asset")
        names.add(item["name"])
        paths.add(item["path"])
        for alt in item.get("alternates", []):
            _name(alt)
    if not ROLES <= roles or (reference and "reference" not in roles):
        raise ValueError("missing release role")


def preflight(root, manifest, limits):
    assets = manifest["assets"]
    validate_assets(
        assets,
        manifest["compatibility"],
        reference=manifest.get("requires_reference", False),
    )
    for key in ("release_digest", "plan_digest"):
        if not re.fullmatch("[a-f0-9]{64}", manifest.get(key, "")):
            raise ValueError("missing release identity")
    outputs = manifest.get("expected_outputs")
    if (
        not isinstance(outputs, list)
        or not outputs
        or len(set(outputs)) != len(outputs)
    ):
        raise ValueError("missing output registration")
    for path in outputs:
        _name(path)
    if not isinstance(limits, dict) or any(
        type(limits.get(k)) is not int or limits[k] < 0
        for k in ("vm_free", "scratch", "outputs", "reserve", "expanded", "retries")
    ):
        raise ValueError("unknown capacity")
    if limits["retries"] > 3 or not limits["reserve"] or not limits["outputs"]:
        raise ValueError("unbounded release")
    size = sum(a["size"] for a in assets)
    peak = (
        size
        + sum(limits[k] for k in ("scratch", "outputs", "reserve", "expanded"))
        + max(a["size"] for a in assets) * limits["retries"]
    )
    if peak > limits["vm_free"]:
        raise OSError("VM capacity")
    expanded = 0
    for item in assets:
        if "source" in item:
            _name(item["source"])
            path = safe_child(root, item["source"])
            if not path.is_file() or path.stat().st_size != item["size"]:
                raise ValueError("missing or unstable local asset")
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != item["sha256"]:
                    raise ValueError("local asset mismatch")
            if item["role"] == "notebook":
                from tools.privacy_scan import scan_file

                if path.suffix != ".ipynb" or scan_file(path, root):
                    raise ValueError("unreviewed notebook content")
            elif item["role"] == "bundle":
                files = unpack_bundle(
                    path.read_bytes(), limit=limits["expanded"] - expanded
                )
                expanded += sum(map(len, files.values()))
                if item.get("members") != {
                    n: hashlib.sha256(d).hexdigest() for n, d in files.items()
                }:
                    raise ValueError("bundle member mismatch")
            elif item["role"] in ("runner", "workflow", "library", "node"):
                inspect_remote_artifact(
                    "workflow.json" if item["role"] == "workflow" else "runner.py",
                    path.read_bytes(),
                )
        elif item["role"] in (
            "runner",
            "workflow",
            "library",
            "node",
            "bundle",
            "notebook",
        ):
            raise ValueError("local reviewed source required")
    return peak
