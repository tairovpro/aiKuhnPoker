"""Paired comparison of two benchmark runs on the same seeds and lineup.

For every seed: our bb/100 in the control run and in the candidate run, overall
and per table size, and the difference (candidate minus control). Both runs
play the same schedule and the same seeded deals, so the per-seed differences
are paired; the summary gives their mean, standard error and a 95% t interval.
Also reports both runs' faults and the latency of our act() calls.

    python tools/paired_compare.py CONTROL_RAW_DIR CANDIDATE_RAW_DIR \
        [--name LABEL] [--csv OUT.csv]

``--csv`` appends one summary row per call (creating the file with a header).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
       8: 2.306, 9: 2.262, 10: 2.228, 12: 2.179, 15: 2.131, 20: 2.086,
       30: 2.042}


def t95(df: int) -> float:
    return T95[max(k for k in T95 if k <= df)] if df >= 1 else float("nan")


def load(raw: Path) -> tuple[dict, dict[int, dict]]:
    env = json.loads((raw / "environment.json").read_text(encoding="utf-8"))
    results = json.loads((raw / "results.json").read_text(encoding="utf-8"))
    ours = {}
    for r in results:
        me = next(a for a in r["agents"] if a["team"] == r["our_team"])
        ours[r["seed"]] = me
    return env, ours


def latency_ms(raw: Path) -> list[float]:
    values = []
    for path in sorted((raw / "runs").glob("seed-*/djmm_latency.csv")):
        with path.open(encoding="utf-8") as f:
            values += [int(row["latency_ns"]) / 1e6 for row in csv.DictReader(f)]
    return sorted(values)


def pct(values: list[float], q: float) -> float:
    return values[max(1, math.ceil(q / 100 * len(values))) - 1] if values else 0.0


def summary(diffs: list[float]) -> tuple[float, float, float, float]:
    mean = statistics.fmean(diffs)
    se = statistics.stdev(diffs) / math.sqrt(len(diffs)) if len(diffs) > 1 else 0.0
    half = t95(len(diffs) - 1) * se
    return mean, se, mean - half, mean + half


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("control", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--name", default="")
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()

    env_a, a = load(args.control)
    env_b, b = load(args.candidate)
    if env_a["lineup_spec"] != env_b["lineup_spec"] or sorted(a) != sorted(b):
        raise SystemExit("runs differ in lineup or seeds: not a paired comparison")
    seeds = sorted(a)
    sizes = sorted(a[seeds[0]]["sizes"], key=int)

    print(
        f"control {env_a['agent_commit'][:7]} vs candidate "
        f"{env_b['agent_commit'][:7]}, lineup {env_a['lineup']}, seeds "
        f"{seeds[0]}-{seeds[-1]} ({len(seeds)})"
    )
    print("| Seed | Control | Candidate | Diff | "
          + " | ".join(f"Diff {s}-seat" for s in sizes) + " |")
    print("| ---: | ---: | ---: | ---: | " + " | ".join("---:" for _ in sizes) + " |")
    overall, per_size = [], {s: [] for s in sizes}
    for seed in seeds:
        d = b[seed]["bb_per_100"] - a[seed]["bb_per_100"]
        overall.append(d)
        cells = []
        for s in sizes:
            ds = b[seed]["sizes"][s]["bb_per_100"] - a[seed]["sizes"][s]["bb_per_100"]
            per_size[s].append(ds)
            cells.append(f"{ds:+.2f}")
        print(
            f"| {seed} | {a[seed]['bb_per_100']:+.2f} | {b[seed]['bb_per_100']:+.2f} "
            f"| {d:+.2f} | " + " | ".join(cells) + " |"
        )

    row = {
        "name": args.name,
        "lineup": env_a["lineup"],
        "control": env_a["agent_commit"][:7],
        "candidate": env_b["agent_commit"][:7],
        "seeds": len(seeds),
    }
    for label, diffs in [("all", overall)] + [(s, per_size[s]) for s in sizes]:
        mean, se, lo, hi = summary(diffs)
        print(
            f"{label:>4}: mean diff {mean:+.2f} bb/100, SE {se:.2f}, "
            f"95% CI [{lo:+.2f}, {hi:+.2f}]"
        )
        row[f"diff_{label}"] = round(mean, 2)
        row[f"se_{label}"] = round(se, 2)
    runs_by_tag = (("control", a, args.control), ("candidate", b, args.candidate))
    for tag, runs, raw in runs_by_tag:
        pooled = statistics.fmean(r["bb_per_100"] for r in runs.values())
        faults = [sum(r[k] for r in runs.values())
                  for k in ("timeouts", "invalid_actions", "crashes")]
        lat = latency_ms(raw)
        print(
            f"{tag}: mean {pooled:+.2f} bb/100; faults {faults[0]}/{faults[1]}/"
            f"{faults[2]}; act() ms p50 {pct(lat, 50):.2f} p95 {pct(lat, 95):.2f} "
            f"p99 {pct(lat, 99):.2f} max {lat[-1] if lat else 0:.2f}"
        )
        row[f"{tag}_bb_per_100"] = round(pooled, 2)
        row[f"{tag}_faults"] = sum(faults)
        row[f"{tag}_p50_ms"] = round(pct(lat, 50), 2)
        row[f"{tag}_p95_ms"] = round(pct(lat, 95), 2)
        row[f"{tag}_p99_ms"] = round(pct(lat, 99), 2)
        row[f"{tag}_max_ms"] = round(lat[-1], 2) if lat else 0
    if args.csv:
        new = not args.csv.exists()
        with args.csv.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(row))
            if new:
                writer.writeheader()
            writer.writerow(row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
