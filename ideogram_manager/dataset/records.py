"""Private, immutable dataset contracts."""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Protocol


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def check(value):
    if not value:
        raise ValueError("invalid dataset evidence")


def identifier(value):
    check(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value))
    return value


def sha(value):
    check(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value))
    return value


class Store(Protocol):
    binding: str

    def put(self, key: str, data: bytes) -> None: ...
    def read(self, key: str) -> bytes: ...


@dataclass(frozen=True)
class Method:
    method_id: str
    role: str
    version: str
    license: str
    model_digest: str
    schema: str
    regions: tuple[str, ...]
    compatibility: str
    fixture_passed: bool
    exclusion: str = ""

    def __post_init__(self):
        identifier(self.method_id)
        check(isinstance(self.regions, tuple) and type(self.fixture_passed) is bool)
        if not self.exclusion:
            sha(self.model_digest)
            check(
                self.regions
                and all(
                    isinstance(v, str) and v.strip()
                    for v in (
                        self.role,
                        self.version,
                        self.license,
                        self.schema,
                        self.compatibility,
                        *self.regions,
                    )
                )
            )

    @property
    def active(self):
        return self.fixture_passed and not self.exclusion


@dataclass(frozen=True)
class Transform:
    left: int
    top: int
    scale: float
    pad_x: int
    pad_y: int

    def __post_init__(self):
        check(0 < self.scale < float("inf"))

    def forward(self, x, y):
        return (
            (x - self.left) * self.scale + self.pad_x,
            (y - self.top) * self.scale + self.pad_y,
        )

    def inverse(self, x, y):
        return (
            (x - self.pad_x) / self.scale + self.left,
            (y - self.pad_y) / self.scale + self.top,
        )


@dataclass(frozen=True)
class Source:
    source_id: str
    path: str
    revision: str
    sha256: str
    uses: tuple[str, ...]
    references: tuple[str, ...] = ()
    requires_reference: bool = False
    ambiguous: bool = False

    def __post_init__(self):
        identifier(self.source_id)
        sha(self.sha256)
        check(
            self.revision
            and isinstance(self.uses, tuple)
            and isinstance(self.references, tuple)
        )
        for ref in self.references:
            identifier(ref)
