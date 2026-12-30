"""Checkpoint approved prompt submissions before any external side effect."""

from .journal import ReconciliationRequired
from .profiles import digest
from .resume import reconcile


def dispatch(journal, snapshot, observations, *, clock, authorize, submit):
    """Submit an inspected work list once. Ambiguous intents need fresh history."""
    result = reconcile(snapshot, observations, now=clock())
    if not result["ready"]:
        return result
    run = snapshot["run_id"]
    plan = snapshot["plan_digest"]
    items = {item["item_id"]: item for item in snapshot["items"]}
    with journal.transaction() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS dispatches(
            run TEXT, item TEXT, job TEXT UNIQUE, attempt TEXT, prompt TEXT,
            PRIMARY KEY(run,item), UNIQUE(run,prompt))""")
        if any(
            db.execute(
                "SELECT 1 FROM dispatches WHERE run=? AND item=?", (run, key)
            ).fetchone()
            for key in result["ready"]
        ):
            raise ReconciliationRequired("refresh submission history")
    sent = {}
    for key in result["ready"]:
        job = digest([run, plan, key])
        with journal.transaction() as db:
            if key not in reconcile(snapshot, observations, now=clock())["ready"]:
                raise ReconciliationRequired("refresh authorization")
            if authorize(db, snapshot, items[key]) is not True:
                raise ReconciliationRequired("review required")
            if not db.execute(
                "INSERT OR IGNORE INTO dispatches VALUES(?,?,?,?,NULL)",
                (run, key, job, snapshot["attempt_id"]),
            ).rowcount:
                raise ReconciliationRequired("existing submission")
        if key not in reconcile(snapshot, observations, now=clock())["ready"]:
            raise ReconciliationRequired("work deadline reached")
        prompt = submit(job, items[key])
        if not isinstance(prompt, str) or not prompt.strip():
            raise ReconciliationRequired("missing prompt identity")
        with journal.transaction() as db:
            if not db.execute(
                "UPDATE OR IGNORE dispatches SET prompt=? WHERE job=? AND prompt IS NULL",
                (prompt, job),
            ).rowcount:
                raise ReconciliationRequired("conflicting prompt identity")
        sent[key] = {"job_id": job, "prompt_id": prompt}
    return dict(result, ready=[], submitted=sent, state="submitted")


def process(queue, run, *, clock, until, authorize, submit, verify, followups):
    """Drain approved work. An open external producer prevents completion."""
    while clock() < until:
        row = queue.claim(run, ttl=until - clock())
        if row is None:
            return queue.status(run)
        args = run, row["item_id"], row["lease"]
        action = "preview" if row["variant"] == 0 else "batch"
        if authorize(action, row) is not True or clock() >= until:
            raise ReconciliationRequired("scope or budget expired")
        queue.advance(*args, "ready")
        queue.advance(*args, "submitted")
        prompt = submit(row)
        queue.advance(*args, "running", prompt_id=prompt)
        if clock() >= until or verify(row, prompt) is not True:
            raise ReconciliationRequired("verify prompt and output")
        queue.advance(*args, "generated")
        queue.settle(
            *args, followups(row), authorize=lambda child: authorize("batch", child)
        )
    raise ReconciliationRequired("work budget exhausted")
