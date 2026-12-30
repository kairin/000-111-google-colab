"""Pinned, profile-scoped estimation independent of variant conditioning."""

from copy import deepcopy
from dataclasses import asdict
from math import isfinite

from ..dataset.evidence import registry
from ..dataset.records import check, digest, encode, sha


def pin(method):
    return digest(encode(asdict(method)))


class Candidates:
    def __init__(self, binding, methods, approved, loaders):
        check(binding)
        self.binding = binding
        self.methods = registry(methods)
        self.approved = frozenset(approved)
        self.loaders = frozenset(loaders)
        self.cache = {}
        check(all(m.role in {"depth", "box"} for m in self.methods.values()))

    def reason(self, name, region):
        method = self.methods[name]
        if "yolov9c" in name.lower().replace("-", "").replace("_", ""):
            return "held_upgrade"
        if method.exclusion:
            return method.exclusion
        if pin(method) not in self.approved:
            return "unreviewed"
        if not method.active:
            return "fixture_failed"
        if method.compatibility not in self.loaders:
            return "incompatible_loader"
        if region not in method.regions:
            return "unsupported_region"
        return ""

    def estimate(self, name, region, source, settings, run):
        method = self.methods[name]
        check(method.role == "depth" and not self.reason(name, region))
        key = digest(encode([self.binding, pin(method), sha(source), settings]))
        if key not in self.cache:
            result = run()
            check(all(result.get(k) for k in ("raw", "scale", "preview", "overlay")))
            self.cache[key] = deepcopy(result)
        return deepcopy(self.cache[key])


def original_boxes(boxes, transform, size):
    """Keep every candidate and attach holds without silently clipping geometry."""
    result = []
    for box in boxes:
        check({"class_id", "score", "mask", "overlay", "keypoints"} <= box.keys())
        check(0 <= box["score"] <= 1)
        x, y, r, b = box["xyxy"]
        x, y = transform.inverse(x, y)
        r, b = transform.inverse(r, b)
        check(all(isfinite(v) for v in (x, y, r, b)) and x < r and y < b)
        item = {
            **box,
            "xyxy": (x, y, r, b),
            "keypoints": [transform.inverse(*p) for p in box["keypoints"]],
        }
        if x < 0 or y < 0 or r > size[0] or b > size[1]:
            item["hold"] = "clipped"
        for prior in result:
            a, c, d, e = prior["xyxy"]
            if max(a, x) < min(d, r) and max(c, y) < min(e, b):
                item["hold"] = prior["hold"] = "overlap"
        result.append(item)
    check(result)
    return result
