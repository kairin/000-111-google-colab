"""Offline parity, dependency closure and activation evidence."""

import json
from copy import deepcopy

import pytest

from ideogram_manager.parity import invalidate, verify_graph
from ideogram_manager.profiles import digest
from ideogram_manager.releases import ReleaseLedger, review_release
from ideogram_manager.storage import atomic_write

pytestmark = pytest.mark.offline


@pytest.fixture
def sample(private_root, monkeypatch):
    monkeypatch.setattr(
        "subprocess.run", lambda *_a, **_k: pytest.fail("live transport")
    )
    profile = {
        "profile_id": "p" * 16,
        "destination_id": "d" * 16,
        "config_revision": 1,
        "rclone_remote_alias": "shared",
    }
    atomic_write(
        private_root / "privacy-profile.json",
        json.dumps({"binding": profile, "drive_root": "shared:A"}).encode(),
    )
    graph = {}
    for prefix in ("a", "b"):
        graph[prefix] = {"class_type": "Load", "inputs": {"model": "ok"}}
        graph[prefix + "1"] = {"class_type": "Decode", "inputs": {"image": [prefix, 0]}}
        graph[prefix + "2"] = {
            "class_type": "Save",
            "inputs": {"image": [prefix + "1", 0]},
        }
    schema = {
        "Load": {
            "input": {"required": {"model": [["ok", "second"]]}},
            "output": ["IMAGE"],
        },
        "Decode": {"input": {"required": {"image": ["IMAGE"]}}, "output": ["IMAGE"]},
        "Save": {
            "input": {"required": {"image": ["IMAGE"]}},
            "output": [],
            "output_node": True,
        },
    }
    candidate = {
        "commits": dict.fromkeys(("ComfyUI", "DA3", "SAM"), "a" * 40),
        "compatibility": {
            "python": "3.12",
            "torch": "2.7",
            "platform": "linux",
            "cuda": "12.6",
        },
        "models": [
            {"role": "model", "sha256": "b" * 64, "size": 2, "license": "accepted"}
        ],
        "nodes": {name: {"kind": "builtin"} for name in schema},
        "schema_digest": digest(schema),
        "workflow_digest": digest(graph),
    }
    return profile, graph, schema, candidate


@pytest.mark.parametrize(
    "change", ["commit", "lock", "schema", "model", "owned", "exception", "unknown"]
)
def test_release_holds(sample, change):
    candidate = sample[-1]
    baseline = deepcopy(candidate)
    assert review_release(candidate, baseline) == digest(candidate)
    if change == "commit":
        candidate["commits"]["SAM"] = "main"
    if change == "lock":
        candidate["compatibility"]["torch"] = "unknown"
    if change == "schema":
        candidate["schema_digest"] = "bad"
    if change == "model":
        candidate["models"][0]["size"] = 0
    if change in ("owned", "exception", "unknown"):
        candidate["nodes"]["Load"]["kind"] = change
    with pytest.raises(ValueError):
        review_release(candidate, baseline)
    with pytest.raises(ValueError):
        review_release(candidate, candidate)


@pytest.mark.parametrize(
    "fault", ["port", "missing", "enum", "cycle", "schema", "class", "wrong_type"]
)
def test_graph_holds(sample, fault):
    _, graph, locked, _ = sample
    runtime = deepcopy(locked)
    if fault == "port":
        graph["a1"]["inputs"]["image"][1] = 2
    if fault == "missing":
        graph["a1"]["inputs"].clear()
    if fault == "enum":
        graph["a"]["inputs"]["model"] = "missing"
    if fault == "cycle":
        graph["a1"]["inputs"]["image"][0] = "a1"
    if fault == "schema":
        runtime["Load"]["output"] = ["LATENT"]
    if fault == "class":
        graph["a"]["class_type"] = "unknown"
    if fault == "wrong_type":
        graph["a1"]["inputs"]["image"] = "abc"
    with pytest.raises(ValueError):
        verify_graph(graph, locked, runtime, ["a2"])


def test_transitive_only(sample):
    _, graph, schema, _ = sample
    before = verify_graph(graph, schema, schema, ["a2", "b2"])
    graph["a"]["inputs"]["model"] = "second"
    graph["unreachable"] = {"class_type": "unknown"}
    after = verify_graph(graph, schema, schema, ["a2", "b2"])
    records = {
        name: {k: True for k in before}
        for name in ("caches", "evidence", "readiness", "grants")
    }
    assert invalidate(records, before, after) == {"a", "a1", "a2"}
    assert all(set(store) == {"b", "b1", "b2"} for store in records.values())


def test_promotion_and_rollback(private_root, sample):
    profile, _, _, candidate = sample
    ledger = ReleaseLedger(private_root, profile)
    a = review_release(candidate, candidate)
    b = digest("next")
    allowed = lambda _: True
    assert (
        ledger.activate(a, authority=allowed, readback=lambda _: a, fixture=allowed)
        == a
    )
    assert ledger.pin("running") == a
    with pytest.raises(ValueError):
        ledger.activate(b, authority=allowed, readback=lambda _: a, fixture=allowed)
    assert ledger.pin("before") == a
    ledger.activate(b, authority=allowed, readback=lambda _: b, fixture=allowed)
    assert ledger.pin("running") == a and ledger.pin("new") == b
    for authority, readback in ((lambda _: False, lambda _: a), (allowed, lambda _: b)):
        with pytest.raises(ValueError):
            ledger.rollback(authority=authority, readback=readback, fixture=allowed)
    assert (
        ledger.rollback(authority=allowed, readback=lambda _: a, fixture=allowed) == a
    )
    assert ledger.pin("new") == b
    with pytest.raises(PermissionError):
        ReleaseLedger(private_root, profile | {"profile_id": "q" * 16})


def test_staged_review_reopens_registered_graph(private_root, sample):
    from ideogram_manager.releases import staged_parity

    _, graph, locked, candidate = sample
    workflow = private_root / "workflow.json"
    workflow.write_text(json.dumps(graph))
    parity = {
        "candidate": candidate,
        "reviewed": deepcopy(candidate),
        "outputs": ["a2", "b2"],
        "locked": locked,
        "object_info": locked,
    }
    manifest = {
        "release_digest": digest(candidate),
        "parity": parity,
        "compatibility": candidate["compatibility"],
        "assets": [
            *candidate["models"],
            {"role": "workflow", "source": "workflow.json"},
        ],
    }
    result = staged_parity(private_root, manifest)
    assert len(result["nodes"]) == 6
    workflow.write_text("{}")
    with pytest.raises(ValueError):
        staged_parity(private_root, manifest)


@pytest.fixture
def staged_fixture():
    from tests.acceptance import test_staged_run

    return test_staged_run


def test_activate_reopens_003_evidence(
    private_root, sample, staged_fixture, monkeypatch
):
    from hashlib import sha256

    from ideogram_manager.staging import stage_release

    _, graph, schema, candidate = sample
    monkeypatch.setattr(
        "ideogram_manager.adapters.providers.shutil.which", lambda _: "/fake/hf"
    )
    drive = staged_fixture.Store()
    assets = []
    for role in [
        "model",
        "encoder",
        "input",
        "runner",
        "library",
        "node",
        "workflow",
        "notebook",
    ]:
        name = role if role != "notebook" else "test.ipynb"
        raw = {"workflow": json.dumps(graph).encode(), "notebook": b'{"cells":[]}'}.get(
            role, b"pass"
        )
        (private_root / name).write_bytes(raw)
        assets.append(
            {
                "role": role,
                "name": role,
                "path": "assets/" + name,
                "revision": "v1",
                "schema": "v1",
                "sha256": sha256(raw).hexdigest(),
                "size": len(raw),
                "source": name,
                "compatibility": candidate["compatibility"],
            }
        )
    candidate["models"] = [
        {
            "role": a["role"],
            "license": "accepted",
            "sha256": a["sha256"],
            "size": a["size"],
        }
        for a in assets[:2]
    ]
    job = {
        "run_id": "test",
        "attempt_id": "attempt",
        "assets": assets,
        "plan_digest": "a" * 64,
        "binding": sample[0],
        "drive_root": "shared:A",
        "release_digest": digest(candidate),
        "compatibility": candidate["compatibility"],
        "expected_outputs": ["output.png"],
        "parity": {
            "candidate": candidate,
            "reviewed": deepcopy(candidate),
            "locked": schema,
            "object_info": schema,
            "outputs": ["a2", "b2"],
        },
        "limits": {
            "vm_free": 10000,
            "scratch": 1,
            "outputs": 40,
            "reserve": 10,
            "retries": 1,
            "expanded": 0,
        },
    }
    report = stage_release(private_root, job, drive=drive)
    ledger = ReleaseLedger(private_root, sample[0])
    checks = {"drive": drive, "authority": lambda _: True, "fixture": lambda _: True}
    assert ledger.activate_staged("test", "attempt", **checks) == digest(candidate)
    drive.data[report["receipt_path"]] = b"broken"
    with pytest.raises(ValueError):
        ledger.activate_staged("test", "attempt", **checks)


@pytest.mark.parametrize("change", ["model", "ComfyUI", "SAM"])
@pytest.mark.parametrize("mapped", [False, True])
def test_pin_only_change(sample, change, mapped):
    from ideogram_manager.releases import check_parity

    _, graph, schema, candidate = sample
    if mapped:
        candidate["node_dependencies"] = {
            key: {"sources": [], "models": []} for key in graph
        }
        candidate["node_dependencies"]["a"] = {
            "sources": ["SAM", "ComfyUI"],
            "models": [0],
        }

    def run():
        return check_parity(
            {
                "candidate": candidate,
                "reviewed": deepcopy(candidate),
                "locked": schema,
                "outputs": ["a2", "b2"],
            },
            graph,
            schema,
        )["nodes"]

    before = run()
    if change == "model":
        candidate["models"][0]["sha256"] = "c" * 64
    else:
        candidate["commits"][change] = "d" * 40
    after = run()
    stores = {k: before.copy() for k in ("grants", "readiness", "cache", "evidence")}
    affected = {"a", "a1", "a2"} if mapped else set(graph)
    assert invalidate(stores, before, after) == affected
    assert all(set(store) == set(graph) - affected for store in stores.values())


@pytest.mark.parametrize("models", [[True], [1], [-1], [0, 0], "0"])
def test_invalid_node_dependencies(sample, models):
    from ideogram_manager.releases import check_parity

    _, graph, schema, candidate = sample
    candidate["node_dependencies"] = {"a": {"sources": [], "models": models}}
    with pytest.raises(ValueError):
        check_parity(
            {
                "candidate": candidate,
                "reviewed": deepcopy(candidate),
                "locked": schema,
                "outputs": ["a2", "b2"],
            },
            graph,
            schema,
        )
