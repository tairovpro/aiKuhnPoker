"""One row per benchmark run: net chips, bb/100 (overall and per table size),
faults and act() latency of our agent.

    python tools/summarize_runs.py --bench .work/bench-runs --prefix p3c \
        --csv benchmarks/mission03/confirmation_runs.csv

Runs are the directories ``<prefix>-<config>-<field>``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path


def pct(values: list[float], q: float) -> float:
    return values[max(1, math.ceil(q / 100 * len(values))) - 1] if values else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--bench", type=Path, default=Path(".work/bench-runs"))
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for raw in sorted(args.bench.glob(f"{args.prefix}-*")):
        results = raw / "results.json"
        if not results.exists():
            continue
        _, config, field = raw.name.split("-", 2)
        data = json.loads(results.read_text(encoding="utf-8"))
        ours = [
            next(a for a in r["agents"] if a["team"] == r["our_team"]) for r in data
        ]
        hands = sum(a["hands"] for a in ours)
        chips = sum(a["chips"] for a in ours)
        row = {
            "config": config,
            "field": field,
            "seeds": len(ours),
            "hands": hands,
            "net_chips": chips,
            "bb_per_100": round(50 * chips / hands, 2),
        }
        for size in ("2", "6", "9"):
            h = sum(a["sizes"].get(size, {}).get("hands", 0) for a in ours)
            c = sum(a["sizes"].get(size, {}).get("chips", 0) for a in ours)
            row[f"bb_per_100_{size}"] = round(50 * c / h, 2) if h else ""
        row["faults"] = sum(a["timeouts"] + a["invalid_actions"] + a["crashes"]
                            for a in ours)
        latency = []
        for path in (raw / "runs").glob("seed-*/djmm_latency.csv"):
            with path.open(encoding="utf-8") as f:
                latency += [int(x["latency_ns"]) / 1e6 for x in csv.DictReader(f)]
        latency.sort()
        for q in (50, 95, 99):
            row[f"p{q}_ms"] = round(pct(latency, q), 2)
        row["max_ms"] = round(latency[-1], 2) if latency else 0
        rows.append(row)
    with args.csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} runs -> {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
