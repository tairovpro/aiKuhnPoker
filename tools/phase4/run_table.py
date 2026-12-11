"""Per-run summary of Phase 4 benchmark runs (one row per run directory).

Run directories are named ``<prefix>-<label>-<field>`` (labels may contain
dashes). For each: seeds, hands, net chips, bb/100 overall and per table
size, faults, decision latency percentiles, the agent commit and overrides.

    python tools/phase4/run_table.py --bench .work/bench-runs --prefix p4 --csv OUT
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", type=Path, required=True)
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--csv", type=Path, required=True)
    args = ap.parse_args()
    rows = []
    for raw in sorted(args.bench.glob(f"{args.prefix}-*")):
        if not (raw / "results.json").exists():
            continue
        name = raw.name[len(args.prefix) + 1 :]
        label, field = name.rsplit("-", 1) if "-" in name else (name, "replica")
        data = json.loads((raw / "results.json").read_text(encoding="utf-8"))
        env = json.loads((raw / "environment.json").read_text(encoding="utf-8"))
        ours = [
            next(a for a in r["agents"] if a["team"] == r["our_team"]) for r in data
        ]
        hands = sum(a["hands"] for a in ours)
        chips = sum(a["chips"] for a in ours)
        row = {
            "label": label,
            "field": field,
            "seeds": " ".join(str(r["seed"]) for r in data),
            "agent_commit": env["agent_commit"][:12],
            "overrides": env.get("overrides", ""),
            "hands": hands,
            "net_chips": chips,
            "bb_per_100": round(50 * chips / hands, 2),
        }
        for size in ("2", "6", "9"):
            h = sum(a["sizes"].get(size, {}).get("hands", 0) for a in ours)
            c = sum(a["sizes"].get(size, {}).get("chips", 0) for a in ours)
            row[f"bb_per_100_{size}"] = round(50 * c / h, 2) if h else ""
        row["faults"] = sum(
            a["timeouts"] + a["invalid_actions"] + a["crashes"] for a in ours
        )
        latency = []
        for path in (raw / "runs").glob("seed-*/djmm_latency.csv"):
            with path.open(encoding="utf-8") as f:
                latency += [int(x["latency_ns"]) / 1e6 for x in csv.DictReader(f)]
        latency.sort()
        row["decisions"] = len(latency)
        for q in (50, 95, 99):
            row[f"p{q}_ms"] = round(pct(latency, q), 2)
        row["max_ms"] = round(latency[-1], 2) if latency else 0.0
        rows.append(row)
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} runs -> {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
