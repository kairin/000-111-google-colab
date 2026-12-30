"""Private manager routes for bounded home preparation and operator review."""

import json

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .profiles import digest


class Review(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    run: str
    item: str
    snapshot: str
    correction: str | None = Field(default=None, max_length=8192)


def register_devices(app, journal):
    @app.get("/v1/devices")
    def devices():
        with journal.transaction(write=False) as db:
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lookahead'"
            ).fetchone():
                return []
            result = []
            for row in db.execute("SELECT * FROM lookahead ORDER BY rowid"):
                details = json.loads(row["details"] or "{}")
                result.append(
                    {
                        "run": row["run"],
                        "item": row["item"],
                        "state": row["state"],
                        "reason": row["reason"],
                        "caption": row["caption"] if row["state"] == "held" else None,
                        "confidence": details.get("record", {}).get("confidence"),
                        "devices": {
                            role: {
                                "device": obs["device_id"],
                                "available_bytes": obs["available_bytes"],
                            }
                            for role, obs in details.get("devices", {}).items()
                        },
                        "snapshot": digest(dict(row)),
                    }
                )
            return result

    @app.post("/v1/devices/review")
    def review(body: Review):
        with journal.transaction() as db:
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lookahead'"
            ).fetchone():
                raise HTTPException(409)
            row = db.execute(
                "SELECT * FROM lookahead WHERE run=? AND item=? AND state='held'",
                (body.run, body.item),
            ).fetchone()
            if (
                not row
                or body.snapshot != digest(dict(row))
                or row["reason"] not in {"low confidence", "conflicting plans"}
            ):
                raise HTTPException(409)
            if body.correction is not None and not body.correction.strip():
                raise HTTPException(422)
            state = "cancelled" if body.correction is None else "corrected"
            db.execute(
                "UPDATE lookahead SET state=?,caption=?,reason='reviewed locally' WHERE run=? AND item=?",
                (state, body.correction, body.run, body.item),
            )
            db.execute("""CREATE TABLE IF NOT EXISTS preparation_reviews(
                snapshot TEXT PRIMARY KEY,original TEXT,decision TEXT,correction TEXT)""")
            db.execute(
                "INSERT INTO preparation_reviews VALUES(?,?,?,?)",
                (body.snapshot, json.dumps(dict(row)), state, body.correction),
            )
            return {"state": state}
