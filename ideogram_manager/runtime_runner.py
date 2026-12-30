"""Offline chapter protocol. The caller supplies an isolated, time-limited kernel.

No allocation or kernel implementation is available here. Each attempt has a
fresh evidence directory. Reconcile previous intent and receipts before issuing
a new attempt. The caller obtains pins and the original deadline from its journal.
"""

import ast
import hashlib
import json
import math
import tempfile
from pathlib import Path

import nbformat

from .lookahead import conditioning
from .notebook import _identifier, _prepare
from .packages import verify_package
from .storage import atomic_write, private_root


def _checked(path, expected):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("invalid source")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("source digest mismatch")
    return data


def _review(source, prepared, pins, profile):
    _checked(__file__, pins["runner_sha256"])
    original = _checked(source, pins["source_sha256"])
    frozen = _checked(prepared, pins["prepared_sha256"])
    if (
        profile.get("run_id") != pins["run_id"]
        or profile.get("approved_plan_hash") != pins["plan_digest"]
        or not pins["plan_digest"]
        or profile.get("phase") != "execute"
    ):
        raise ValueError("profile mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        atomic_write(root / "source.ipynb", original)
        doc, record = _prepare(root / "source.ipynb", profile, root, "remote")
        if (
            record["prepared_sha256"] != pins["prepared_sha256"]
            or (root / record["output"]).read_bytes() != frozen
        ):
            raise ValueError("unapproved notebook injection")
    for cell in doc.cells:
        _identifier(cell.id)
        if cell.cell_type == "code":
            tree = ast.parse(cell.source)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and (
                    isinstance(node.func, ast.Name)
                    and node.func.id
                    in {"input", "get_ipython", "breakpoint", "display"}
                    or isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"input", "getpass", "interact", "show"}
                ):
                    raise ValueError("interactive chapter")
    return doc


def run_chapters(
    source,
    prepared,
    output,
    *,
    request,
    profile,
    execute_cell,
    clock,
    emit,
    package=None,
    cache=None,
    caption="",
    provenance=None,
    advance=False,
):
    """Run a frozen copy once. execute_cell must enforce its time bound and return True."""
    pins = {
        key: request[key]
        for key in (
            "run_id",
            "attempt_id",
            "plan_digest",
            "runner_sha256",
            "source_sha256",
            "prepared_sha256",
            "deadline",
        )
    }
    for k in ("run_id", "attempt_id"):
        _identifier(pins[k])
    deadline = pins["deadline"]

    def remaining():
        now = clock()
        if (
            any(
                type(v) not in (int, float) or not math.isfinite(v)
                for v in (deadline, now)
            )
            or now >= deadline
        ):
            raise TimeoutError("attempt deadline")
        return deadline - now

    remaining()
    doc = _review(source, prepared, pins, profile)
    if package is not None:
        root, expected = package
        files = verify_package(
            Path(root),
            run_id=pins["run_id"],
            attempt_id=pins["attempt_id"],
            plan_digest=pins["plan_digest"],
            manifest_digest=expected,
            provenance=provenance,
        )
        if (
            not isinstance(caption, str)
            or hashlib.sha256(caption.encode()).hexdigest()
            != provenance["caption_sha256"]
        ):
            raise ValueError("package caption mismatch")
        data, reason = (
            (files["conditioning.json"], "verified package")
            if advance is True
            else (None, "advance disabled; encode in graph")
        )
    else:
        data, reason = conditioning(
            cache, caption, provenance, advance=advance is True and cache is not None
        )
    namespace = {"conditioning": data}
    output = Path(output)
    private_root(output.parent)
    output.mkdir(mode=0o700)
    history = []

    def record(chapter, state):
        event = {
            "schema_version": 1,
            "run_id": pins["run_id"],
            "attempt_id": pins["attempt_id"],
            "sequence": len(history) + 1,
            "chapter": chapter,
            "state": state,
            "source": "offline",
        }
        history.append(event)
        report = {**pins, "reason": reason, "state": state, "events": history}
        atomic_write(output / "partial.ipynb", nbformat.writes(doc).encode())
        atomic_write(
            output / "progress.json", json.dumps(report, sort_keys=True).encode()
        )
        emit(dict(event))
        return report

    count = 0
    for cell in doc.cells:
        if cell.cell_type != "code":
            continue
        record(cell.id, "started")
        try:
            if execute_cell(cell.source, namespace, remaining()) is not True:
                raise RuntimeError
            remaining()
        except TimeoutError:
            record(cell.id, "held")
            raise TimeoutError("attempt deadline") from None
        except Exception:  # noqa: BLE001 - kernel errors can contain private values
            record(cell.id, "held")
            raise RuntimeError("chapter failed") from None
        count += 1
        cell.execution_count = count
        record(cell.id, "finished")
    return record("runner", "completed")
