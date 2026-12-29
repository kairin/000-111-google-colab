"""Freeze an explicit approved input list inside one private profile root."""

import json
import os
from dataclasses import asdict
from io import BytesIO

from PIL import Image, ImageOps

from ..storage import atomic_write, private_root, safe_child
from .records import Source, check, digest, encode, identifier


def immutable(path, data):
    if not path.exists():
        atomic_write(path, data)
    check(path.read_bytes() == data)


def _load(root, row):
    path = safe_child(root / "inbox", row.path)
    check(path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and path.is_file())
    check(
        not any(
            p.lower() in {"outputs", "results", "temp", "tmp"} or p.startswith(".")
            for p in path.relative_to(root / "inbox").parts
        )
    )
    check(not row.ambiguous and "process" in row.uses)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        raw = f.read()
    check(digest(raw) == row.sha256)
    with Image.open(BytesIO(raw)) as im:
        im.load()
        working = ImageOps.exif_transpose(im).convert("RGB")
        out = BytesIO()
        working.save(out, format="PNG")
        meta = {
            "dimensions": list(im.size),
            "orientation": im.getexif().get(274, 1),
            "working_dimensions": list(working.size),
            "working_sha256": digest(out.getvalue()),
        }
    return path, raw, out.getvalue(), meta


def freeze(root, binding, authorized, request_id, rows):
    check(binding and binding == authorized)
    root = private_root(root)
    immutable(safe_child(root, "dataset-binding.json"), encode(binding))
    prefix = "snapshots/" + identifier(request_id)
    snapshot = safe_child(root, prefix + ".json")
    if snapshot.exists():
        return json.loads(snapshot.read_bytes())
    pending = safe_child(root, prefix + ".inputs")
    if not pending.exists():
        atomic_write(pending, encode([asdict(r) for r in rows]))
    sources = {}
    for data in json.loads(pending.read_bytes()):
        data["uses"] = tuple(data["uses"])
        data["references"] = tuple(data["references"])
        row = Source(**data)
        check(row.source_id not in sources)
        sources[row.source_id] = row
    accepted = {}
    held = {}
    for key, row in sources.items():
        try:
            check(not row.requires_reference or row.references)
            check(key not in row.references)
            refs = {
                r: sources[r].sha256
                for r in row.references
                if r in sources and "reference" in sources[r].uses
            }
            check(len(refs) == len(row.references))
            path, raw, working, meta = _load(root, row)
            directory = f"results/{key}-{row.sha256}/"
            immutable(safe_child(root, directory + "original/" + path.name), raw)
            check(not path.is_symlink() and path.read_bytes() == raw)
            immutable(safe_child(root, directory + "working.png"), working)
            record = {**asdict(row), **meta, "reference_hashes": refs}
            immutable(safe_child(root, directory + "source.json"), encode(record))
            accepted[key] = record
        except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
            held[key] = "invalid_source_or_pair"
    while missing := [
        key for key, row in accepted.items() if set(row["references"]) - accepted.keys()
    ]:
        for key in missing:
            held[key] = "reference_held"
            del accepted[key]
    immutable(
        snapshot,
        encode(
            {
                "binding": binding,
                "request": request_id,
                "accepted": accepted,
                "held": held,
            }
        ),
    )
    return json.loads(snapshot.read_bytes())
