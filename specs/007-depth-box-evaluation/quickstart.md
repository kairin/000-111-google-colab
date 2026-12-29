# Offline validation

After implementation run `.venv/bin/python -B -m pytest -q tests/acceptance/test_depth_box_evaluation.py` from the repository root. Use local synthetic fixtures only. Verify the following independently.

- Every candidate has an eligibility disposition. Duplicate estimator requests compute once. Held methods never run.
- Two eligible depths and three compatible box methods yield nine rows per region including three controls. Interrupted work resumes without duplicates or false completion.
- A passing placement score cannot satisfy identity. No uncertain, failed or incomplete example is exportable.

Record private evidence in .local/007-verification.md. Hosted and real-image acceptance remain separate.
