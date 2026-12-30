from dataclasses import replace

import pytest
from PIL import Image

from ideogram_manager.dataset.intake import freeze
from ideogram_manager.dataset.records import Source, Transform, digest

pytestmark = pytest.mark.offline


def test_intake(private_root):
    inbox = private_root / "inbox"
    inbox.mkdir()
    raw = inbox / "a.png"
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (2, 3)).save(raw, exif=exif)
    content = raw.read_bytes()
    (inbox / "link.png").symlink_to(raw)
    (inbox / "sub").mkdir()
    (inbox / "sub/a.png").write_bytes(content)
    (inbox / "bad.png").write_bytes(b"bad")
    source = Source("one", "a.png", "v1", digest(content), ("process", "reference"))
    rows = [
        source,
        replace(source, source_id="two", path="sub/a.png", references=("one",)),
        replace(source, source_id="link", path="link.png"),
        replace(source, source_id="bad", path="bad.png", sha256=digest(b"bad")),
        replace(source, source_id="unstable", sha256="a" * 64),
        replace(source, source_id="missing", requires_reference=True),
    ]
    result = freeze(private_root, "p", "p", "job", rows)
    assert set(result["accepted"]) == {"one", "two"}
    assert len(result["held"]) == 4
    folder = private_root / "results" / ("one-" + source.sha256)
    assert raw.read_bytes() == content == (folder / "original/a.png").read_bytes()
    assert Image.open(folder / "working.png").size == (3, 2)
    assert (
        freeze(
            private_root, "p", "p", "job", rows + [replace(source, source_id="late")]
        )
        == result
    )
    with pytest.raises(ValueError):
        freeze(private_root, "other", "p", "job", rows)
    t = Transform(1, 2, 0.5, 10, 5)
    assert t.inverse(*t.forward(7, 9)) == (7, 9)


def test_review():
    from io import BytesIO

    from ideogram_manager.dataset.review import CRITERIA, Decision, approve, render

    out = BytesIO()
    Image.new("RGB", (3, 4)).save(out, format="PNG")
    data = out.getvalue()
    assert "<script>" not in render(
        "<script>", {"original": data, "reference": data, "output": data}
    )
    hashes = (digest(data),) * 3
    rows = [Decision("p", "judge", "v1", hashes, c, "Yes", "checked") for c in CRITERIA]
    scope = {
        "binding": "p",
        "reviewers": {"judge"},
        "rubric": "v1",
        "hashes": hashes,
        "calibrated": True,
    }
    assert approve(rows, **scope)["accepted"]
    rows[2] = replace(rows[2], outcome="Unsure")
    assert not approve(rows, **scope)["accepted"]
    for change in (
        {"hashes": ("a" * 64,) * 3},
        {"rubric": "v2"},
        {"binding": "other"},
        {"reviewers": set()},
        {"calibrated": False},
    ):
        with pytest.raises(ValueError):
            approve(rows, **(scope | change))
