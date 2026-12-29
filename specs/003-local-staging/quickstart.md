# Offline acceptance

From the repository root run `.venv/bin/python -B -m pytest -q tests/contracts/test_inventory.py tests/contracts/test_staged_package.py tests/acceptance/test_staged_run.py` after implementation. Inject fake provider and rclone clients only. Compare transfer logs, independent hashes, failed-promotion recovery and zero provider calls during VM replay. Record private evidence under .local/.
