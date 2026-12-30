"""Local-only preparation of a frozen, approved Colab control package."""

import hashlib
import json
import secrets
import tempfile
from contextlib import contextmanager
from pathlib import Path
from types import MappingProxyType

from .journal import ReconciliationRequired
from .privacy import PrivacyProfile, RemotePackage, inspect_remote_artifact
from .storage import atomic_write


def _digest(data):
    return hashlib.sha256(data).hexdigest()


class RemoteGate:
    """Bind the local approval and provider challenge to one session attempt."""

    def __init__(
        self,
        run_id,
        attempt_id,
        profile: PrivacyProfile,
        approved,
        artifacts,
        *,
        write_challenge,
        read_challenge,
        read_manifest,
    ):
        files = dict(artifacts)
        if not files or set(files) != set(approved):
            raise ValueError("incomplete approved package")
        for name, data in files.items():
            inspect_remote_artifact(name, data)
            if approved[name] != _digest(data):
                raise ValueError("package digest mismatch")
        self.run_id = run_id
        self.attempt_id = attempt_id
        self.destination = profile.destination_id
        binding = _digest(profile.binding_key().encode())
        self.manifest = json.dumps(
            {
                "binding": binding,
                "request": _digest(json.dumps([run_id, attempt_id]).encode()),
                "artifacts": dict(approved),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        self.package = RemotePackage(
            manifest_digest=_digest(self.manifest),
            artifact_ids=tuple(sorted(files)),
            profile_binding=binding,
        )
        files["manifest.json"] = self.manifest
        self._files = MappingProxyType(files)
        self._write = write_challenge
        self._read = read_challenge
        self._manifest = read_manifest

    @contextmanager
    def checked(self, session, source: Path, remote: str):
        """Read staged manifest through the mount and challenge via local readback."""
        if (
            session["run_id"] != self.run_id
            or session["attempt_id"] != self.attempt_id
            or session["state"] != "active"
            or remote != "/content/" + source.name
            or source.name not in self._files
        ):
            raise ReconciliationRequired("Package scope mismatch")
        data = self._files[source.name]
        try:
            if source.read_bytes() != data:
                raise ValueError
            nonce = secrets.token_hex(32)
            endpoint = session["endpoint"]
            self._write(endpoint, self.destination, nonce)
            if (
                self._read(self.destination) != nonce
                or self._manifest(endpoint, self.destination) != self.manifest
            ):
                raise ValueError
        except Exception:  # noqa: BLE001 - provider exceptions may contain credentials
            raise ReconciliationRequired("Package or destination unverified") from None
        # Never hand the CLI a mutable source path from the original workspace.
        with tempfile.TemporaryDirectory(dir=source.parent) as root:
            copy = Path(root) / source.name
            atomic_write(copy, data)
            yield copy
