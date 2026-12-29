"""Review pinned releases and retain private per-attempt activation evidence."""

import json
import re

from .inventory import Inventory, publisher
from .parity import verify_graph
from .profiles import digest, require_binding
from .storage import atomic_write, safe_child


def _sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def review_release(candidate, reviewed):
    """The reviewed snapshot is supplied by the trusted local registry."""
    if candidate != reviewed or digest(candidate) != digest(reviewed):
        raise ValueError("release needs independent review")
    try:
        commits = candidate["commits"]
        if not {"ComfyUI", "SAM", "DA3"} <= commits.keys() or not all(
            re.fullmatch("[0-9a-f]{40}", v) for v in commits.values()
        ):
            raise ValueError("missing source pin")
        lock = candidate["compatibility"]
        if set(lock) != {"python", "torch", "cuda", "platform"} or not all(
            re.fullmatch(r"[A-Za-z0-9_.+-]+", v)
            and v.lower() not in ("unknown", "latest", "any")
            for v in lock.values()
        ):
            raise ValueError("missing compatibility lock")
        if not _sha(candidate["schema_digest"]) or not _sha(
            candidate["workflow_digest"]
        ):
            raise ValueError("missing schema or workflow")
        if not candidate["models"] or not candidate["nodes"]:
            raise ValueError("empty release")
        for model in candidate["models"]:
            if (
                not model["role"]
                or not model["license"]
                or not _sha(model["sha256"])
                or type(model["size"]) is not int
                or model["size"] <= 0
            ):
                raise ValueError("model pin incomplete")
        for name, policy in candidate["nodes"].items():
            kind = policy["kind"]
            if kind not in ("builtin", "composition", "owned", "exception"):
                raise ValueError("unapproved node source")
            if kind != "builtin" and not policy.get("gap"):
                raise ValueError("missing built-in gap")
            if kind in ("owned", "exception") and not policy.get("composition_gap"):
                raise ValueError("missing composition gap")
            if kind == "exception" and not (
                policy.get("owner")
                and policy.get("exit_test")
                and policy.get("approved") is True
            ):
                raise ValueError("unapproved temporary exception")
            if "yolov9c" in name.casefold() or "g64" in name.casefold():
                raise ValueError("held dependency")
    except (KeyError, AttributeError, TypeError) as exc:
        raise ValueError("malformed release") from exc
    return digest(candidate)


def check_parity(parity, graph, object_info):
    candidate = parity["candidate"]
    release = review_release(candidate, parity["reviewed"])
    if (
        digest(graph) != candidate["workflow_digest"]
        or digest(parity["locked"]) != candidate["schema_digest"]
    ):
        raise ValueError("unreviewed graph or schema")
    nodes = verify_graph(
        graph,
        parity["locked"],
        object_info,
        parity["outputs"],
        pins=candidate["nodes"],
        release=candidate,
    )
    result = {"release_digest": release, "nodes": nodes}
    if "methods" in candidate:
        from .evaluation.methods import pin

        registered = _methods(candidate, graph, parity["locked"], nodes)
        result["methods"] = {name: pin(method) for name, method in registered.items()}
    return result


def _methods(candidate, graph, schemas, nodes):
    """Bind approved method records to reachable consumers and exact release pins."""
    from .dataset.evidence import registry
    from .dataset.records import Method

    records = []
    try:
        if not isinstance(candidate["methods"], list) or not candidate["methods"]:
            raise ValueError("invalid method registry")
        for entry in candidate["methods"]:
            fields = dict(entry)
            node = fields.pop("node", None)
            if not isinstance(fields["regions"], list) or fields["role"] not in (
                "depth",
                "box",
            ):
                raise ValueError("invalid method scope")
            fields["regions"] = tuple(fields["regions"])
            if not fields.get("exclusion"):
                kind = graph[node]["class_type"]
                if node not in nodes or fields["schema"] != digest(schemas[kind]):
                    raise ValueError("method schema mismatch")
                refs = candidate.get("node_dependencies", {}).get(node)
                models = candidate["models"]
                if refs is not None:
                    models = [models[i] for i in refs["models"]]
                if not any(
                    m["sha256"] == fields["model_digest"]
                    and m["license"] == fields["license"]
                    for m in models
                ):
                    raise ValueError("method model mismatch")
                if (
                    not isinstance(fields["version"], str)
                    or not fields["version"].strip()
                ):
                    raise ValueError("missing method version")
                fields["version"] += "@" + nodes[node]
            records.append(Method(**fields))
        return registry(records)
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("invalid method registry") from exc


def dataset_candidates(parity, graph, object_info, *, binding, loaders, evidence):
    """Reopen private release evidence before handing the registered subset to 007."""
    from .evaluation.methods import Candidates

    current = check_parity(parity, graph, object_info)
    if current != evidence or not current.get("methods"):
        raise ValueError("stale or missing method evidence")
    registered = _methods(
        parity["candidate"], graph, parity["locked"], current["nodes"]
    )
    return Candidates(
        binding, registered.values(), current["methods"].values(), loaders
    )


class ReleaseLedger:
    """Atomic activation and rollback under the existing workspace writer lock."""

    def __init__(self, root, binding):
        self.root = root
        self.binding = require_binding(root, binding)
        self.path = safe_child(root, "activations.json")

    def _read(self):
        binding = require_binding(self.root, self.binding)
        scope = digest(binding.model_dump())
        if not self.path.exists():
            return {
                "scope": scope,
                "active": None,
                "predecessor": None,
                "attempts": {},
                "history": [],
            }
        state = json.loads(self.path.read_bytes())
        if state["scope"] != scope:
            raise PermissionError("foreign activation record")
        return state

    def _write(self, state):
        require_binding(self.root, self.binding)
        atomic_write(self.path, json.dumps(state, sort_keys=True).encode())

    def activate(self, release, *, authority, readback, fixture):
        with publisher(self.root):
            state = self._read()
            return self._switch(state, release, authority, readback, fixture)

    def activate_staged(self, run_id, attempt_id, *, drive, authority, fixture):
        """Reopen the exact 003 snapshot under its reader and publication locks."""
        inventory = Inventory(self.root, binding=self.binding)
        with publisher(self.root), inventory.reader(run_id) as report:
            state = self._read()
            release = report["release_digest"]
            if (
                report["attempt_id"] != attempt_id
                or report.get("parity", {}).get("release_digest") != release
            ):
                raise ValueError("missing reviewed preparation")

            def readback(expected):
                for item in report["assets"]:
                    observed = drive.inspect(item["path"])
                    if not observed or (
                        observed["id"],
                        observed["size"],
                        observed["sha256"],
                    ) != (item["object_id"], item["size"], item["sha256"]):
                        raise ValueError("changed release bytes")
                manifest = drive.inspect(report["manifest_path"])
                receipt = drive.inspect(report["receipt_path"])
                checksum = digest(report)
                expected_receipt = digest(
                    {
                        "schema_version": 1,
                        "run_id": run_id,
                        "attempt_id": attempt_id,
                        "plan_digest": report["plan_digest"],
                        "sha256": checksum,
                    }
                )
                if (
                    not manifest
                    or manifest["sha256"] != checksum
                    or not receipt
                    or receipt["sha256"] != expected_receipt
                ):
                    raise ValueError("changed release evidence")
                return expected

            return self._switch(state, release, authority, readback, fixture)

    def rollback(self, *, authority, readback, fixture):
        with publisher(self.root):
            state = self._read()
            return self._switch(
                state, state["predecessor"], authority, readback, fixture
            )

    def _switch(self, state, release, authority, readback, fixture):
        if (
            not _sha(release)
            or authority(release) is not True
            or fixture(release) is not True
            or readback(release) != release
        ):
            raise ValueError("activation evidence incomplete")
        if state["active"] != release:
            state["predecessor"] = state["active"]
            state["active"] = release
            state["history"].append(release)
            self._write(state)
        return release

    def pin(self, attempt):
        with publisher(self.root):
            state = self._read()
            if not state["active"] or not attempt:
                raise ValueError("missing activation")
            release = state["attempts"].setdefault(attempt, state["active"])
            self._write(state)
            return release


def staged_parity(root, manifest):
    """Reopen registered graph bytes and bind the exact model inventory."""
    try:
        parity = manifest["parity"]
        candidate = parity["candidate"]
        workflows = [a for a in manifest["assets"] if a["role"] == "workflow"]
        if len(workflows) != 1:
            raise ValueError("ambiguous workflow")
        graph = json.loads(safe_child(root, workflows[0]["source"]).read_bytes())
        evidence = check_parity(parity, graph, parity["object_info"])
        if (
            manifest["release_digest"] != evidence["release_digest"]
            or manifest["compatibility"] != candidate["compatibility"]
        ):
            raise ValueError("release lock mismatch")

        def identities(items):
            return sorted(
                (item["role"], item["sha256"], item["size"])
                for item in items
                if item["role"] in ("model", "encoder")
            )

        if identities(candidate["models"]) != identities(manifest["assets"]):
            raise ValueError("model inventory drift")
        return evidence
    except (KeyError, AttributeError, TypeError) as exc:
        raise ValueError("incomplete parity registration") from exc


def refresh_dependencies(previous, current, *, consumers, projections, rebuild, retest):
    """Invalidate first, then rebuild and retest affected private packages.

    The coordinator supplies independently verified parity snapshots and
    package-to-node mappings. Never restore a stale grant after a rebuild.
    """
    old, new = previous["nodes"], current["nodes"]
    changed = {key for key in old.keys() | new.keys() if old.get(key) != new.get(key)}
    before, after = previous.get("methods", {}), current.get("methods", {})
    changed_methods = {
        k for k in before.keys() | after.keys() if before.get(k) != after.get(k)
    }
    affected = set()
    unresolved = False
    for name, refs in consumers.items():
        if not isinstance(refs, dict) or set(refs) != {"nodes", "methods"}:
            affected.add(name)
            unresolved = True
            continue
        nodes, methods = set(refs["nodes"]), set(refs["methods"])
        if not nodes and not methods or nodes - new.keys() or methods - after.keys():
            affected.add(name)
            unresolved = True
            continue
        if nodes & changed or methods & changed_methods:
            affected.add(name)
    for store in projections.values():
        for name in affected:
            store.pop(name, None)
    if unresolved:
        raise ValueError("unresolved package dependencies")
    for name in sorted(affected):
        if (
            rebuild(name, current["release_digest"]) is not True
            or retest(name, current["release_digest"]) is not True
        ):
            raise ValueError("package needs verification")
    return affected
