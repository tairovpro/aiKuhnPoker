"""Mission 03 analysis: paired differences and 2x2x2 factorial effects.

Uses the raw benchmark directories ``<bench>/p3-<name>-<field>`` written by
``run_field_benchmark.py`` (``results.json``: our bb/100 per seed, overall and
per table size). Every comparison is paired by seed, as preregistered in
docs/MISSION_03_DECISION_LOG.md (M3-D7):

* configuration vs control: per-seed difference, mean, SE = SD/sqrt(n) and a
  95% t interval, per field; pooled over fields as the equal-weight mean of
  field means with SE = sqrt(sum of squared field SEs) / number of fields;
* factorial (configurations F000..F111, F000 = the base): per seed, main
  effects (mean of the four high runs minus the four low runs) and two- and
  three-way interactions (+/-1 contrast coding, divided by 4), then mean and
  SE over seeds. Effects are reported separately; nothing assumes additivity.

    python tools/factorial.py --bench .work/bench-runs --control A2 \
        --configs E1 E2 H1 H2 F100 ... --fields value stations ... \
        [--base H2] [--size all|2|6|9] [--csv OUT.csv]
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import statistics
from pathlib import Path

T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
       8: 2.306, 9: 2.262, 10: 2.228, 12: 2.179, 15: 2.131, 19: 2.093,
       20: 2.086, 30: 2.042}
CODES = ["".join(bits) for bits in itertools.product("01", repeat=3)]
EFFECTS = {  # name -> sign function of (b, r, c) in {-1, +1}
    "bet threshold (B)": lambda b, r, c: b,
    "raise threshold (R)": lambda b, r, c: r,
    "raise cap (C)": lambda b, r, c: c,
    "B x R": lambda b, r, c: b * r,
    "B x C": lambda b, r, c: b * c,
    "R x C": lambda b, r, c: r * c,
    "B x R x C": lambda b, r, c: b * r * c,
}


def t95(df: int) -> float:
    return T95[max(k for k in T95 if k <= df)] if df >= 1 else float("nan")


PREFIX = "p3"


def load(bench: Path, name: str, field: str, size: str) -> dict[int, float]:
    raw = json.loads((bench / f"{PREFIX}-{name}-{field}" / "results.json").read_text(
        encoding="utf-8"))
    out = {}
    for r in raw:
        me = next(a for a in r["agents"] if a["team"] == r["our_team"])
        out[r["seed"]] = (
            me["bb_per_100"] if size == "all" else me["sizes"][size]["bb_per_100"]
        )
    return out


def summarize(values: list[float]) -> tuple[float, float]:
    mean = statistics.fmean(values)
    se = statistics.stdev(values) / math.sqrt(len(values)) if len(values) > 1 else 0
    return mean, se


def fmt(mean: float, se: float, n: int) -> str:
    half = t95(n - 1) * se
    flag = " *" if mean - 2 * se > 0 else " -" if mean + 2 * se < 0 else ""
    return f"{mean:+.2f} ± {se:.2f} [{mean - half:+.1f}, {mean + half:+.1f}]{flag}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--bench", type=Path, default=Path(".work/bench-runs"))
    parser.add_argument("--control", default="A2")
    parser.add_argument("--configs", nargs="+", required=True)
    parser.add_argument("--fields", nargs="+", required=True)
    parser.add_argument("--base", default="H2", help="the F000 configuration")
    parser.add_argument("--size", default="all", choices=["all", "2", "6", "9"])
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--prefix", default="p3", help="run prefix: p3, p3c, p3b9")
    args = parser.parse_args()
    global PREFIX
    PREFIX = args.prefix

    rows = []
    print(f"## Paired difference against {args.control} (bb/100, size {args.size})")
    print("`*` above +2 SE, `-` below -2 SE; brackets: 95% t interval.\n")
    print("| Config | " + " | ".join(args.fields) + " | pooled |")
    print("| :--- | " + " | ".join("---:" for _ in args.fields) + " | ---: |")
    for config in args.configs:
        cells, means, ses = [], [], []
        for field in args.fields:
            try:
                control = load(args.bench, args.control, field, args.size)
                cand = load(args.bench, config, field, args.size)
            except FileNotFoundError:
                cells.append("n/a")
                continue
            seeds = sorted(set(control) & set(cand))
            diffs = [cand[s] - control[s] for s in seeds]
            mean, se = summarize(diffs)
            means.append(mean)
            ses.append(se)
            cells.append(fmt(mean, se, len(diffs)))
            rows.append({"config": config, "field": field, "size": args.size,
                         "n": len(diffs), "diff": round(mean, 3), "se": round(se, 3)})
        if means:
            pooled = statistics.fmean(means)
            pse = math.sqrt(sum(s * s for s in ses)) / len(ses)
            cells.append(f"{pooled:+.2f} ± {pse:.2f}")
            rows.append({"config": config, "field": "pooled", "size": args.size,
                         "n": len(means), "diff": round(pooled, 3),
                         "se": round(pse, 3)})
        print(f"| {config} | " + " | ".join(cells) + " |")

    names = {code: (args.base if code == "000" else f"F{code}") for code in CODES}
    print(f"\n## Factorial effects (bb/100, size {args.size}; +/-1 coding / 4)\n")
    print("| Effect | " + " | ".join(args.fields) + " |")
    print("| :--- | " + " | ".join("---:" for _ in args.fields) + " |")
    per_field = {}
    for field in args.fields:
        try:
            runs = {code: load(args.bench, names[code], field, args.size)
                    for code in CODES}
        except FileNotFoundError:
            continue
        seeds = sorted(set.intersection(*(set(v) for v in runs.values())))
        per_field[field] = {}
        for effect, sign in EFFECTS.items():
            values = []
            for s in seeds:
                total = 0.0
                for code in CODES:
                    b, r, c = (1 if bit == "1" else -1 for bit in code)
                    total += sign(b, r, c) * runs[code][s]
                values.append(total / 4)
            per_field[field][effect] = (*summarize(values), len(values))
    for effect in EFFECTS:
        cells = []
        for field in args.fields:
            if field in per_field:
                mean, se, n = per_field[field][effect]
                cells.append(fmt(mean, se, n))
                rows.append({"config": effect, "field": field, "size": args.size,
                             "n": n, "diff": round(mean, 3), "se": round(se, 3)})
            else:
                cells.append("n/a")
        print(f"| {effect} | " + " | ".join(cells) + " |")
    if args.csv:
        new = not args.csv.exists()
        with args.csv.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            if new:
                writer.writeheader()
            writer.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
