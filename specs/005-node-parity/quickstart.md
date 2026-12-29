# Offline validation

After implementation run `.venv/bin/python -B -m pytest -q tests/acceptance/test_node_parity.py` from the repository root. Use local synthetic fixtures only. Verify the following independently.

- All unknown pins, incompatible locks and unjustified exceptions are held.
- A changed loader blocks every dependent fixture and zero independent branches.
- Interrupted promotion retains the verified predecessor and all active run digests.

Record private evidence in .local/005-verification.md. Hosted and real-image acceptance remain separate.
