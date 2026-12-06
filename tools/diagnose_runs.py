"""Value-extraction diagnostics from benchmark traces (public information only).

Reads the per-seed ``djmm_trace.csv`` (one row per decision of our agent: hand
id, table size, street, action, amount to call, pot, current bet, live
opponents) and ``djmm_hands.csv`` (our chip result per hand, whether the hand
reached showdown, whether we folded) written by ``run_field_benchmark.py``.

One run:  bet frequency when nobody has bet (split by whether a calling
station is still in the hand), responses when facing a bet, bet and raise
sizes, showdown and non-showdown chips, and chips by the last street on which
we acted. Every frequency is printed with its denominator.

Two runs (paired: same seeds and lineup): the hands in which any of our
decisions changed, and the chip difference in those hands grouped by the first
decision that changed. Behavioral counts describe what changed; they do not by
themselves prove why the result changed.

    python tools/diagnose_runs.py RUN [CANDIDATE_RUN] [--sizes 6 9]
"""

from __future__ import annotations

import argparse
import collections
import csv
import statistics
from pathlib import Path

POSTFLOP = ("flop", "turn", "river")


def read_rows(raw: Path, name: str) -> list[dict[str, str]]:
    rows = []
    for path in sorted((raw / "runs").glob(f"seed-*/{name}")):
        seed = path.parent.name
        with path.open(encoding="utf-8") as f:
            rows += [dict(row, seed=seed) for row in csv.DictReader(f)]
    return rows


def kind(action: str) -> str:
    return action.split(":")[0]


def frac(n: int, d: int) -> str:
    return f"{n}/{d} = {n / d:.1%}" if d else f"{n}/0"


def one_run(raw: Path, sizes: set[str]) -> None:
    trace = [r for r in read_rows(raw, "djmm_trace.csv") if r["table_size"] in sizes]
    hands = [r for r in read_rows(raw, "djmm_hands.csv") if r["table_size"] in sizes]
    print(f"## {raw.name} (table sizes {', '.join(sorted(sizes))})")
    if not trace or "pot" not in trace[0]:
        print("trace has no pot column (run made before Mission 03 tooling)")
        return
    unopened = [r for r in trace if r["street"] in POSTFLOP and r["to_call"] == "0"]
    station = [r for r in unopened if "Station" in r["live_opponents"]]
    no_station = [r for r in unopened if "Station" not in r["live_opponents"]]
    for label, rows in (
        ("unopened postflop, all", unopened),
        ("... a calling station still in the hand", station),
        ("... no calling station in the hand", no_station),
    ):
        bets = sum(kind(r["action"]) == "RaiseTo" for r in rows)
        print(f"- bet when nobody has bet, {label}: {frac(bets, len(rows))}")
    facing = [r for r in trace if r["street"] in POSTFLOP and r["to_call"] != "0"]
    counts = collections.Counter(kind(r["action"]) for r in facing)
    total = len(facing)
    print(
        "- facing a postflop bet: "
        + ", ".join(
            f"{k.lower()} {frac(counts[k], total)}" for k in ("Fold", "Call", "RaiseTo")
        )
    )
    sizes_bet = [
        int(r["action"].split(":")[1]) / int(r["pot"])
        for r in unopened
        if kind(r["action"]) == "RaiseTo" and int(r["pot"]) > 0
    ]
    sizes_raise = [
        (int(r["action"].split(":")[1]) - int(r["current_bet"]))
        / (int(r["pot"]) + int(r["to_call"]))
        for r in facing
        if kind(r["action"]) == "RaiseTo"
    ]
    for label, values in (("bet / pot", sizes_bet), ("raise increment / (pot + call)",
                                                      sizes_raise)):
        if values:
            q = statistics.quantiles(values, n=4) if len(values) > 1 else values * 3
            print(
                f"- {label}: n={len(values)}, median {statistics.median(values):.2f}, "
                f"quartiles {q[0]:.2f}-{q[2]:.2f}, max {max(values):.2f}"
            )
    if hands and "showdown" in hands[0]:
        def reached(r):
            return r["showdown"] == "1" and r["we_folded"] == "0"

        at_showdown = [r for r in hands if reached(r)]
        others = [r for r in hands if not reached(r)]
        for label, rows in (("we reached showdown", at_showdown),
                            ("no showdown for us", others)):
            chips = sum(int(r["payout"]) for r in rows)
            print(f"- {label}: {len(rows)} hands, {chips:+d} chips")
    last_street = {}
    for r in trace:
        last_street[(r["seed"], r["hand_id"])] = r["street"]
    by_street = collections.defaultdict(lambda: [0, 0])
    for r in hands:
        street = last_street.get((r["seed"], r["hand_id"]), "no decision")
        by_street[street][0] += 1
        by_street[street][1] += int(r["payout"])
    print("- chips by the last street we acted on: " + ", ".join(
        f"{s} {n} hands {c:+d}" for s, (n, c) in sorted(by_street.items())
    ))


def paired(a: Path, b: Path, sizes: set[str]) -> None:
    print(f"## changed decisions: {a.name} -> {b.name}")

    def per_hand(raw):
        seq = collections.defaultdict(list)
        for r in read_rows(raw, "djmm_trace.csv"):
            if r["table_size"] in sizes:
                seq[(r["seed"], r["hand_id"])].append((r["street"], kind(r["action"])))
        pay = {
            (r["seed"], r["hand_id"]): int(r["payout"])
            for r in read_rows(raw, "djmm_hands.csv")
            if r["table_size"] in sizes
        }
        return seq, pay

    seq_a, pay_a = per_hand(a)
    seq_b, pay_b = per_hand(b)
    if not pay_a or not pay_b:
        print("both runs need djmm_hands.csv")
        return
    groups = collections.defaultdict(lambda: [0, 0])
    changed = 0
    for key in sorted(set(seq_a) | set(seq_b)):
        sa, sb = seq_a.get(key, []), seq_b.get(key, [])
        if sa == sb:
            continue
        changed += 1
        first = next(
            ((x[0], x[1], y[1]) for x, y in zip(sa, sb, strict=False) if x != y),
            ("(length)", str(len(sa)), str(len(sb))),
        )
        groups[first][0] += 1
        groups[first][1] += pay_b.get(key, 0) - pay_a.get(key, 0)
    total_delta = sum(pay_b.values()) - sum(pay_a.values())
    print(
        f"- {changed} hands changed; chips in changed hands "
        f"{sum(d for _, d in groups.values()):+d}, all hands {total_delta:+d}"
    )
    print("| first changed decision | hands | chip difference |")
    print("| :--- | ---: | ---: |")
    for (street, before, after), (n, delta) in sorted(
        groups.items(), key=lambda kv: kv[1][1]
    ):
        print(f"| {street}: {before} -> {after} | {n} | {delta:+d} |")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("--sizes", nargs="+", default=["2", "6", "9"])
    args = parser.parse_args()
    sizes = set(args.sizes)
    one_run(args.run, sizes)
    if args.candidate:
        one_run(args.candidate, sizes)
        paired(args.run, args.candidate, sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
