"""Summarize matched measurements. This module never launches devices."""

import json
import math
import sys
from collections import Counter


def summarize(trials):
    if not trials:
        raise ValueError("missing trials")
    groups = Counter()
    report = []
    for trial in trials:
        rows = trial["items"]
        if (
            len(rows) < 6
            or [r["item"] for r in rows] != [r["item"] for r in trials[0]["items"]]
            or any(
                not trial[k] or trial[k] != trials[0][k]
                for k in ("input_digest", "devices", "settings_digest")
            )
        ):
            raise ValueError("unmatched trial")
        groups[trial["mode"], trial["temperature"]] += 1
        stages = []
        for row in rows:
            values = [
                row[k]
                for k in (
                    "started",
                    "prepared",
                    "sampling",
                    "finished",
                    "transfer",
                    "peak_bytes",
                )
            ]
            if not all(
                type(n) in (int, float) and math.isfinite(n) and n >= 0 for n in values
            ) or values[:4] != sorted(values[:4]):
                raise ValueError("invalid timing")
            stages.append(
                {
                    "item": row["item"],
                    "prepare": values[1] - values[0],
                    "generate": values[3] - values[2],
                    "transfer": values[4],
                    "peak_bytes": values[5],
                    "failure": row["failure"],
                    "review": row["review"],
                }
            )
        elapsed = max(r["finished"] for r in rows) - min(r["started"] for r in rows)
        idle = elapsed - sum(r["generate"] for r in stages)
        if idle < 0:
            raise ValueError("invalid generation timing")
        report.append(
            {
                "mode": trial["mode"],
                "temperature": trial["temperature"],
                "elapsed": elapsed,
                "idle": idle,
                "overlap_observed": rows[1]["started"] < rows[0]["finished"],
                "stages": stages,
            }
        )
    if groups != Counter(
        {
            (mode, temp): 3
            for mode in ("sequential", "overlap")
            for temp in ("cold", "warm")
        }
    ):
        raise ValueError("require three matched trials per mode and temperature")
    return {
        "devices": trials[0]["devices"],
        "inputs": trials[0]["input_digest"],
        "trials": report,
    }


if __name__ == "__main__":
    print(json.dumps(summarize(json.load(sys.stdin)), allow_nan=False))
