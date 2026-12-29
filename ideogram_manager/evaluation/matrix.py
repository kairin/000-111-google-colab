"""Durable single-profile matrix. Claiming records work before external dispatch."""

import sqlite3
from itertools import product

from ..dataset.intake import immutable
from ..dataset.records import check, digest, encode, identifier, sha
from ..storage import private_root, safe_child
from .methods import pin

STAGES = (
    "selection",
    "mask",
    "crop",
    "reference",
    "conditioning",
    "patch",
    "blend",
    "stitched",
    "difference",
    "comparison",
)


class Matrix:
    def __init__(self, root, candidates, baseline, regions, incompatible, unit_cost):
        root = private_root(root)
        self.binding = candidates.binding
        immutable(safe_child(root, "dataset-binding.json"), encode(self.binding))
        check(type(unit_cost) is int and unit_cost > 0)
        self.unit_cost = unit_cost
        check(
            {"source", "reference", "seed", "caption", "sampler", "resolution"}
            <= baseline.keys()
        )
        sha(baseline["source"])
        sha(baseline["reference"])
        check(
            type(baseline["seed"]) is int
            and baseline["sampler"]
            and len(baseline["resolution"]) == 2
            and all(type(n) is int and n > 0 for n in baseline["resolution"])
        )
        self.baseline = digest(encode(baseline))
        self.rows = {}
        methods = candidates.methods
        depths = sorted(k for k, m in methods.items() if m.role == "depth")
        boxes = sorted(k for k, m in methods.items() if m.role == "box")
        check(depths and boxes and regions and len(regions) == len(set(regions)))
        for depth, box, region in product([None, *depths], boxes, regions):
            identifier(region)
            reason = candidates.reason(box, region) or (
                candidates.reason(depth, region) if depth else ""
            )
            mismatch = incompatible.get((depth, box, region), "")
            check(isinstance(mismatch, str))
            row = {
                "depth": depth,
                "box": box,
                "region": region,
                "reason": reason or mismatch,
                "status": "blocked"
                if reason
                else "incompatible"
                if mismatch
                else "eligible",
                "pins": [pin(methods[k]) for k in (depth, box) if k],
                "baseline": self.baseline,
                "binding": self.binding,
                "expected": STAGES,
            }
            self.rows[digest(encode(row))] = row
        self.plan = digest(encode([self.rows, unit_cost]))
        immutable(
            safe_child(root, f"matrices/{self.plan}.json"),
            encode({"baseline": baseline, "rows": self.rows, "unit_cost": unit_cost}),
        )
        self.db = sqlite3.connect(safe_child(root, "matrix.sqlite"))
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS claims (id TEXT PRIMARY KEY,plan TEXT,cost INTEGER,receipt TEXT)"
        )

    def _claims(self):
        return {
            k: r
            for k, r in self.db.execute("SELECT id,receipt FROM claims")
            if k in self.rows
        }

    @property
    def unresolved(self):
        return [key for key, value in self._claims().items() if value is None]

    @property
    def estimate(self):
        claimed = self._claims()
        return self.unit_cost * sum(
            k not in claimed and not row["reason"] for k, row in self.rows.items()
        )

    def claim(self, limit, budget):
        """Budget is the authorized total in integer units for this exact plan."""
        check(type(limit) is int and type(budget) is int and limit > 0 and budget >= 0)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            spent = self.db.execute(
                "SELECT COALESCE(sum(cost),0) FROM claims WHERE plan=?", (self.plan,)
            ).fetchone()[0]
            count = max(0, min(limit, (budget - spent) // self.unit_cost))
            existing = self._claims()
            todo = [
                k for k, r in self.rows.items() if not r["reason"] and k not in existing
            ][:count]
            self.db.executemany(
                "INSERT INTO claims VALUES(?,?,?,NULL)",
                [(k, self.plan, self.unit_cost) for k in todo],
            )
        return todo

    def finish(self, key, receipt, verify):
        check(key in self.rows and not self.rows[key]["reason"])
        check(verify(self.binding, key, sha(receipt), STAGES) is True)
        with self.db:
            check(
                self.db.execute(
                    "UPDATE claims SET receipt=? WHERE id=? AND (receipt IS NULL OR receipt=?)",
                    (receipt, key, receipt),
                ).rowcount
                == 1
            )

    @property
    def complete(self):
        claimed = self._claims()
        return all(not r["reason"] and claimed.get(k) for k, r in self.rows.items())


def preserve(ledger, artifacts):
    """Send all required stage images to the 006 immutable variant ledger."""
    check({f"{stage}.png" for stage in STAGES} <= artifacts.keys())
    check(set(artifacts) == set(ledger.expected))
    for name, (data, meta) in artifacts.items():
        ledger.close(name, data, meta)
    return ledger.seal()
