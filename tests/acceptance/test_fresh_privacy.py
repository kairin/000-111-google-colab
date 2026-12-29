"""Export just the source required by the public notebook example to a fresh tree."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tools.privacy_scan import scan_file


@pytest.mark.offline
def test_export_without_account(tmp_path):
    repo = Path(__file__).resolve().parents[2]
    clean = tmp_path / "source"
    home = tmp_path / "home"
    out = tmp_path / "out"
    for directory in (clean, home, out):
        directory.mkdir(mode=0o700)
    for source in (
        repo / "tools/prepare_notebook.py",
        repo / "notebooks/ideogram.ipynb",
        *(repo / "ideogram_manager").rglob("*.py"),
    ):
        path = clean / source.relative_to(repo)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, path)
    # Isolated Python ignores user site configuration. No parent credentials
    # enter this process, and a socket connection aborts the fixture.
    program = """import runpy,sys
def guard(event, args):
    if event in ('socket.connect','socket.getaddrinfo'):
        raise RuntimeError('network forbidden')
sys.addaudithook(guard)
sys.argv=sys.argv[1:]
runpy.run_path(sys.argv[0],run_name='__main__')
"""
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-I",
            "-c",
            program,
            "tools/prepare_notebook.py",
            "remote",
            "notebooks/ideogram.ipynb",
            json.dumps({"run_id": "fixture", "phase": "execute"}),
            str(out),
        ],
        cwd=clean,
        env={"HOME": str(home), "TMPDIR": str(tmp_path)},
        timeout=60,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout)["output"] == "ideogram.remote.ipynb"
    assert not scan_file(out / "ideogram.remote.ipynb", out)
    assert not list(tmp_path.rglob("privacy-profile.json"))
