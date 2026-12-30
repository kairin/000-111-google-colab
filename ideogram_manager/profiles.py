"""Immutable run requests and plan identity. Registration and grants are separate checks."""

import hashlib
import json
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator

Alias = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
Fingerprint = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Mode(StrEnum):
    VALIDATE = "validate"
    DRY_RUN = "dry_run"
    PREPARE = "prepare"
    EXECUTE = "execute"
    RESUME = "resume"


class RunProfile(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    profile: Literal["local", "colab", "home"]
    workflow: Alias
    input_set: Alias
    devices: tuple[Alias, ...] = Field(min_length=1)
    seed: int = Field(ge=0)
    variants: int = Field(ge=1)
    lookahead: int = Field(default=3, ge=1, le=8)
    keep_alive: bool = False

    @field_validator("devices", mode="before")
    @classmethod
    def from_json_array(cls, value):
        return tuple(value) if isinstance(value, list) else value

    @field_validator("devices")
    @classmethod
    def unique_devices(cls, value):
        if len(value) != len(set(value)):
            raise ValueError("duplicate device")
        return value


def bind_private_identity(profile: RunProfile, *, profile_id: str, destination_id: str) -> dict:
    """Return a run-safe profile identity without putting account data in the profile."""
    from .privacy import PrivacyProfile

    binding = PrivacyProfile(
        profile_id=profile_id,
        destination_id=destination_id,
        rclone_remote_alias="local",
        config_revision=0,
    )
    return {
        "profile": profile.model_dump(mode="json"),
        "profile_id": binding.profile_id,
        "destination_id": binding.destination_id,
    }


def _validate_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("plan keys must be strings")
            _validate_keys(item)
    elif isinstance(value, (tuple, list)):
        for item in value:
            _validate_keys(item)


def _canonical(value: dict) -> str:
    _validate_keys(value)
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest(value: dict) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


_TRANSITIONS = {
    "draft": {"validated"},
    "validated": {"preparing", "rehearsed"},
    "rehearsed": {"validated", "preparing"},
    "preparing": {"ready"},
    "ready": {"authorized", "preparing"},
    "authorized": {"running", "reconciling"},
    "running": {"reconciling"},
    "reconciling": {"finished", "preparing", "ready"},
    "interrupted": {"reconciling"},
    "hold": {"reconciling", "validated"},
    "failed": {"reconciling", "validated"},
    "cancelled": set(),
    "finished": set(),
}


def transition(current: str, target: str) -> str:
    """Validate ordering only. The worker checks evidence and authorization separately."""
    if current not in _TRANSITIONS or current in {"cancelled", "finished"}:
        raise ValueError("invalid run transition")
    if (
        target in _TRANSITIONS[current] | {"hold", "failed", "cancelled", "interrupted"}
        and current != target
    ):
        return target
    raise ValueError("invalid run transition")


class RunSnapshot(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    run_id: Alias
    revision: int = Field(ge=0)
    profile_revision: int = Field(ge=0)
    mode: Mode
    profile: RunProfile
    notebook_hash: Fingerprint
    graph_hash: Fingerprint
    budget_seconds: int = Field(gt=0)
    deadline: int = Field(gt=0)
    state: str
    settings_json: str

    @field_validator("state")
    @classmethod
    def known_state(cls, value):
        if value not in _TRANSITIONS:
            raise ValueError("unknown run state")
        return value

    @field_validator("settings_json")
    @classmethod
    def canonical_settings(cls, value):
        data = json.loads(value)
        if not isinstance(data, dict) or _canonical(data) != value:
            raise ValueError("expected canonical plan settings")
        return value

    @classmethod
    def capture(cls, *, settings: dict, **fields) -> Self:
        """Freeze resolved identities, selections and follow-up rules, excluding grants and paths."""
        return cls(settings_json=_canonical(settings), **fields)

    @property
    def plan_digest(self) -> str:
        return digest(
            {
                "profile": self.profile.model_dump(mode="json"),
                "notebook": self.notebook_hash,
                "graph": self.graph_hash,
                "settings": json.loads(self.settings_json),
                "budget_seconds": self.budget_seconds,
            }
        )


def private_binding(root):
    """Read the host-only binding. Absence is valid only for offline operations."""
    import os
    import stat

    from .privacy import PrivacyProfile
    from .storage import private_root

    path = private_root(root) / "privacy-profile.json"

    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError
        return dict(items)

    try:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                    or info.st_uid != os.getuid() or info.st_size > 16384):
                raise ValueError
            data = json.loads(stream.read(), object_pairs_hook=unique)
        if set(data) != {"binding", "drive_root"}:
            raise ValueError
        binding = PrivacyProfile.model_validate(data["binding"])
        remote = data["drive_root"]
        from .adapters.rclone import relative
        alias, _, folder = remote.partition(":")
        relative(folder)
        if alias != binding.rclone_remote_alias:
            raise ValueError
        return binding, remote
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        raise PermissionError("profile unavailable") from None


def require_binding(root, expected, *, destination=None):
    from .privacy import PrivacyProfile

    current = private_binding(root)
    try:
        binding = PrivacyProfile.model_validate(expected)
    except ValueError:
        raise PermissionError("profile unavailable") from None
    if not current or current[0] != binding or (
        destination is not None and destination != current[1]
    ):
        raise PermissionError("profile unavailable")
    return binding


def pin_workspace(db, root, identity):
    """Prevent a changed or removed host profile inheriting existing evidence."""
    if private_binding(root) != identity:
        raise PermissionError("profile unavailable")
    fingerprint = digest([identity[0].model_dump(), identity[1]]) if identity else "offline"
    db.execute("CREATE TABLE IF NOT EXISTS workspace_identity (id INTEGER PRIMARY KEY, fingerprint TEXT)")
    db.execute("INSERT OR IGNORE INTO workspace_identity VALUES(1,?)", (fingerprint,))
    if db.execute("SELECT fingerprint FROM workspace_identity WHERE id=1").fetchone()[0] != fingerprint:
        raise PermissionError("profile unavailable")
