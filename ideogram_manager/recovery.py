"""Recover a pinned output inventory and retry delivery without a runtime."""

import hashlib
import json
import re
import time

from .adapters.rclone import relative
from .journal import ReconciliationRequired
from .staging import _matches, _put
from .storage import private_root


def _valid(path, digest):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


class Recovery:
    def __init__(self, journal, drive, *, clock=time.time):
        self.journal = journal
        self.drive = drive
        self.clock = clock
        self.root = private_root(journal.path.parent / "recovery")
        with journal.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS recovery(
                destination TEXT PRIMARY KEY, run TEXT, attempt TEXT, digest TEXT,
                size INTEGER, state TEXT, retries INTEGER DEFAULT 0, due REAL DEFAULT 0)""")

    def _fetch(self, cli, attempt, remote, digest):
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("invalid digest")
        path = self.root / digest
        if not path.exists():
            cli.download(attempt, remote, path, digest)
        if not _valid(path, digest):
            raise ValueError("invalid fallback")
        return path

    def capture(self, cli, run, attempt, digest):
        if any(not re.fullmatch("[A-Za-z0-9_-]+", value) for value in (run, attempt)):
            raise ValueError("invalid identity")
        prefix = f"Results/{run}/{attempt}/"
        remote = "/content/" + prefix
        inventory = self._fetch(cli, attempt, remote + "inventory.json", digest)
        data = json.loads(inventory.read_bytes())
        if (data["run_id"], data["attempt_id"]) != (run, attempt) or not data["files"]:
            raise ValueError("wrong inventory")
        rows = {}
        for entry in data["files"]:
            name = relative(entry["relative_path"])
            size = entry["size"]
            if (
                name in rows
                or name == "inventory.json"
                or type(size) is not int
                or size < 0
                or not re.fullmatch("[a-f0-9]{64}", entry["sha256"])
            ):
                raise ValueError("invalid inventory")
            rows[name] = entry
        rows["inventory.json"] = {"size": inventory.stat().st_size, "sha256": digest}
        with self.journal.transaction() as db:
            for name, item in rows.items():
                target = prefix + name
                db.execute(
                    "INSERT OR IGNORE INTO recovery VALUES(?,?,?,?,?,'unrecovered',0,0)",
                    (target, run, attempt, item["sha256"], item["size"]),
                )
                if (
                    db.execute(
                        "SELECT digest FROM recovery WHERE destination=?", (target,)
                    ).fetchone()[0]
                    != item["sha256"]
                ):
                    raise ValueError("inventory changed")
        for name, item in rows.items():
            try:
                verified = _matches(self.drive.inspect(prefix + name), item)
            except (OSError, ValueError):
                verified = False
            state = "verified"
            if not verified:
                try:
                    path = self._fetch(cli, attempt, remote + name, item["sha256"])
                    if path.stat().st_size != item["size"]:
                        raise ValueError("wrong size")
                    state = "pending"
                except (OSError, ValueError, ReconciliationRequired):
                    state = "unrecovered"
            with self.journal.transaction() as db:
                db.execute(
                    "UPDATE recovery SET state=? WHERE destination=?",
                    (state, prefix + name),
                )
        return self.status(run, attempt)

    def status(self, run, attempt):
        with self.journal.transaction(write=False) as db:
            rows = db.execute(
                "SELECT state,destination FROM recovery WHERE run=? AND attempt=? ORDER BY destination",
                (run, attempt),
            ).fetchall()
        return {
            key: [r[1] for r in rows if r[0] == key]
            for key in ("verified", "pending", "unrecovered")
        }

    def retry(self):
        with self.journal.transaction(write=False) as db:
            rows = db.execute(
                "SELECT * FROM recovery WHERE state='pending' AND due<=? ORDER BY destination",
                (self.clock(),),
            ).fetchall()
        for row in rows:
            target = row["destination"]
            item = {"sha256": row["digest"], "size": row["size"]}
            state = "pending"
            try:
                path = self.root / row["digest"]
                if not _valid(path, row["digest"]):
                    state = "unrecovered"
                else:
                    info = self.drive.inspect(target)
                    if info is None:
                        with path.open("rb") as source:
                            _put(self.drive, target, source, item)
                    if _matches(self.drive.inspect(target), item):
                        state = "verified"
            except (ValueError, OSError):
                pass
            with self.journal.transaction() as db:
                db.execute(
                    """UPDATE recovery SET state=?, retries=retries+1,due=?
                           WHERE destination=? AND state='pending'""",
                    (
                        state,
                        self.clock() + min(300, 2 ** min(row["retries"], 9)),
                        target,
                    ),
                )
