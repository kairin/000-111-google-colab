"""Profile-local preparation reuse with separate planning and encoding dependencies."""

import hashlib
import json
from dataclasses import asdict

from .compatibility import _provenance, check_evidence, compare, tensor_bytes
from .preparation import Preparation
from .profiles import digest


def visual_key(
    *, source, references, graph, model, build, template, parameters, planning_seed
):
    dependencies = locals().copy()
    if (
        any(
            not isinstance(value, str) or not value.strip()
            for value in (source, graph, model, build, template)
        )
        or not isinstance(references, list)
        or not isinstance(parameters, dict)
        or type(planning_seed) is not int
    ):
        raise ValueError("missing planning dependencies")
    return digest(dependencies)


def encoding_key(caption, provenance):
    if hashlib.sha256(caption.encode()).hexdigest() != provenance.get("caption_sha256"):
        raise ValueError("caption mismatch")
    return _provenance(provenance)


class Cache:
    def __init__(self, journal):
        self.journal = journal
        with journal.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS preparation_cache(
                kind TEXT, key TEXT, meta TEXT, artifact BLOB, checksum TEXT,
                PRIMARY KEY(kind,key))""")

    def _store(self, record, artifact, evidence):
        if (
            record.reason
            or record.artifact_sha256 != hashlib.sha256(artifact).hexdigest()
        ):
            raise ValueError("unverified preparation")
        meta = {"record": asdict(record), "evidence": evidence}
        with self.journal.transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO preparation_cache VALUES(?,?,?,?,?)",
                (record.kind, record.key, json.dumps(meta), artifact, digest(meta)),
            )
        return record

    def save_plan(self, record, caption):
        if record.kind != "vision":
            raise ValueError("expected visual plan")
        return self._store(record, caption.encode(), None)

    def save_encoding(
        self, caption, provenance, *, candidate, reference, review, device
    ):
        key = encoding_key(caption, provenance)
        evidence = compare(reference, candidate, review=review, provenance=provenance)
        return self._store(
            Preparation(
                "encoding", key, device, 1, evidence["conditioning_sha256"], ""
            ),
            tensor_bytes(candidate),
            evidence,
        )

    def lookup(self, kind, key, *, provenance=None):
        row = self.verified(kind, key, provenance=provenance)
        return row[1] if row else None

    def verified(self, kind, key, *, provenance=None):
        with self.journal.transaction(write=False) as db:
            row = db.execute(
                "SELECT * FROM preparation_cache WHERE kind=? AND key=?", (kind, key)
            ).fetchone()
        if not row:
            return None
        try:
            meta = json.loads(row["meta"])
            record = Preparation(**meta["record"])
            data = row["artifact"]
            if (
                digest(meta) != row["checksum"]
                or record.revision != 1
                or record.reason
                or record.kind != kind
                or record.key != key
                or not record.device.strip()
                or hashlib.sha256(data).hexdigest() != record.artifact_sha256
            ):
                return None
            if kind == "encoding":
                check_evidence(meta["evidence"], provenance, data)
            elif kind != "vision" or not data.decode().strip():
                return None
            return record, data
        except (
            TypeError,
            ValueError,
            AttributeError,
            KeyError,
            OverflowError,
            RecursionError,
        ):
            return None
