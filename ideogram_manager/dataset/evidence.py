"""Single-writer attempt ledger with immutable intents and verified readback."""

import json
import sqlite3
from dataclasses import asdict
from io import BytesIO
from pathlib import Path

from PIL import Image

from ..storage import atomic_write, private_root, safe_child
from .intake import immutable
from .records import check, digest, encode, identifier, sha


def registry(methods):
    result = {}
    for method in methods:
        check(method.method_id not in result)
        result[method.method_id] = method
    return result


def validate(name, data):
    check(type(data) is bytes and data)
    if name.endswith(".json"):
        json.loads(data)
    elif name.endswith(".txt"):
        data.decode("utf8")
    elif not name.endswith(".bin"):
        try:
            with Image.open(BytesIO(data)) as im:
                im.load()
                check(
                    im.format
                    == {".png": "PNG", ".jpg": "JPEG", ".webp": "WEBP"}[
                        Path(name).suffix
                    ]
                )
        except OSError:
            raise ValueError("invalid image") from None


class Ledger:
    def __init__(
        self,
        root,
        store,
        binding,
        source_id,
        source_hash,
        plan,
        attempt,
        expected,
        methods,
    ):
        check(binding and binding == store.binding and expected)
        root = private_root(root)
        immutable(safe_child(root, "dataset-binding.json"), encode(binding))
        self.store = store
        self.binding = binding
        self.source = sha(source_hash)
        self.prefix = f"results/{identifier(source_id)}-{self.source}/runs/{sha(plan)}/{identifier(attempt)}/"
        self.methods = registry(methods)
        self.expected = {}
        for name, parents in expected.items():
            safe_child(root, name)
            check(
                name.split("/")[0]
                not in {
                    "manifest.json",
                    "receipt.json",
                    "quarantine",
                    "journal.db",
                    "intent.json",
                }
            )
            check(
                Path(name).suffix in {".png", ".jpg", ".webp", ".txt", ".json", ".bin"}
            )
            check(set(parents) <= expected.keys() and name not in parents)
            self.expected[name] = tuple(parents)
        remaining = set(expected)
        while remaining:
            ready = {
                name for name in remaining if remaining.isdisjoint(self.expected[name])
            }
            check(ready)
            remaining -= ready
        self.root = private_root(safe_child(root, self.prefix.rstrip("/")))
        self.intent = encode(
            {
                "attempt": self.prefix,
                "binding": binding,
                "expected": self.expected,
                "methods": [asdict(m) for m in self.methods.values()],
            }
        )
        immutable(safe_child(self.root, "intent.json"), self.intent)
        self.db = sqlite3.connect(safe_child(self.root, "journal.db"))
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS files(name TEXT PRIMARY KEY,record BLOB, verified INTEGER)"
        )

    def _read(self, name):
        check(self.binding == self.store.binding)
        try:
            return self.store.read(self.prefix + name)
        except (KeyError, FileNotFoundError):
            return None

    def _publish(self, name, data, repair=False):
        old = self._read(name)
        if old == data:
            return
        if old is not None:
            check(repair)
            atomic_write(safe_child(self.root, "quarantine/" + digest(old)), old)
        self.store.put(self.prefix + name, data)
        check(self._read(name) == data)

    def _records(self):
        return {
            name: json.loads(record)
            for name, record in self.db.execute(
                "SELECT name,record FROM files WHERE verified=1"
            )
        }

    def pending(self):
        rows = self._records()
        missing = self.expected.keys() - rows.keys()
        for name, record in rows.items():
            data = self._read(name)
            if data is None or digest(data) != record["sha256"]:
                missing.add(name)
            else:
                validate(name, data)
        while affected := {
            key
            for key, parents in self.expected.items()
            if key not in missing and missing.intersection(parents)
        }:
            missing.update(affected)
        return sorted(missing)

    def close(self, name, data, meta):
        check(name in self.expected and self.store.binding == self.binding)
        required = {
            "stage",
            "method",
            "region",
            "purpose",
            "prompt",
            "seed",
            "sampler",
            "conditioning",
            "model_revision",
            "node_revision",
            "transforms",
            "thresholds",
            "timing",
        }
        check(
            required <= meta.keys()
            and all(meta[k] is not None and meta[k] != "" for k in required)
        )
        method = self.methods.get(meta["method"])
        check(method and method.active and meta["region"] in method.regions)
        check(not set(self.pending()).intersection(self.expected[name]))
        try:
            validate(name, data)
        except ValueError:
            if isinstance(data, bytes):
                atomic_write(safe_child(self.root, "quarantine/" + digest(data)), data)
            raise
        rows = self._records()
        record = encode(
            {
                "meta": meta,
                "source": self.source,
                "parents": {n: rows[n]["sha256"] for n in self.expected[name]},
                "size": len(data),
                "sha256": digest(data),
                "type": Path(name).suffix,
            }
        )
        if name not in rows:
            check(self._read(name) in (None, data))
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO files VALUES(?,?,0)", (name, record))
            check(
                self.db.execute(
                    "SELECT record FROM files WHERE name=?", (name,)
                ).fetchone()[0]
                == record
            )
        self._publish(name, data, repair=name in rows)
        validate(name, self._read(name))
        with self.db:
            self.db.execute("UPDATE files SET verified=1 WHERE name=?", (name,))

    def seal(self):
        check(self.store.binding == self.binding and not self.pending())
        manifest = encode({"plan": json.loads(self.intent), "files": self._records()})
        self._publish("manifest.json", manifest)
        receipt = encode({"attempt": self.prefix, "manifest": digest(manifest)})
        self._publish("receipt.json", receipt)
        return digest(receipt)
