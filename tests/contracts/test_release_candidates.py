"""Private synthetic releases exercise the dataset and VM loader boundaries."""

import hashlib
import json
from copy import deepcopy

import pytest

from ideogram_manager.adapters.resources import resolve
from ideogram_manager.packages import ROLES
from ideogram_manager.profiles import digest
from ideogram_manager.releases import check_parity, dataset_candidates

pytestmark = pytest.mark.offline

LOCK = {"python": "3.12", "platform": "linux", "torch": "2.7", "cuda": "12.6"}


def candidate():
    graph = {"out": {"class_type": "Depth", "inputs": {}}}
    schemas = {"Depth": {"input": {}, "output": [], "output_node": True}}
    method = {
        "method_id": "depth",
        "role": "depth",
        "version": "v1",
        "license": "accepted",
        "model_digest": "b" * 64,
        "schema": digest(schemas["Depth"]),
        "regions": ["face"],
        "compatibility": "cpu",
        "fixture_passed": True,
        "node": "out",
    }
    release = {
        "commits": dict.fromkeys(("ComfyUI", "DA3", "SAM"), "a" * 40),
        "compatibility": LOCK,
        "models": [
            {"sha256": "b" * 64, "size": 10, "license": "accepted", "role": "model"}
        ],
        "nodes": {"Depth": {"kind": "builtin"}},
        "schema_digest": digest(schemas),
        "workflow_digest": digest(graph),
        "methods": [method],
    }
    return graph, schemas, release


def test_release_candidates():
    graph, schemas, release = candidate()
    parity = {
        "candidate": release,
        "reviewed": deepcopy(release),
        "locked": schemas,
        "outputs": ["out"],
    }
    evidence = check_parity(parity, graph, schemas)

    def load():
        return dataset_candidates(
            parity, graph, schemas, binding="p", loaders={"cpu"}, evidence=evidence
        )

    first = load()
    assert first.reason("depth", "face") == ""
    release["commits"]["SAM"] = "f" * 40
    parity["reviewed"] = deepcopy(release)
    with pytest.raises(ValueError):
        load()
    evidence = check_parity(parity, graph, schemas)
    assert first.approved != load().approved


@pytest.mark.parametrize(
    "field,value",
    [
        ("node", "missing"),
        ("schema", "0" * 64),
        ("model_digest", "0" * 64),
        ("license", "other"),
    ],
)
def test_incompatible_method(field, value):
    graph, schemas, release = candidate()
    release["methods"][0][field] = value
    with pytest.raises(ValueError):
        check_parity(
            {
                "candidate": release,
                "reviewed": deepcopy(release),
                "locked": schemas,
                "outputs": ["out"],
            },
            graph,
            schemas,
        )


@pytest.mark.parametrize("fault", ["none", "mismatch", "ambiguous", "unlisted"])
def test_moved(private_root, fault):
    mounted = private_root / "mounted"
    vm = private_root / "vm"
    mounted.mkdir()
    assets = []
    for role in sorted(ROLES):
        data = role.encode()
        item = {
            "role": role,
            "name": role,
            "revision": "v1",
            "schema": "v1",
            "compatibility": LOCK,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "path": role,
        }
        assets.append(item)
        if role == "model":
            item["alternates"] = ["other", "duplicate"]
            (mounted / ("unknown" if fault == "unlisted" else "other")).write_bytes(
                b"bad" if fault == "mismatch" else data
            )
            if fault == "ambiguous":
                (mounted / "duplicate").write_bytes(data)
        else:
            (mounted / role).write_bytes(data)
    report = json.dumps(
        {
            "schema_version": 2,
            "compatibility": LOCK,
            "requires_reference": False,
            "assets": assets,
        }
    ).encode()

    def load():
        return resolve(
            report,
            hashlib.sha256(report).hexdigest(),
            mounted=mounted,
            vm=vm,
            mount_verified=True,
            compatibility=LOCK,
        )

    if fault != "none":
        with pytest.raises(ValueError):
            load()
        return
    result = load()
    assert result["paths"]["model"].read_bytes() == b"model"
    assert result["aliases"]["model"] == vm / "model"
    assert result["metrics"]["provider_bytes"] == 0
    assert not (mounted / "model").exists()
    assert load()["metrics"]["drive_bytes"] == 0


def test_refresh_preserves_independent_packages():
    from ideogram_manager.releases import refresh_dependencies

    before = {"nodes": {"a": "old", "b": "same"}}
    after = {"nodes": {"a": "new", "b": "same"}, "release_digest": "b" * 64}
    stores = {k: {"A": 1, "B": 2} for k in ("grants", "readiness", "cache")}
    consumers = {k.upper(): {"nodes": [k], "methods": []} for k in ["a", "b"]}
    calls = []

    def build(name, release):
        assert "A" not in stores["grants"]
        calls.append(("build", name))
        return True

    def test(name, release):
        calls.append(("test", name))
        return True

    assert refresh_dependencies(
        before,
        after,
        consumers=consumers,
        projections=stores,
        rebuild=build,
        retest=test,
    ) == {"A"}
    assert calls == [("build", "A"), ("test", "A")]
    assert all(store == {"B": 2} for store in stores.values())
