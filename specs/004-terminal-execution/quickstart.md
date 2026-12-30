# Offline validation

After implementation run `.venv/bin/python -B -m pytest -q tests/acceptance/test_terminal_execution.py` from the repository root. Use local synthetic fixtures only. Verify the following independently.

- Double start produces exactly one fake allocation. Empty, completed, stale and unresolved requests produce zero new allocations.
- Wrong nonce prevents inference. Seven verified items leave thirteen eligible. Fake CLI confirms only the owned session disappears.
- Every unauthorized read, write and unlisted path fails. Viewer outage changes zero worker actions. Reconnect replays missing events once.

Record private evidence in .local/004-verification.md. Hosted and real-image acceptance remain separate.
