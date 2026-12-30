"""Immutable preparation records. Review never overwrites the original plan."""

import hashlib
import math
from dataclasses import dataclass, replace
from typing import Literal

from .profiles import digest


@dataclass(frozen=True)
class Preparation:
    kind: Literal["vision", "encoding"]
    key: str
    device: str
    confidence: float
    artifact_sha256: str
    reason: str
    revision: int = 1
    previous: str | None = None
    reviewer: str | None = None

    @property
    def record_id(self):
        return digest(vars(self))

    def correct(self, caption, reviewer):
        if (
            self.kind != "vision"
            or not self.reason
            or not reviewer.strip()
            or not caption.strip()
        ):
            raise ValueError("review requires a held plan and a correction")
        return replace(
            self,
            reason="",
            previous=self.record_id,
            reviewer=reviewer,
            artifact_sha256=hashlib.sha256(caption.encode()).hexdigest(),
        )


def visual_plan(key, device, caption, *, confidence, threshold, conflict):
    if (
        not caption.strip()
        or not device.strip()
        or type(conflict) is not bool
        or any(
            type(x) not in (float, int) or not math.isfinite(x) or not 0 <= x <= 1
            for x in (confidence, threshold)
        )
    ):
        raise ValueError("invalid planning evidence")
    reason = (
        "conflicting plans"
        if conflict
        else "low confidence"
        if confidence < threshold
        else ""
    )
    return Preparation(
        "vision",
        key,
        device,
        confidence,
        hashlib.sha256(caption.encode()).hexdigest(),
        reason,
    )
