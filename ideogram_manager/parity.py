"""Reachable ComfyUI schema validation and per-node evidence fingerprints."""

from graphlib import TopologicalSorter
from math import isfinite

from .profiles import digest


def _literal(spec, value):
    kind = spec[0]
    options = spec[1] if len(spec) > 1 else {}
    choices = (
        kind
        if isinstance(kind, list)
        else options.get("options")
        if kind == "COMBO"
        else None
    )
    if choices is not None:
        if not any(
            type(value) is type(choice) and value == choice for choice in choices
        ):
            raise ValueError("unavailable loader or option")
    elif (
        kind == "STRING"
        and isinstance(value, str)
        or kind == "BOOLEAN"
        and type(value) is bool
    ):
        return
    elif (
        kind == "INT"
        and type(value) is int
        or kind == "FLOAT"
        and type(value) in (int, float)
    ):
        if (
            not isfinite(value)
            or value < options.get("min", value)
            or value > options.get("max", value)
        ):
            raise ValueError("numeric input out of range")
    else:
        raise ValueError("unverified node literal")


def _dependencies(release, graph, reachable):
    """Per-instance references into the reviewed source map and ordered model list.

    Missing consumers inherit every pin. A pin with no reachable consumer is
    global until a reviewer supplies a precise mapping.
    """
    mapping = release.get("node_dependencies", {})
    if not isinstance(mapping, dict) or not mapping.keys() <= graph.keys():
        raise ValueError("unknown dependency owner")
    commits = release["commits"]
    models = release["models"]
    all_sources = set(commits)
    all_models = set(range(len(models)))
    shared_sources = all_sources.copy()
    shared_models = all_models.copy()
    for key, refs in mapping.items():
        if not isinstance(refs, dict) or set(refs) != {"sources", "models"}:
            raise ValueError("invalid dependencies")
        for field, expected, allowed in (
            ("sources", str, all_sources),
            ("models", int, all_models),
        ):
            values = refs[field]
            if (
                not isinstance(values, list)
                or any(type(v) is not expected or v not in allowed for v in values)
                or len(set(values)) != len(values)
            ):
                raise ValueError("unknown dependency pin")
        if key in reachable:
            shared_sources.difference_update(refs["sources"])
            shared_models.difference_update(refs["models"])
    result = {}
    for key in reachable:
        refs = mapping.get(key)
        sources = shared_sources.union(refs["sources"]) if refs else all_sources
        indices = shared_models.union(refs["models"]) if refs else all_models
        result[key] = digest(
            [
                release["compatibility"],
                {name: commits[name] for name in sorted(sources)},
                [(i, models[i]) for i in sorted(indices)],
            ]
        )
    return result


def verify_graph(graph, locked, object_info, outputs, *, pins=None, release=None):
    """Fingerprint only requested upstream nodes, including parent evidence."""
    try:
        if not isinstance(outputs, (list, tuple, set)) or not outputs:
            raise ValueError("missing expected output")
        queue = list(outputs)
        parents = {}
        while queue:
            key = queue.pop()
            if key in parents:
                continue
            node = graph[key]
            kind = node["class_type"]
            spec = locked[kind]
            if digest(spec) != digest(object_info[kind]):
                raise ValueError("runtime schema drift")
            if key in outputs and spec.get("output_node") is not True:
                raise ValueError("expected output is not an output node")
            required = spec["input"].get("required", {})
            fields = required | spec["input"].get("optional", {})
            values = node["inputs"]
            if not required.keys() <= values.keys() <= fields.keys():
                raise ValueError("unexpected or missing input")
            parents[key] = set()
            for name, value in values.items():
                field = fields[name]
                if not isinstance(value, list):
                    _literal(field, value)
                    continue
                if len(value) != 2 or type(value[1]) is not int or value[1] < 0:
                    raise ValueError("bad port")
                parent, index = value
                actual = locked[graph[parent]["class_type"]]["output"][index]
                wanted = field[0]
                if not isinstance(wanted, str) or (
                    "*" not in (actual, wanted)
                    and not set(actual.split(",")) & set(wanted.split(","))
                ):
                    raise ValueError("incompatible ports")
                parents[key].add(parent)
                queue.append(parent)
        dependencies = (
            _dependencies(release, graph, parents) if release is not None else {}
        )
        results = {}
        for key in TopologicalSorter(parents).static_order():
            node = graph[key]
            kind = node["class_type"]
            results[key] = digest(
                [
                    node,
                    locked[kind],
                    pins[kind] if pins is not None else None,
                    dependencies.get(key),
                    {p: results[p] for p in sorted(parents[key])},
                ]
            )
        return results
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise ValueError("unrecognized graph or schema") from exc


def invalidate(records, previous, current):
    """Remove stale projections while retaining separate historical records."""
    affected = {key for key in previous if previous[key] != current.get(key)}
    for store in records.values():
        for key in affected:
            store.pop(key, None)
    return affected
