"""Restartable operation worker. Handlers check their lease before side effects."""

import time
from threading import Event, Thread

from .journal import Claim, Journal, ReconciliationRequired


class LeaseLost(Exception):
    """Operation was cancelled, expired or fenced by another worker."""


class Context:
    def __init__(self, journal: Journal, claim: Claim, ttl: float):
        self.journal = journal
        self.claim = claim
        self.run_id = claim.run_id
        self.operation_id = claim.operation_id
        self.deadline = claim.deadline
        self.ttl = ttl
        self._sequence = 0
        self._started = time.monotonic()

    def check_cancelled(self):
        if not self.journal.heartbeat(self.claim, ttl=self.ttl):
            raise LeaseLost

    def emit(self, event: dict):
        self.check_cancelled()
        self.journal.import_event(
            {
                "chapter": self.claim.mode,
                "elapsed_ms": round((time.monotonic() - self._started) * 1000),
                **event,
                "source": "local",
                "schema_version": 1,
                "run_id": self.run_id,
                "attempt_id": self.operation_id,
                "sequence": self._sequence + 1,
            }
        )
        self._sequence += 1

    def maintain(self, done):
        while not done.wait(self.ttl / 3):
            if not self.journal.heartbeat(self.claim, ttl=self.ttl):
                return


class Worker:
    """Run in a process separate from the web app. Only registered modes can execute."""

    def __init__(self, journal: Journal, handlers, *, ttl=30, recovery=None):
        self.recovery = recovery
        if ttl <= 0:
            raise ValueError("Invalid lease duration")
        self.journal = journal
        self.handlers = dict(handlers)
        self.ttl = ttl

    def run_once(self) -> bool:
        claim = self.journal.claim(ttl=self.ttl)
        if not claim:
            if self.recovery is not None:
                self.recovery.retry()
            return False
        context = Context(self.journal, claim, self.ttl)
        done = Event()
        heartbeat = Thread(target=context.maintain, args=(done,), daemon=True)
        heartbeat.start()
        try:
            context.check_cancelled()
            result = self.handlers[claim.mode](claim.payload, context)
            if not isinstance(result, dict):
                raise TypeError("Expected a JSON object")
            self.journal.finish(claim, "succeeded", result)
        except (LeaseLost, ReconciliationRequired):
            self.journal.finish(
                claim, "interrupted", {"code": "reconciliation_required"}
            )
        except Exception:  # noqa: BLE001 - intentional worker isolation boundary
            # Never put a handler's raw exception, arguments or traceback into the API.
            self.journal.finish(claim, "failed", {"code": "operation_failed"})
        finally:
            done.set()
            heartbeat.join()
        return True

    def serve(self, stop: Event, *, idle_seconds=0.5):
        while not stop.is_set():
            if not self.run_once():
                stop.wait(idle_seconds)


def home_distributed(
    queue,
    cache,
    *,
    routes,
    probe,
    prepare,
    sample,
    authorize,
    provenance,
    advance=False,
    planning_key=None,
):
    """Run one preparation lane and one sampling lane using trusted host adapters.

    prepare receives only the verified vision route. sample owns segmentation,
    in-graph encoding on a cache miss, sampling and decoding. Reconcile any
    outstanding intent before restarting a crashed worker.
    """
    from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

    from .adapters.spark import DeviceHold, verify_devices
    from .lookahead import conditioning

    def planning(item, correction):
        devices = verify_devices(routes, probe, clock=queue.clock)
        key = planning_key(item, devices) if planning_key else None
        hit = cache.verified("vision", key) if key and not correction else None
        if hit and hit[0].device == devices["vision"]["device_id"]:
            record, caption = hit[0], hit[1].decode()
        else:
            caption, record = prepare(item, correction, dict(routes["vision"]))
            if key and record.key != key:
                raise DeviceHold("planning dependencies changed")
            if correction is not None and caption != correction:
                raise DeviceHold("operator correction changed")
        if record.device != devices["vision"]["device_id"]:
            raise DeviceHold("vision placement mismatch")
        if key and not hit and not record.reason and not correction:
            cache.save_plan(record, caption)
        queue.prepared(item, caption, record, devices)

    def generation(row):
        item, caption = row["item"], row["caption"]
        devices = verify_devices(routes, probe, clock=queue.clock)
        data, reason = conditioning(
            cache, caption, provenance(caption, devices), advance=advance
        )
        if authorize(item, caption) is not True:
            raise PermissionError("generation approval required")
        sample(item, caption, data, dict(routes["encoder"]))
        queue.finish(item, reason)

    routes = {key: dict(value) for key, value in routes.items()}
    devices = verify_devices(routes, probe, clock=queue.clock)
    if devices["vision"]["device_id"] == devices["encoder"]["device_id"] and sum(
        routes[r]["required_bytes"] for r in devices
    ) > min(d["available_bytes"] for d in devices.values()):
        queue.overlap = False
    pending = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        while True:
            if "generate" not in pending and (row := queue.consume()):
                pending["generate"] = pool.submit(generation, row)
            if "prepare" not in pending and (job := queue.reserve()):
                pending["prepare"] = pool.submit(planning, *job)
            if not pending:
                break
            wait(pending.values(), return_when=FIRST_COMPLETED)
            for lane, task in list(pending.items()):
                if task.done():
                    try:
                        task.result()
                    except Exception:
                        wait(pending.values())
                        queue.reconcile()
                        raise
                    del pending[lane]
    return queue.status()


def rehearsal_handler(payload, context):
    from .terminal import rehearse

    context.check_cancelled()
    if payload or context.journal.identity is not None or context.run_id != "offline-run-0001":
        raise ValueError("synthetic only")
    return rehearse(context.journal.path.parent, full=True)
