"""All runner calls use a synthetic kernel and clock."""

import hashlib
import json
from pathlib import Path

import nbformat
import pytest

from ideogram_manager import runtime_runner as runner
from ideogram_manager.notebook import prepare_copy

pytestmark = pytest.mark.offline


@pytest.fixture
def trial(private_root):
    cells = [
        nbformat.v4.new_code_cell(
            "seed = 0", id="parameters", metadata={"tags": ["parameters"]}
        ),
        nbformat.v4.new_code_cell("value = seed + 1", id="first"),
        nbformat.v4.new_code_cell("assert value == 3", id="last"),
    ]
    notebook = nbformat.v4.new_notebook(
        cells=cells,
        metadata={
            "kernelspec": {
                "name": "python3",
                "display_name": "Python 3",
                "language": "python",
            }
        },
    )
    source = private_root / "source.ipynb"
    nbformat.write(notebook, source)
    profile = {
        "run_id": "r1",
        "seed": 2,
        "phase": "execute",
        "approved_plan_hash": "f" * 64,
    }
    pins = prepare_copy(source, profile, private_root / "copies")
    request = {
        **pins,
        "run_id": "r1",
        "attempt_id": "a1",
        "plan_digest": "f" * 64,
        "deadline": 100,
        "runner_sha256": hashlib.sha256(Path(runner.__file__).read_bytes()).hexdigest(),
    }
    events = []
    spaces = []

    def execute(text, namespace, remaining):
        assert remaining == 10
        spaces.append(namespace)
        if "value = seed" in text:
            namespace["value"] = 3
        if "assert value" in text:
            assert namespace["value"] == 3
        return True

    return (
        {
            "source": source,
            "prepared": private_root / "copies" / pins["output"],
            "output": private_root / "evidence",
            "request": request,
            "profile": profile,
            "execute_cell": execute,
            "clock": lambda: 90,
            "emit": events.append,
        },
        events,
        spaces,
    )


def test_namespace(trial):
    args, events, spaces = trial
    result = runner.run_chapters(**args)
    assert len(spaces) == 4 and all(ns is spaces[0] for ns in spaces)
    assert spaces[0]["conditioning"] is None
    assert result["state"] == "completed" and "encode in graph" in result["reason"]
    assert [e["sequence"] for e in events] == list(range(1, len(events) + 1))
    with pytest.raises(FileExistsError):
        runner.run_chapters(**args)


@pytest.mark.parametrize(
    "fault", ["source", "prepared", "runner_sha256", "deadline", "profile"]
)
def test_reject_before_execution(trial, fault):
    args, _events, spaces = trial
    if fault in {"source", "prepared"}:
        args[fault].write_bytes(b"changed")
    elif fault == "profile":
        args["profile"]["seed"] = 9
    else:
        args["request"][fault] = 90 if fault == "deadline" else "0" * 64
    with pytest.raises((ValueError, TimeoutError)):
        runner.run_chapters(**args)
    assert not spaces


def test_partial(trial):
    args, events, _ = trial

    def fail(text, ns, remaining):
        if "value =" in text:
            raise RuntimeError("private user data")
        return True

    args["execute_cell"] = fail
    with pytest.raises(RuntimeError, match="chapter failed"):
        runner.run_chapters(**args)
    report = (args["output"] / "progress.json").read_text()
    assert "private user data" not in report and json.loads(report)["state"] == "held"
    assert events[-1]["chapter"] == "first"
    assert (args["output"] / "partial.ipynb").is_file()


def test_package_and_cache(trial):
    from ideogram_manager.compatibility import compare, tensor_bytes
    from ideogram_manager.packages import export_package

    args, _, spaces = trial
    caption = "example"
    provenance = {
        "workflow_sha256": "1" * 64,
        "encoder_revision": "abc123",
        "tokenizer_sha256": "2" * 64,
        "settings_sha256": "3" * 64,
        "caption_sha256": hashlib.sha256(caption.encode()).hexdigest(),
        "destination": "colab-l4",
        "capability_sha256": "5" * 64,
    }
    reference = {
        "positive": {
            "shape": [1, 2],
            "dtype": "float32",
            "mask": [1, 1],
            "metadata": {"layout": "test"},
            "values": [0, 10],
        }
    }
    review = {
        "seed": 2,
        "reviewer": "judge",
        "accepted": True,
        "image_sha256": "e" * 64,
    }
    evidence = compare(reference, reference, review=review, provenance=provenance)
    data = tensor_bytes(reference)
    folder = args["output"].parent / "package"
    key = export_package(
        folder,
        run_id="r1",
        attempt_id="a1",
        plan_digest="f" * 64,
        provenance=provenance,
        artifacts={"conditioning.json": data},
        evidence=evidence,
    )
    args.update(caption=caption, provenance=provenance)
    with pytest.raises(ValueError):
        runner.run_chapters(**args, package=(folder, "0" * 64))
    assert not spaces
    assert (
        runner.run_chapters(**args, package=(folder, key), advance=True)["reason"]
        == "verified package"
    )
    assert spaces[-1]["conditioning"] == data

    class LocalCache:
        def lookup(self, kind, key, *, provenance):
            assert kind == "encoding" and key
            return data

    args["output"] = folder.parent / "cached"
    assert (
        runner.run_chapters(**args, cache=LocalCache(), advance=True)["reason"]
        == "verified reuse"
    )
    assert spaces[-1]["conditioning"] == data


def test_deadline_during_chapter(trial):
    args, events, _ = trial
    now = [90]

    def execute(*_):
        now[0] = 100
        args["request"]["deadline"] = 200
        return True

    with pytest.raises(TimeoutError):
        runner.run_chapters(
            **(args | {"clock": lambda: now[0], "execute_cell": execute})
        )
    assert [row["state"] for row in events] == ["started", "held"]
