"""Run-scoped preparation queue. Unknown in-flight work requires inspection."""

import json
import time

from .cache import encoding_key
from .profiles import digest


def conditioning(cache, caption, provenance, *, advance=False):
    if advance is not True:
        return None, "advance disabled; encode in graph"
    try:
        key = encoding_key(caption, provenance)
    except (ValueError, AttributeError, TypeError):
        return None, "incompatible provenance; encode in graph"
    data = cache.lookup("encoding", key, provenance=provenance)
    return (
        (data, "verified reuse")
        if data
        else (None, "missing or incompatible; encode in graph")
    )


class Lookahead:
    def __init__(self, journal, run, items, *, limit=3, overlap=True, clock=time.time):
        items = list(items)
        if (
            not items
            or not run
            or not all(isinstance(i, str) and i.strip() for i in items)
            or len(set(items)) != len(items)
            or type(limit) is not int
            or not 1 <= limit <= 8
            or type(overlap) is not bool
        ):
            raise ValueError("invalid lookahead request")
        self.journal, self.run, self.limit, self.overlap, self.clock = (
            journal,
            run,
            limit,
            overlap,
            clock,
        )
        identity = digest([items, limit, overlap])
        with journal.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS lookahead(
                run TEXT,item TEXT,identity TEXT,state TEXT,reason TEXT,caption TEXT,
                started REAL,prepared REAL,sampling REAL,finished REAL,details TEXT,
                PRIMARY KEY(run,item))""")
            rows = self._rows(db)
            if rows:
                if [r["item"] for r in rows] != items or any(
                    r["identity"] != identity for r in rows
                ):
                    raise ValueError("queue mismatch")
            else:
                db.executemany(
                    "INSERT INTO lookahead(run,item,identity,state,reason) VALUES(?,?,?,'queued',?)",
                    [
                        (
                            run,
                            item,
                            identity,
                            "" if overlap else "serial: insufficient shared capacity",
                        )
                        for item in items
                    ],
                )

    def _rows(self, db):
        return [
            dict(row)
            for row in db.execute(
                "SELECT * FROM lookahead WHERE run=? ORDER BY rowid", (self.run,)
            )
        ]

    def status(self):
        with self.journal.transaction(write=False) as db:
            return self._rows(db)

    def reserve(self):
        with self.journal.transaction() as db:
            rows = self._rows(db)
            active = sum(r["state"] in ("preparing", "ready") for r in rows)
            if active >= self.limit or (
                not self.overlap
                and (active or any(r["state"] == "sampling" for r in rows))
            ):
                return None
            for row in rows:
                if row["state"] in ("queued", "corrected"):
                    db.execute(
                        "UPDATE lookahead SET state='preparing',started=? WHERE run=? AND item=?",
                        (self.clock(), self.run, row["item"]),
                    )
                    return row["item"], row["caption"]
        return None

    def _set(self, item, old, new, **fields):
        with self.journal.transaction() as db:
            columns = ",".join(k + "=?" for k in fields)
            if (
                db.execute(
                    f"UPDATE lookahead SET state=?,{columns} WHERE run=? AND item=? AND state=?",
                    (new, *fields.values(), self.run, item, old),
                ).rowcount
                != 1
            ):
                raise ValueError("invalid preparation transition")

    def prepared(self, item, caption, record, observations):
        import hashlib

        if (
            record.kind != "vision"
            or record.artifact_sha256 != hashlib.sha256(caption.encode()).hexdigest()
        ):
            raise ValueError("plan mismatch")
        self._set(
            item,
            "preparing",
            "held" if record.reason else "ready",
            caption=caption,
            reason=record.reason,
            prepared=self.clock(),
            details=json.dumps({"record": vars(record), "devices": observations}),
        )

    def review(self, item, *, reviewer, correction=None):
        if not reviewer.strip() or (correction is not None and not correction.strip()):
            raise ValueError("review required")
        self._set(
            item,
            "held",
            "cancelled" if correction is None else "corrected",
            caption=correction,
            reason="reviewed by " + reviewer,
        )

    def consume(self):
        with self.journal.transaction() as db:
            rows = self._rows(db)
            if any(r["state"] == "sampling" for r in rows):
                return None
            for row in rows:
                if row["state"] == "ready":
                    db.execute(
                        "UPDATE lookahead SET state='sampling',sampling=? WHERE run=? AND item=?",
                        (self.clock(), self.run, row["item"]),
                    )
                    return row
        return None

    def finish(self, item, reason):
        self._set(
            item,
            "sampling",
            "done",
            finished=self.clock(),
            reason=reason
            if self.overlap
            else "serial: insufficient shared capacity; " + reason,
        )

    def reconcile(self):
        """Call only after confirming the previous worker has exited."""
        with self.journal.transaction() as db:
            db.execute(
                """UPDATE lookahead SET state='held', reason='inspect interrupted '||state
                WHERE run=? AND state IN ('preparing','sampling')""",
                (self.run,),
            )
