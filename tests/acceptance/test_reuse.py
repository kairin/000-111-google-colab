import hashlib

import pytest

from ideogram_manager.cache import Cache, visual_key
from ideogram_manager.journal import Journal
from ideogram_manager.lookahead import conditioning
from ideogram_manager.preparation import visual_plan

VISION = {
    "source": "1" * 64,
    "references": [],
    "graph": "2" * 64,
    "model": "3" * 64,
    "build": "test",
    "template": "edit",
    "parameters": {},
    "planning_seed": 3,
}
PROV = {
    "workflow_sha256": "1" * 64,
    "encoder_revision": "v1",
    "tokenizer_sha256": "2" * 64,
    "settings_sha256": "3" * 64,
    "caption_sha256": hashlib.sha256(b"hello").hexdigest(),
    "destination": "local",
    "capability_sha256": "5" * 64,
}
TENSOR = {
    "name": {
        "shape": [1],
        "dtype": "float32",
        "mask": [1],
        "metadata": {},
        "values": [0.0],
    }
}
REVIEW = {"seed": 1, "reviewer": "tester", "accepted": True, "image_sha256": "f" * 64}


@pytest.fixture
def cache(private_root):
    c = Cache(Journal(private_root / "test.sqlite"))
    record = visual_plan(
        visual_key(**VISION),
        "spark",
        "hello",
        confidence=1,
        threshold=0.8,
        conflict=False,
    )
    c.save_plan(record, "hello")
    c.save_encoding(
        "hello", PROV, candidate=TENSOR, reference=TENSOR, review=REVIEW, device="spark"
    )
    return Cache(Journal(c.journal.path))


@pytest.mark.parametrize(
    "change,vision,encoding",
    [
        ("sampling_seed", True, True),
        ("caption", True, False),
        ("source", False, True),
        ("model", False, True),
        ("encoder_revision", True, False),
    ],
)
def test_reuse(cache, change, vision, encoding):
    inputs = VISION | ({change: "a" * 64} if change in VISION else {})
    provenance = PROV | ({change: "changed"} if change in PROV else {})
    assert bool(cache.lookup("vision", visual_key(**inputs))) == vision
    data, _ = conditioning(
        cache, "changed" if change == "caption" else "hello", provenance, advance=True
    )
    assert bool(data) == encoding
    assert conditioning(cache, "hello", PROV)[0] is None


def test_damage(cache):
    with cache.journal.transaction() as db:
        db.execute("UPDATE preparation_cache SET artifact=x'00'")
    assert cache.lookup("vision", visual_key(**VISION)) is None
    assert conditioning(cache, "hello", PROV, advance=True)[0] is None
    with pytest.raises(ValueError):
        cache.save_encoding(
            "hello",
            PROV,
            candidate={"name": TENSOR["name"] | {"values": [10]}},
            reference=TENSOR,
            review=REVIEW,
            device="spark",
        )
