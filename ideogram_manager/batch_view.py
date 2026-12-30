"""Only synthetic work is available through this local operator view."""

from fastapi import Request

DEMO = "offline-run-0001"


def register_batch(app, journal, problem):
    @app.post("/v1/rehearsal", status_code=202)
    async def enqueue(request: Request):
        if journal.identity is not None or request.url.query or await request.body():
            return problem(403, "synthetic_only")
        with journal.transaction() as db:
            row = db.execute(
                "SELECT operation_id FROM operations WHERE run_id=?", (DEMO,)
            ).fetchone()
            operation = row[0] if row else journal.enqueue(db, DEMO, "rehearse", {})
        return {"operation_id": operation, "synthetic": True}

    @app.get("/v1/rehearsal")
    def progress():
        if journal.identity is not None:
            return problem(403, "synthetic_only")
        rows = journal.operations(DEMO)
        return {
            "scope": "Synthetic preview, variant and two follow-ups",
            "paid": False,
            "operation": rows[-1] if rows else None,
        }
