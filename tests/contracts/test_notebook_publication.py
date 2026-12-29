"""Scan the actual release notebook and reintroduce canaries in temporary copies."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tools.privacy_scan import scan_file

ROOT = Path(__file__).resolve().parents[2]
GENERATOR = ROOT / "tools/build_ideogram.py"
NOTEBOOK = ROOT / "notebooks/ideogram.ipynb"
pytestmark = pytest.mark.offline


def test_generated_notebook_clean(tmp_path):
    generated = tmp_path / "generated.ipynb"
    subprocess.run([sys.executable, "-B", str(GENERATOR), str(generated)], check=True)
    assert generated.read_bytes() == NOTEBOOK.read_bytes()
    assert not scan_file(generated, tmp_path)
    assert not scan_file(GENERATOR, ROOT)


@pytest.mark.parametrize("location", ["source", "metadata", "output"])
def test_generated_notebook_rejects_credentials(tmp_path, location):
    notebook = json.loads(NOTEBOOK.read_bytes())
    code = next(c for c in notebook["cells"] if c["cell_type"] == "code")
    marker = "hf_" + "ABCDEFGH12345"
    if location == "source":
        code["source"].append(marker)
    elif location == "metadata":
        notebook["metadata"]["example"] = marker
    else:
        code["outputs"] = [
            {"output_type": "stream", "name": "stdout", "text": [marker[:6], marker[6:]]}
        ]
    candidate = tmp_path / "candidate.ipynb"
    candidate.write_text(json.dumps(notebook))
    findings = scan_file(candidate, tmp_path)
    assert any(f.category == "credential" and f.severity == "block" for f in findings)
    assert marker not in repr(findings)
