from dataclasses import replace

import pytest

from ideogram_manager.dataset.records import Method, Transform
from ideogram_manager.evaluation.methods import Candidates, original_boxes, pin

pytestmark = pytest.mark.offline


def methods():
    return [
        Method(
            k,
            "depth" if k.startswith("d") else "box",
            "v1",
            "reviewed",
            "a" * 64,
            "v1",
            ("face",),
            "cpu",
            True,
        )
        for k in ("d1", "d2", "b1", "b2", "b3")
    ]


def approved(rows):
    return Candidates("profile", rows, {pin(m) for m in rows}, {"cpu"})


def test_eligibility():
    rows = methods()
    rows.extend(
        [
            replace(rows[0], method_id="YOLOv9c"),
            replace(rows[0], method_id="other", fixture_passed=False),
            replace(rows[0], method_id="d3", exclusion="pending"),
        ]
    )
    c = approved(rows)
    assert [c.reason(m.method_id, "face") for m in rows[-3:]] == [
        "held_upgrade",
        "fixture_failed",
        "pending",
    ]
    assert c.reason("d1", "body") == "unsupported_region"
    assert Candidates("p", rows, set(), set()).reason("d1", "face") == "unreviewed"
    calls = []

    def run():
        calls.append(1)
        return {
            "raw": b"depth",
            "scale": "relative",
            "preview": b"preview",
            "overlay": b"edges",
        }

    for _ in range(2):
        c.estimate("d1", "face", "b" * 64, {}, run)
    with pytest.raises(ValueError):
        c.estimate("d3", "face", "b" * 64, {}, run)
    assert len(calls) == 1
    boxes = original_boxes(
        [
            {
                "xyxy": (1, 2, 4, 6),
                "score": 0.8,
                "class_id": 1,
                "keypoints": [(1, 2)],
                "mask": "m",
                "overlay": "o",
            }
        ],
        Transform(1, 2, 1, 0, 0),
        (10, 12),
    )
    assert boxes[0]["xyxy"] == (2, 4, 5, 8)


def test_matrix(private_root):
    from ideogram_manager.evaluation.matrix import Matrix

    rows = methods()
    baseline = {
        "source": "a" * 64,
        "reference": "b" * 64,
        "seed": 1,
        "caption": "fixed",
        "sampler": "demo",
        "resolution": [8, 8],
    }

    def start():
        return Matrix(private_root, approved(rows), baseline, ["face"], {}, 2)

    matrix = start()
    assert len(matrix.rows) == 9 and matrix.estimate == 18 and not matrix.complete
    assert sum(r["depth"] is None for r in matrix.rows.values()) == 3
    first = matrix.claim(4, 4)
    assert len(first) == 2
    restarted = start()
    assert not restarted.claim(1, 4)
    assert set(restarted.unresolved) == set(first)
    with pytest.raises(ValueError):
        restarted.finish(first[0], "f" * 64, lambda *_: False)
    for key in first:
        restarted.finish(key, "f" * 64, lambda *_: True)
    for key in restarted.claim(10, 18):
        restarted.finish(key, "f" * 64, lambda *_: True)
    assert start().complete
    rows[0] = replace(rows[0], version="v2")
    changed = start()
    assert changed.estimate == 6
    other = approved(rows)
    other.binding = "foreign"
    with pytest.raises(ValueError):
        Matrix(private_root, other, baseline, ["face"], {}, 2)
    rows.append(replace(rows[0], method_id="held", exclusion="pending"))
    blocked = Matrix(
        private_root,
        approved(rows),
        baseline,
        ["face"],
        {("d1", "b1", "face"): "unsupported"},
        2,
    )
    assert len(blocked.rows) == 12 and not blocked.complete
    assert sum(bool(v["reason"]) for v in blocked.rows.values()) == 4


def test_judge():
    from PIL import Image

    from ideogram_manager.dataset.review import CRITERIA, Decision
    from ideogram_manager.evaluation.verdicts import judge, measure

    original = Image.new("RGB", (4, 4))
    result = original.copy()
    mask = Image.new("L", (4, 4))
    mask.putpixel((1, 1), 255)
    metrics = measure(original, result, mask, mask, (1, 1, 2, 2))
    hashes = ("a" * 64, "b" * 64, "c" * 64)
    rows = [Decision("p", "judge", "v1", hashes, c, "Yes", "ok") for c in CRITERIA]
    scope = {"binding": "p", "reviewers": {"judge"}, "rubric": "v1", "hashes": hashes}
    calibration = {
        "method": "m",
        "region": "face",
        "version": "v1",
        "min_coverage": 1,
        "max_spill": 0,
        "max_change": 0,
    }

    def decide():
        return judge("m", "face", metrics, calibration, rows, scope)

    assert decide()["accepted"]
    original_identity = rows[2]
    rows[2] = replace(rows[2], outcome="Unsure")
    verdict = decide()
    assert (
        verdict["placement"] == "Yes"
        and verdict["identity"] == "Unsure"
        and not verdict["accepted"]
    )
    rows[2] = original_identity
    result.putpixel((0, 0), (255, 0, 0))
    metrics = measure(original, result, mask, mask, (1, 1, 2, 2))
    assert not decide()["accepted"]
    calibration["region"] = "hand"
    assert decide()["hold"] == "missing_calibration"
    calibration["region"] = "face"
    rows[0] = replace(rows[0], rubric="stale")
    with pytest.raises(ValueError):
        decide()


def test_ledger_bridge(private_root):
    from io import BytesIO

    from PIL import Image

    from ideogram_manager.dataset.evidence import Ledger
    from ideogram_manager.evaluation.matrix import STAGES, preserve

    class Store:
        binding = "p"

        def __init__(self):
            self.data = {}

        def put(self, key, data):
            self.data[key] = data

        def read(self, key):
            return self.data[key]

    store = Store()
    stream = BytesIO()
    Image.new("RGB", (4, 4)).save(stream, "PNG")
    files = {
        s + ".png": (
            stream.getvalue(),
            {
                "stage": s,
                "method": "b1",
                "region": "face",
                "purpose": "demo",
                "prompt": "fixture",
                "seed": 2,
                "sampler": "a",
                "conditioning": "none",
                "model_revision": "1",
                "node_revision": "1",
                "thresholds": {"v": 1},
                "transforms": {"scale": 1},
                "timing": 1,
            },
        )
        for s in STAGES
    }
    ledger = Ledger(
        private_root,
        store,
        "p",
        "source",
        "a" * 64,
        "b" * 64,
        "attempt",
        {k: () for k in files},
        methods(),
    )
    with pytest.raises(ValueError):
        preserve(ledger, {})
    assert not store.data
    receipt = preserve(ledger, files)
    assert ledger.seal() == receipt
    assert list(store.data)[-1].endswith("receipt.json")
