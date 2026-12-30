from io import BytesIO

import pytest
from PIL import Image

from ideogram_manager.dataset.evidence import Ledger, registry
from ideogram_manager.dataset.records import Method, digest

pytestmark = pytest.mark.offline


class Store:
    binding = "p"

    def __init__(self):
        self.data = {}

    def put(self, key, data):
        self.data[key] = data

    def read(self, key):
        return self.data[key]


def test_recovery(private_root):
    store = Store()
    source = digest(b"source")
    method = Method("sam", "mask", "1", "ok", "b" * 64, "v1", ("hand",), "cpu", True)
    assert registry([method])["sam"].active
    out = BytesIO()
    Image.new("RGB", (3, 4)).save(out, format="PNG")
    raw = out.getvalue()
    meta = {
        "stage": "mask",
        "method": "sam",
        "region": "hand",
        "purpose": "cut",
        "seed": 2,
        "prompt": "example",
        "sampler": "demo",
        "conditioning": "x",
        "model_revision": "m",
        "node_revision": "n",
        "thresholds": {"min": 1},
        "transforms": {"scale": 1},
        "timing": 1,
    }

    def start():
        return Ledger(
            private_root,
            store,
            "p",
            "one",
            source,
            "a" * 64,
            "attempt",
            {"mask.png": (), "crop.png": ("mask.png",)},
            [method],
        )

    ledger = start()
    with pytest.raises(ValueError):
        ledger.close("mask.png", b"invalid", meta)
    with pytest.raises(ValueError):
        ledger.close("mask.png", raw, {})
    ledger.close("mask.png", raw, meta)
    ledger.close("mask.png", raw, meta)
    assert start().pending() == ["crop.png"]
    with pytest.raises(ValueError):
        ledger.seal()
    assert not any(k.endswith("receipt.json") for k in store.data)
    ledger.close("crop.png", raw, meta)
    store.data[ledger.prefix + "mask.png"] = b"broken"
    assert start().pending() == ["crop.png", "mask.png"]
    ledger.close("mask.png", raw, meta)
    assert ledger.pending() == []
    original = store.put

    def interrupted(key, data):
        if key.endswith("receipt.json"):
            raise OSError("interrupted")
        original(key, data)

    store.put = interrupted
    with pytest.raises(OSError):
        ledger.seal()
    assert not any(k.endswith("receipt.json") for k in store.data)
    store.put = original
    assert ledger.seal() == start().seal()
    with pytest.raises(ValueError):
        ledger.close("mask.png", raw, {**meta, "seed": 8})
    store.binding = "other"
    with pytest.raises(ValueError):
        ledger.seal()


def test_export():
    from ideogram_manager.dataset.export import build_export
    from ideogram_manager.dataset.review import CRITERIA, Decision

    files = {digest(bytes([i])): bytes([i]) for i in range(9)}
    keys = list(files)
    grants = {
        h: {
            "binding": "p",
            "training": True,
            "withdrawn": False,
            "revision": "r1",
            "expires": 20,
            "subject": "s" + str(i),
        }
        for i, h in enumerate(keys)
    }

    def row(i, subjects):
        hashes = tuple(keys[i : i + 3])
        decisions = [
            Decision("p", "judge", "v", hashes, c, "Yes", "ok") for c in CRITERIA
        ]
        return {
            "binding": "p",
            "id": "r" + str(i),
            "subjects": subjects,
            "ancestors": ["a" + str(i)],
            "hashes": hashes,
            "decisions": decisions,
            "split": "train",
            "receipt": "f" * 64,
        }

    rows = [row(0, ["one"]), row(3, ["two"]), row(6, ["one", "two"])]
    opts = {
        "binding": "p",
        "version": 1,
        "permissions": grants,
        "read": lambda b, h: files[h],
        "verify_receipt": lambda b, k, r, h: r == "f" * 64 and h[-1] in files,
        "now": 10,
        "reviewers": {"judge"},
        "rubric": "v",
        "calibrated": True,
    }
    with pytest.raises(ValueError):
        build_export(rows, **(opts | {"verify_receipt": lambda *_: False}))
    prior = build_export(rows, **opts)
    rows[1]["split"] = "test"
    with pytest.raises(ValueError):
        build_export(rows, **opts)
    with pytest.raises(ValueError):
        build_export(rows[1:2], **(opts | {"prior": prior, "version": 2}))
    rows[1]["split"] = "train"
    with pytest.raises(ValueError):
        build_export(rows, **(opts | {"now": 20}))
    grants[keys[1]]["withdrawn"] = True
    with pytest.raises(ValueError):
        build_export(rows, **opts)
