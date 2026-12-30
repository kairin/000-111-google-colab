"""Offline recursive batch acceptance. Session and file delivery are separate barriers."""

import pytest

from ideogram_manager.journal import Journal
from ideogram_manager.queue import BatchQueue

pytestmark = pytest.mark.offline


def task(n):
    return {
        "source": "photo",
        "references": ["ref"],
        "selection": "subject",
        "edit": "caption",
        "variant": n,
        "seed": 100 + n,
    }


@pytest.fixture
def queue(private_root, clock):
    return BatchQueue(Journal(private_root / "batch.sqlite"), clock=clock)


def generated(queue, run="run"):
    item = queue.claim(run)
    args = run, item["item_id"], item["lease"]
    for state in ("ready", "submitted", "running", "generated"):
        queue.advance(
            *args,
            state,
            prompt_id="p-" + item["item_id"] if state == "running" else None,
        )
    return args


def test_two_initial_and_two_late_items_stay_open_until_final_producer(queue):
    queue.start("run", [task(0), task(1)], limit=4)
    queue.settle(*generated(queue))
    last = generated(queue)
    assert queue.claim("run") is None
    assert not queue.status("run")["settled"]
    queue.close_producer("run")
    assert not queue.status("run")["settled"]
    queue.settle(
        *last, [task(2), task(3)], authorize=lambda child: child["variant"] in (2, 3)
    )
    assert queue.status("run")["queued"] == 2
    queue.settle(*generated(queue))
    assert not queue.status("run")["settled"]
    queue.settle(*generated(queue))
    result = queue.status("run")
    assert result["verified"] == 4 and result["complete"] and result["settled"]
    assert all(i["parent"] == last[1] for i in queue.items("run")[2:])


def test_empty_queue_is_not_closed_while_an_external_producer_remains(queue):
    queue.start("run", [task(0)], limit=2)
    queue.settle(*generated(queue))
    assert not queue.status("run")["settled"]
    queue.enqueue("run", [task(1)])
    queue.close_producer("run")
    with pytest.raises(ValueError):
        queue.enqueue("run", [task(2)])
    queue.settle(*generated(queue))
    assert queue.status("run")["complete"]


def test_unapproved_or_excess_children_are_visible_but_never_submitted(queue):
    queue.start("run", [task(0)], limit=2)
    queue.close_producer("run")
    queue.settle(
        *generated(queue),
        [task(1), task(2), task(3)],
        authorize=lambda row: row["variant"] != 1,
    )
    assert queue.status("run")["held"] == 2
    assert queue.status("run")["queued"] == 1
    queue.settle(*generated(queue), [task(4)])
    status = queue.status("run")
    assert status["settled"] and not status["complete"] and status["held"] == 3
    assert queue.claim("run") is None


def test_conflicting_child_rolls_back_entire_settlement(queue):
    queue.start("run", [task(0)], limit=4)
    parent = generated(queue)
    for conflict in [
        task(0),
        task(1) | {"seed": 777},
        task(1) | {"parent": "untrusted"},
    ]:
        with pytest.raises(ValueError):
            queue.settle(*parent, [task(1), conflict], authorize=lambda _: True)
        assert [row["state"] for row in queue.items("run")] == ["generated"]
    queue.settle(*parent, [task(1)], authorize=lambda _: True)
    with pytest.raises(ValueError):
        queue.settle(*parent, [task(2)], authorize=lambda _: True)
    assert len(queue.items("run")) == 2


def test_restart_retains_intent_and_never_resubmits_unknown(queue, clock):
    queue.start("run", [task(0)], limit=1)
    queue.close_producer("run")
    item = queue.claim("run", ttl=5)
    args = "run", item["item_id"], item["lease"]
    queue.advance(*args, "ready")
    queue.advance(*args, "submitted")
    other = BatchQueue(Journal(queue.journal.path), clock=clock)
    assert other.items("run")[0]["state"] == "submitted"
    clock.advance(6)
    assert other.claim("run") is None
    assert other.status("run")["unknown"] == 1
    assert not other.status("run")["settled"]
    with pytest.raises(ValueError):
        queue.advance(*args, "running", prompt_id="late")


def test_other_run_and_forged_lease_cannot_settle(queue):
    queue.start("run", [task(0)], limit=1)
    queue.start("other", [task(0)], limit=1)
    _, item, lease = generated(queue)
    for args in (("other", item, lease), ("run", item, "wrong")):
        with pytest.raises(ValueError):
            queue.settle(*args)
    assert queue.status("other")["queued"] == 1


def test_no_duplicate_variant_from_equivalent_source(queue):
    with pytest.raises(ValueError):
        queue.start(
            "run", [task(0), task(0) | {"source": "  photo  ", "seed": 9}], limit=2
        )
    queue.start("run", [task(0)], limit=1)
    first = queue.claim("run")
    assert first["lease"]
    assert queue.claim("run") is None
    with pytest.raises(ValueError):
        queue.advance(
            "run", first["item_id"], first["lease"], "running", prompt_id="bad"
        )


def test_worker_can_extend_live_lease_but_cannot_revive_expired_item(queue, clock):
    queue.start("run", [task(0)], limit=1)
    item = queue.claim("run", ttl=10)
    args = "run", item["item_id"], item["lease"]
    clock.advance(9)
    assert queue.heartbeat(*args, ttl=5)
    clock.advance(2)
    queue.advance(*args, "ready")
    clock.advance(3)
    assert not queue.heartbeat(*args)
    assert queue.status("run")["unknown"] == 1


def test_lost_prompt_acknowledgement_fences_worker(queue):
    queue.start("run", [task(0)], limit=1)
    queue.close_producer("run")
    item = queue.claim("run")
    args = "run", item["item_id"], item["lease"]
    queue.advance(*args, "ready")
    queue.advance(*args, "submitted")
    queue.advance(*args, "unknown")
    with pytest.raises(ValueError):
        queue.advance(*args, "running", prompt_id="late")
    assert queue.claim("run") is None
    assert not queue.status("run")["settled"]


def test_keep_alive_follows_batch_settlement_and_verified_delivery(
    queue, clock, private_root
):
    from dataclasses import replace
    from types import SimpleNamespace

    from ideogram_manager.adapters.colab import Colab
    from ideogram_manager.lifecycle import KeepAlive, run_session
    from ideogram_manager.rehearsal import RehearsalCLITransport, synthetic_services

    queue.start("run", [task(0)], limit=2)
    request = SimpleNamespace(
        run_id="run",
        attempt_id="a1",
        gpu="L4",
        reserve=30,
        deadline=clock() + 120,
        plan_digest="a" * 64,
        release_digest="b" * 64,
        keep_alive=True,
    )
    cli = Colab(
        Journal(private_root / "session.sqlite"),
        invoke=RehearsalCLITransport(),
        clock=clock,
        authorize=lambda *_: True,
    )
    cli.allocate("run", "a1", "L4", request.deadline)
    services = synthetic_services(cli, request, private_root, clock=clock)
    events = []

    def runner(req, paths, deadline):
        queue.settle(*generated(queue))
        if queue.status("run")["settled"]:
            return False
        queue.enqueue("run", [task(1)])
        queue.close_producer("run")
        queue.settle(*generated(queue))
        events.append(queue.status("run")["verified"])
        return services.runner(req, paths, deadline)

    def decision(req):
        events.append(
            len(services.recovery.status(req.run_id, req.attempt_id)["verified"])
        )
        return "continue" if len(events) == 2 else "release"

    policy = KeepAlive(clock() + 10, decision, clock.advance)
    result = run_session(
        cli,
        request,
        clock=clock,
        services=replace(services, runner=runner, keep_alive=policy),
    )
    assert events == [2, 2, 2]
    assert result["keep_alive"] == "release" and result["release"] == "released"


def test_repeated_paths_and_missing_provider_copy_reverified(private_root):
    import json

    from ideogram_manager.delivery import Delivery
    from ideogram_manager.files import FileLedger
    from tests.acceptance.test_delivery import MemoryDrive

    drive = MemoryDrive()
    ledger = FileLedger(private_root, "run", "attempt")
    delivery = Delivery(ledger, drive)
    for iteration in range(2):
        path = ledger.register("photo", iteration) / "output.png"
        path.write_bytes(bytes([iteration]))
        delivery.closed("photo", iteration, path.name)
    first, second = ledger.records()
    assert first["drive_id"] != second["drive_id"]
    del drive.files[first["drive_id"]]
    receipt = delivery.seal(producers_closed=True)
    files = json.loads(drive.files[receipt["manifest"]])["files"]
    assert len(files) == 2
    assert {drive.files[item["path"]] for item in files} == {b"\x00", b"\x01"}
    drive.files[second["drive_id"]] = b"bad"
    with pytest.raises(ValueError):
        delivery.seal(producers_closed=True)
