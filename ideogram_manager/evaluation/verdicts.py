"""Geometry never establishes identity. Keep independent reviewed verdicts."""

from PIL import ImageChops

from ..dataset.records import check
from ..dataset.review import approve


def measure(original, result, target, allowed, box):
    """Allowed mask includes the reviewed feather boundary."""
    check(original.size == result.size == target.size == allowed.size)
    x, y, r, b = box
    check(0 <= x < r <= original.width and 0 <= y < b <= original.height)
    target = target.convert("L").point(lambda x: 255 if x else 0)
    allowed = allowed.convert("L").point(lambda x: 255 if x else 0)
    total = target.histogram()[255]
    selected = allowed.histogram()[255]
    check(total and selected)
    overlap = ImageChops.darker(target, allowed).histogram()[255]
    inside = target.crop(box).histogram()[255]
    diff = ImageChops.difference(original.convert("RGB"), result.convert("RGB"))
    outside = ImageChops.invert(allowed)
    maximum = max(
        ImageChops.darker(channel, outside).getextrema()[1] for channel in diff.split()
    )
    return {
        "coverage": overlap / total,
        "box_coverage": inside / total,
        "spill": 1 - overlap / selected,
        "change": maximum / 255,
    }


def judge(method, region, metrics, calibration, decisions, scope):
    if not calibration or (
        calibration.get("method"),
        calibration.get("region"),
        calibration.get("version"),
    ) != (method, region, scope["rubric"]):
        return {"accepted": False, "hold": "missing_calibration"}
    for key in ("min_coverage", "max_spill", "max_change"):
        if key not in calibration:
            return {"accepted": False, "hold": "missing_calibration"}
        check(0 <= calibration[key] <= 1)
    for key in ("coverage", "box_coverage", "spill", "change"):
        check(0 <= metrics[key] <= 1)
    result = approve(decisions, **scope, calibrated=True)
    checks = result["decisions"]
    geometry = (
        min(metrics["coverage"], metrics["box_coverage"]) >= calibration["min_coverage"]
        and metrics["spill"] <= calibration["max_spill"]
        and metrics["change"] <= calibration["max_change"]
    )
    accepted = geometry and result["accepted"]
    return {
        **result,
        "accepted": accepted,
        "hold": "" if accepted else "quarantine",
        "placement": checks["placement"]["outcome"],
        "identity": checks["identity"]["outcome"],
        "geometry": geometry,
        "metrics": dict(metrics),
        "calibration": dict(calibration),
    }
