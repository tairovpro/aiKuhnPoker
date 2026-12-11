"""Paired comparison of benchmark runs against a reference run.

For each candidate run directory (written by benchmarks/run_field_benchmark.py)
and the reference run on the same seeds and field: our bb/100 per seed (all
hands, which weights 2-, 6- and 9-seat tables equally, and per table size),
the per-seed differences, their mean and standard error (seeds are the
independent units), z = mean / SE, faults and decision latency.

    python tools/phase4/paired.py REF_RAW CAND_RAW [CAND_RAW ...] [--csv OUT]
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path


def load(raw: Path) -> dict:
    out = {}
    for r in json.loads((raw / "results.json").read_text(encoding="utf-8")):
        me = next(a for a in r["agents"] if a["team"] == r["our_team"])
        out[r["seed"]] = {
            "all": me["bb_per_100"],
            **{k: v["bb_per_100"] for k, v in me["sizes"].items()},
            "faults": me["timeouts"] + me["invalid_actions"] + me["crashes"],
        }
    return out


def latency(raw: Path) -> tuple[float, float]:
    values = []
    for path in (raw / "runs").glob("seed-*/djmm_latency.csv"):
        with path.open(encoding="utf-8") as f:
            values += [int(row["latency_ns"]) / 1e6 for row in csv.DictReader(f)]
    if not values:
        return float("nan"), float("nan")
    values.sort()
    return values[int(0.99 * (len(values) - 1))], values[-1]


def stats(diffs: list[float]) -> tuple[float, float, float]:
    mean = statistics.fmean(diffs)
    se = statistics.stdev(diffs) / len(diffs) ** 0.5 if len(diffs) > 1 else float("nan")
    return mean, se, (mean / se if se and se == se and se > 0 else float("nan"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ref", type=Path)
    ap.add_argument("cands", type=Path, nargs="+")
    ap.add_argument("--csv", type=Path)
    args = ap.parse_args()
    ref = load(args.ref)
    rows = []
    for cand_dir in args.cands:
        if not (cand_dir / "results.json").exists():
            print(f"{cand_dir.name}: not finished")
            continue
        cand = load(cand_dir)
        seeds = sorted(set(ref) & set(cand))
        row = {
            "candidate": cand_dir.name,
            "reference": args.ref.name,
            "seeds": len(seeds),
        }
        for key in ("all", "2", "6", "9"):
            d = [cand[s][key] - ref[s][key] for s in seeds]
            m, se, z = stats(d)
            row[f"d_{key}"], row[f"se_{key}"], row[f"z_{key}"] = m, se, z
        row["cand_all"] = statistics.fmean(cand[s]["all"] for s in seeds)
        row["ref_all"] = statistics.fmean(ref[s]["all"] for s in seeds)
        row["faults"] = sum(cand[s]["faults"] for s in seeds)
        row["p99_ms"], row["max_ms"] = latency(cand_dir)
        rows.append(row)
        print(
            f"{row['candidate']:<22} n={row['seeds']:>2} all {row['d_all']:+7.2f} ± "
            f"{row['se_all']:5.2f} (z {row['z_all']:+5.2f}) | 2 {row['d_2']:+7.2f} | "
            f"6 {row['d_6']:+7.2f} ± {row['se_6']:5.2f} | 9 {row['d_9']:+7.2f} ± "
            f"{row['se_9']:5.2f} | level {row['cand_all']:+7.2f} vs "
            f"{row['ref_all']:+7.2f}"
            f" | faults {row['faults']} p99 {row['p99_ms']:.1f} max {row['max_ms']:.1f}"
        )
    if args.csv and rows:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            for row in rows:
                w.writerow(
                    {
                        k: round(v, 3) if isinstance(v, float) else v
                        for k, v in row.items()
                    }
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
