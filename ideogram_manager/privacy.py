"""Typed privacy boundaries shared by publication and remote-run checks."""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Opaque = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
Category = Literal[
    "archive_depth_limit", "archive_expansion_limit", "archive_member_limit",
    "git_inspection_failed", "image_metadata_member", "invalid_notebook",
    "invalid_notebook_attachment", "invalid_notebook_encoding", "oversized_archive_member",
    "oversized_notebook_attachment", "oversized_text", "unknown_archive_member",
    "unknown_notebook_encoding", "unreadable_image", "unsupported_git_entry",
    "unsupported_type", "embedded_image", "notebook_image_attachment",
    "credential", "account", "private_path", "private_url", "drive_identifier",
    "session_link", "image_metadata", "unknown_type", "unsafe_archive_member",
    "unreadable_file", "unreadable_archive", "symlink", "outside_scope",
]


class PrivacyProfile(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    profile_id: str = Opaque
    destination_id: str = Opaque
    rclone_remote_alias: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    config_revision: int = Field(ge=0)

    def binding_key(self) -> str:
        return f"{self.profile_id}:{self.destination_id}:{self.config_revision}"


class PublicationFinding(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    relative_path: str = Field(min_length=1, max_length=1024)
    category: Category
    severity: Literal["block", "hold"]
    redacted_locator: str = Field(min_length=1, max_length=128)

    @field_validator("relative_path")
    @classmethod
    def relative_only(cls, value: str) -> str:
        if value.startswith(("/", "\\")) or ".." in value.split("/"):
            raise ValueError("finding path must be relative")
        return value


class PublicationScan(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    scan_id: str = Opaque
    scope_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    scanner_revision: str = Field(min_length=1, max_length=64)
    status: Literal["passed", "blocked", "held"]
    findings: tuple[PublicationFinding, ...] = ()

    @field_validator("findings", mode="before")
    @classmethod
    def tuple_findings(cls, value):
        return tuple(value)


class RemotePackage(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    manifest_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    artifact_ids: tuple[str, ...]
    profile_binding: str = Opaque
    credential_transfer: Literal[False] = False

    @field_validator("artifact_ids", mode="before")
    @classmethod
    def tuple_artifacts(cls, value):
        if (not isinstance(value, (list, tuple)) or not value
                or any(not isinstance(item, str) or item not in REMOTE_ARTIFACTS for item in value)
                or len(set(value)) != len(value)):
            raise ValueError("invalid approved artifact IDs")
        return tuple(value)


class ObserverGrant(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    run_id: str = Opaque
    token_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    scope: Literal["counts", "redacted_status", "redacted_previews"]
    expires_at: int = Field(gt=0)
    write_access: Literal[False] = False


class ProfileBoundRun(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    run_id: str = Opaque
    profile_id: str = Opaque
    plan_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    destination_id: str = Opaque
    grant_id: str | None = Field(default=None, min_length=16, max_length=128)
    session_id: str | None = Field(default=None, min_length=16, max_length=128)


def publication_scan_from_result(result: dict, *, scan_id: str) -> PublicationScan:
    """Convert scanner output into a typed, immutable private record."""
    return PublicationScan(scan_id=scan_id, **result)


def token_digest(token: str) -> str:
    if not isinstance(token, str) or not token:
        raise ValueError("token required")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def safe_json(payload: object) -> str:
    """Serialize a public-safe payload after defense-in-depth redaction."""
    from .storage import safe_diagnostic

    return safe_diagnostic(payload)


# RemotePackage in data-model.md. Only reviewed control files cross the CLI.
# Models, images and outputs stay on the independently verified Drive channel.
REMOTE_ARTIFACTS = frozenset({"runner.py", "workflow.json", "parameters.json"})


def inspect_remote_artifact(name: str, content: bytes) -> None:
    """Reject credential-shaped configuration even if the digest was approved."""
    import re

    if name not in REMOTE_ARTIFACTS or type(content) is not bytes or not content:
        raise ValueError("unapproved package member")
    try:
        text = content.decode("utf-8")
        if name.endswith(".json"):
            def checked_object(pairs):
                result = {}
                for key, value in pairs:
                    normalized = re.sub("[^a-z0-9]", "", key.casefold())
                    if key in result or re.search(
                        "account|cookie|privatekey|secret|password|credential|apikey|"
                        "accesskey|authorization|token|email|oauth|rclone|profile",
                        normalized,
                    ):
                        raise ValueError
                    result[key] = value
                return result

            data = json.loads(text, object_pairs_hook=checked_object)
            if not isinstance(data, dict):
                raise ValueError
            text += "\n" + json.dumps(data, ensure_ascii=False)
    except (ValueError, RecursionError):
        raise ValueError("invalid package content") from None
    forbidden = (
        r"BEGIN[ A-Z0-9_-]*PRIVATE KEY|account[_-]?name|session[_-]?cookie|private[_-]?key|"
        r"rclone|oauth|(?:access|refresh|hf|auth|id)[_-]?token|client[_-]?secret|"
        r"api[_-]?key|password|authorization|bearer\s|credentials?|\.colab|"
        r"\b(?:account|profile|token|secret|cookie|email|drive_id|fileId)\b|"
        r"\b(?:hf_|ghp_|sk-|ya29\.)[\w.-]+|@|/(?:home|Users|mnt|media|run/user|root|tmp)/|"
        r"[a-z]:[\\/]|https?://|\x00"
    )
    if re.search(forbidden, text.replace("\\/", "/"), re.IGNORECASE):
        raise ValueError("private package content")
