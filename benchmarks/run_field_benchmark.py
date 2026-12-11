"""Reproducible benchmark: DJMM agent vs. a field of nine opponents.

For every master seed this runs the *official* AIPokerArena table tournament
(``arena.tournament.run_table_tournament`` + ``arena.tournament.report``), the
same code path as ``scripts/run_tournament.py``, with:

* nine opponents chosen by ``--lineup``: by default the nine seeded random
  submissions from ``examples/holdem_random_tournament`` in the arena checkout,
  or a mix that includes the synthetic profiles of
  ``benchmarks/synthetic_opponents.py`` (see ``LINEUPS``), and
* our submission, exported from a *committed* git revision with
  ``git archive`` (exactly what a grader would load from the repository).

Our agent is wrapped in a transparent proxy that forwards every attribute
(``act``, ``new_match``, ``new_hand``, ``hand_finished``, ...) and only records
the wall-clock latency of ``act`` and the action it returned (a per-decision
trace, used to show that a change did not alter any decision). Raw arena
output (replays with hidden cards, dashboards, per-seed reports, traces) is
written under ``--raw-dir`` and must stay out of the repository; compact
CSV/Markdown results go to ``--results``.

Run it with the Python interpreter of an environment where the arena package is
installed (for example the arena checkout's ``.venv``)::

    python benchmarks/run_field_benchmark.py --arena PATH/TO/AIPokerArena \
        --rev HEAD --seeds 1 2 3 4 5 6 7 8 9 10 --hands 1000 --rounds 6 \
        --raw-dir .work/bench-runs/baseline --results benchmarks/baseline --jobs 5

Every seed is played in its own fresh process. The tournament itself is
deterministic for a given arena commit, seed, and agent code, so results are
reproducible unless an action exceeds the deadline (Windows measures timeouts
after the fact, so a slow machine can change outcomes; latency is reported).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

OUR_DIRNAME = "djmm"
FIELD_SUBDIR = Path("examples") / "holdem_random_tournament"
STREETS = ("preflop", "flop", "turn", "river")
SYNTHETIC_SOURCE = Path(__file__).with_name("synthetic_opponents.py")
CLONE_SOURCE = Path(__file__).with_name("clone_opponent.py")
SYNTHETIC_PROFILES = ("station", "bluffer", "tag", "maniac", "nit")
# Nine opponents each. "rNN" is the arena's random agent random_NN_*;
# "profile:count" adds that many synthetic opponents of one profile.
LINEUPS = {
    "random": "r01,r02,r03,r04,r05,r06,r07,r08,r09",  # the Phase 1 field
    "synthetic": "station:2,bluffer:2,tag:2,maniac:2,nit:1",
    "bluffers": "r07,r08,bluffer:4,maniac:2,station:1",
    "value": "tag:4,nit:3,station:2",
    "mixed": "r02,r05,r07,station:2,bluffer:2,tag:1,maniac:1",
    "stations": "station:9",  # all calling stations (Mission 03)
    # final evaluation only (with fresh seeds); never used for tuning
    "holdout": "r01,r06,r09,bluffer:2,tag:2,nit:1,station:1",
    "holdout2": "r03,r04,r08,maniac:2,station:2,nit:1,tag:1",
}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=True
    )
    return done.stdout.decode("utf-8").strip()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_revision(repo: Path, rev: str, destination: Path) -> str:
    """Export all files tracked at ``rev`` into ``destination`` (fresh)."""
    commit = _git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}")
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", commit],
        capture_output=True,
        check=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(destination, filter="data")
    return commit


def stage_clones(spec_path: Path, field_root: Path) -> list[str]:
    """Stage replay-calibrated opponents (benchmarks/clone_opponent.py).

    ``spec_path`` is a JSON list of {"folder", "team", "model"}; "model" is a
    model file written by tools/phase4/replay_analysis.py (relative paths are
    read from the spec's directory). Folder and team names let a field repeat
    an official tournament's seating order exactly."""
    source = CLONE_SOURCE.read_text(encoding="utf-8")
    folders = []
    for entry in json.loads(spec_path.read_text(encoding="utf-8")):
        model_path = spec_path.parent / entry["model"]
        model = json.loads(model_path.read_text(encoding="utf-8"))
        folder = field_root / entry["folder"]
        folder.mkdir()
        (folder / "agent.py").write_text(
            source + "\nMODEL = " + json.dumps(model) + "\n", encoding="utf-8"
        )
        metadata = {
            "team": entry["team"],
            "agent_name": f"clone {model.get('alias', '')}",
            "game": "holdem",
            "version": "1",
        }
        (folder / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
        folders.append(entry["folder"])
    return folders


def stage_lineup(arena_root: Path, spec: str, field_root: Path) -> list[str]:
    """Copy the opponents named by ``spec`` into ``field_root``; return folders."""
    randoms = sorted(p for p in (arena_root / FIELD_SUBDIR).iterdir() if p.is_dir())
    source = SYNTHETIC_SOURCE.read_text(encoding="utf-8")
    folders, counts = [], {}
    for token in (t.strip() for t in spec.split(",") if t.strip()):
        if token == "none":
            continue
        if token[0] == "r" and token[1:].isdigit():
            match = [p for p in randoms if p.name.startswith(f"random_{token[1:]}_")]
            if len(match) != 1:
                raise ValueError(f"no single random agent for {token!r}")
            shutil.copytree(match[0], field_root / match[0].name)
            folders.append(match[0].name)
            continue
        profile, _, count = token.partition(":")
        if profile not in SYNTHETIC_PROFILES:
            raise ValueError(f"unknown opponent {token!r}")
        for _ in range(int(count or 1)):
            counts[profile] = counts.get(profile, 0) + 1
            name = f"syn_{profile}_{counts[profile]}"
            folder = field_root / name
            folder.mkdir()
            (folder / "agent.py").write_text(
                source + f'\nPROFILE = "{profile}"\n', encoding="utf-8"
            )
            metadata = {
                "team": f"Synthetic {profile.title()} {counts[profile]}",
                "agent_name": name,
                "game": "holdem",
                "version": "1",
            }
            (folder / "metadata.json").write_text(
                json.dumps(metadata), encoding="utf-8"
            )
            folders.append(name)
    return folders


def apply_overrides(staged: Path, overrides: list[str]) -> list[str]:
    """Rewrite module constants in the staged copy of our agent only.

    Each override is `FILE:NAME=VALUE`; the line `NAME = ...` must appear
    exactly once at the start of a line in FILE. The repository is untouched;
    the applied overrides are listed in BENCHMARK_OVERRIDES.txt.
    """
    applied = []
    for item in overrides:
        target, _, assignment = item.partition(":")
        name, _, value = assignment.partition("=")
        path = staged / target
        text = path.read_text(encoding="utf-8")
        pattern = re.compile(rf"^{re.escape(name.strip())} = .*$", re.MULTILINE)
        if len(pattern.findall(text)) != 1:
            raise ValueError(f"override {item!r}: need exactly one '{name} = ' line")
        line = f"{name.strip()} = {value.strip()}  # benchmark override"
        start, end = pattern.search(text).span()
        path.write_text(text[:start] + line + text[end:], encoding="utf-8")
        applied.append(f"{target}:{name.strip()}={value.strip()}")
    (staged / "BENCHMARK_OVERRIDES.txt").write_text(
        "\n".join(applied) + "\n", encoding="utf-8"
    )
    return applied


def percentile(sorted_values: list[float], q: float) -> float:
    """Nearest-rank percentile of an already sorted, nonempty list."""
    rank = max(1, math.ceil(q / 100 * len(sorted_values)))
    return sorted_values[rank - 1]


def action_key(action: object) -> str:
    if action is None:
        return "error"
    amount = getattr(action, "amount", None)
    name = type(action).__name__
    return name if amount is None else f"{name}:{amount}"


class TimedAgent:
    """Transparent proxy: forwards everything, records ``act`` latency and the
    action returned, and our chip result of every finished hand (public
    HandResult payouts), so decision changes can be tied to chips."""

    def __init__(self, inner: object, sink: list, trace: list, hands: list) -> None:
        self._inner = inner
        self._sink = sink
        self._trace = trace
        self._hands = hands
        self._me = None

    def new_hand(self, observation):  # type: ignore[no-untyped-def]
        self._me = observation.player_id
        hook = getattr(self._inner, "new_hand", None)
        if callable(hook):
            hook(observation)

    def hand_finished(self, result):  # type: ignore[no-untyped-def]
        if self._me in result.players:
            folded = any(
                e.player_id == self._me and type(e.action).__name__ == "Fold"
                for e in result.action_history
            )
            self._hands.append(
                (
                    result.hand_id,
                    len(result.players),
                    result.payout_for(self._me),
                    int(result.showdown),
                    int(folded),
                )
            )
        hook = getattr(self._inner, "hand_finished", None)
        if callable(hook):
            hook(result)

    def act(self, observation, legal_actions):  # type: ignore[no-untyped-def]
        started = time.perf_counter_ns()
        action = None
        try:
            action = self._inner.act(observation, legal_actions)  # type: ignore[attr-defined]
            return action
        finally:
            size = len(observation.players)
            self._sink.append(
                (size, observation.street, time.perf_counter_ns() - started)
            )
            live = [
                p.player_id
                for p in observation.players
                if p.seat != observation.seat and not p.folded
            ]
            self._trace.append(
                (
                    observation.hand_id,
                    size,
                    observation.street,
                    action_key(action),
                    observation.amount_to_call,
                    observation.pot,
                    observation.current_bet,
                    ";".join(live),
                )
            )

    def __getattr__(self, name: str):  # type: ignore[no-untyped-def]
        return getattr(self._inner, name)


# --------------------------------------------------------------------------
# one seed (runs in a fresh worker process)
# --------------------------------------------------------------------------
def run_seed(job: dict) -> dict:
    from arena.submissions import load_submission
    from arena.tournament import run_table_tournament
    from arena.tournament.report import build_report, write_report

    field_root = Path(job["field_root"])
    out = Path(job["out"])
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    # Same discovery order and team naming as scripts/run_tournament.py.
    paths = sorted(
        p
        for p in field_root.iterdir()
        if p.is_dir() and not p.name.startswith(".") and p.name != "__pycache__"
    )
    latencies: list[tuple[int, str, int]] = []
    trace: list[tuple] = []
    hand_results: list[tuple] = []
    factories, source_files, metadata_by_team = {}, {}, {}
    our_team = None
    for path in paths:
        loaded = load_submission(path)
        team = loaded.metadata["team"].strip()
        if path.name == job.get("our_dirname", OUR_DIRNAME):
            our_team = team

            def factory(path=path):  # type: ignore[no-untyped-def]
                return TimedAgent(
                    load_submission(path).agent, latencies, trace, hand_results
                )
        else:

            def factory(path=path):  # type: ignore[no-untyped-def]
                return load_submission(path).agent

        factories[team] = factory
        source_files[team] = str(path / "agent.py")
        metadata_by_team[team] = loaded.metadata
    assert our_team is not None, "our submission was not staged"

    started = time.perf_counter()
    tournament = run_table_tournament(
        factories,
        hands_per_matchup=job["hands"],
        rounds=job["rounds"],
        table_sizes=tuple(job["sizes"]),
        seed=job["seed"],
        action_timeout_seconds=job["timeout_ms"] / 1000,
        replay_dir=out / "replays",
    )
    elapsed = time.perf_counter() - started
    report = build_report(
        tournament,
        out / "replays",
        source_files,
        metadata_by_team,
        timeout_ms=job["timeout_ms"],
    )
    write_report(report, out)

    with (out / "djmm_latency.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["table_size", "street", "latency_ns"])
        writer.writerows(latencies)
    with (out / "djmm_trace.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "hand_id",
                "table_size",
                "street",
                "action",
                "to_call",
                "pot",
                "current_bet",
                "live_opponents",
            ]
        )
        writer.writerows(trace)
    with (out / "djmm_hands.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["hand_id", "table_size", "payout", "showdown", "we_folded"]
        )
        writer.writerows(hand_results)
    if not job["keep_replays"]:
        shutil.rmtree(out / "replays")

    agents = [
        {
            "team": a["team"],
            "rank": a["rank"],
            "hands": a["hands"],
            "chips": a["chips"],
            "bb_per_100": a["bb_per_100"],
            "se_bb_per_100": a["standard_error_per_100"] / 2,
            "sizes": {
                size: {
                    "hands": v["hands"],
                    "chips": v["chips"],
                    "bb_per_100": v["bb_per_100"],
                }
                for size, v in a["table_sizes"].items()
            },
            "actions": a["actions"],
            "showdowns": a["showdowns"],
            "timeouts": a["timeouts"],
            "invalid_actions": a["invalid_actions"],
            "crashes": a["crashes"],
        }
        for a in report["agents"]
    ]
    return {
        "seed": job["seed"],
        "our_team": our_team,
        "agents": agents,
        "hands_per_size": report["hands_per_size"],
        "total_hands": report["total_hands"],
        "elapsed_s": elapsed,
        "latencies": latencies,
    }


# --------------------------------------------------------------------------
# aggregation
# --------------------------------------------------------------------------
def _fmt(value: float, digits: int = 2) -> str:
    return f"{value:+.{digits}f}"


def write_results(results: list[dict], env: dict, args, out_dir: Path) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    results = sorted(results, key=lambda r: r["seed"])
    team = results[0]["our_team"]
    sizes = [str(s) for s in args.sizes]

    # ---- per seed, our agent -------------------------------------------------
    by_seed_rows = []
    for r in results:
        me = next(a for a in r["agents"] if a["team"] == team)
        by_seed_rows.append(
            {
                "seed": r["seed"],
                "rank": me["rank"],
                "field_size": len(r["agents"]),
                "hands": me["hands"],
                "chips": me["chips"],
                "bb_per_100": round(me["bb_per_100"], 3),
                "se_bb_per_100": round(me["se_bb_per_100"], 3),
                **{
                    f"bb_per_100_{s}": round(me["sizes"][s]["bb_per_100"], 3)
                    for s in sizes
                },
                **{f"chips_{s}": me["sizes"][s]["chips"] for s in sizes},
                "timeouts": me["timeouts"],
                "invalid_actions": me["invalid_actions"],
                "crashes": me["crashes"],
                "fold": me["actions"].get("fold", 0),
                "check": me["actions"].get("check", 0),
                "call": me["actions"].get("call", 0),
                "raise_to": me["actions"].get("raise_to", 0),
                "showdowns": me["showdowns"],
                "runtime_s": round(r["elapsed_s"], 1),
            }
        )
    with (out_dir / "results_by_seed.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(by_seed_rows[0]))
        writer.writeheader()
        writer.writerows(by_seed_rows)

    # ---- whole field, pooled over seeds -----------------------------------------
    pooled: dict[str, dict] = {}
    for r in results:
        for a in r["agents"]:
            row = pooled.setdefault(
                a["team"],
                {"hands": 0, "chips": 0, "faults": 0, "per_seed": [], **{
                    f"h{s}": 0 for s in sizes}, **{f"c{s}": 0 for s in sizes}},
            )
            row["hands"] += a["hands"]
            row["chips"] += a["chips"]
            row["faults"] += a["timeouts"] + a["invalid_actions"] + a["crashes"]
            row["per_seed"].append(a["bb_per_100"])
            for s in sizes:
                row[f"h{s}"] += a["sizes"][s]["hands"]
                row[f"c{s}"] += a["sizes"][s]["chips"]
    field_rows = []
    for name, row in pooled.items():
        per_seed = row["per_seed"]
        field_rows.append(
            {
                "team": name,
                "seeds": len(per_seed),
                "hands": row["hands"],
                "chips": row["chips"],
                "bb_per_100": round(50 * row["chips"] / row["hands"], 3),
                "seed_sd_bb_per_100": round(statistics.stdev(per_seed), 3)
                if len(per_seed) > 1
                else "",
                **{
                    f"bb_per_100_{s}": round(50 * row[f"c{s}"] / row[f"h{s}"], 3)
                    for s in sizes
                },
                "faults": row["faults"],
                "seeds_ranked_first": sum(
                    1
                    for r in results
                    if next(a for a in r["agents"] if a["team"] == name)["rank"] == 1
                ),
            }
        )
    field_rows.sort(key=lambda row: -row["bb_per_100"])
    with (out_dir / "field_pooled.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(field_rows[0]))
        writer.writeheader()
        writer.writerows(field_rows)

    # ---- latency ------------------------------------------------------------------
    groups: dict[tuple[str, str], list[float]] = {}
    for r in results:
        for size, street, ns in r["latencies"]:
            ms = ns / 1e6
            groups.setdefault((str(size), street), []).append(ms)
            groups.setdefault((str(size), "all"), []).append(ms)
            groups.setdefault(("all", "all"), []).append(ms)
    lat_rows = []
    for size in [*sizes, "all"]:
        for street in [*STREETS, "all"]:
            values = sorted(groups.get((size, street), []))
            if not values:
                continue
            lat_rows.append(
                {
                    "table_size": size,
                    "street": street,
                    "decisions": len(values),
                    "mean_ms": round(statistics.fmean(values), 3),
                    "p50_ms": round(percentile(values, 50), 3),
                    "p95_ms": round(percentile(values, 95), 3),
                    "p99_ms": round(percentile(values, 99), 3),
                    "max_ms": round(values[-1], 3),
                    "over_250ms": sum(v > 250 for v in values),
                    "over_500ms": sum(v > 500 for v in values),
                }
            )
    with (out_dir / "latency.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(lat_rows[0]))
        writer.writeheader()
        writer.writerows(lat_rows)

    # ---- environment ----------------------------------------------------------------
    with (out_dir / "environment.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["key", "value"])
        writer.writerows(sorted(env.items()))

    # ---- markdown -----------------------------------------------------------------
    bb = [row["bb_per_100"] for row in by_seed_rows]
    total_hands = sum(row["hands"] for row in by_seed_rows)
    total_chips = sum(row["chips"] for row in by_seed_rows)
    pooled_bb = 50 * total_chips / total_hands
    mean_bb = statistics.fmean(bb)
    sd_bb = statistics.stdev(bb) if len(bb) > 1 else float("nan")
    se_seed = sd_bb / math.sqrt(len(bb)) if len(bb) > 1 else float("nan")
    faults = {
        k: sum(row[k] for row in by_seed_rows)
        for k in ("timeouts", "invalid_actions", "crashes")
    }
    lines = [
        f"# Field benchmark: {team} vs. lineup `{env['lineup']}`",
        "",
        "Generated by `benchmarks/run_field_benchmark.py`; do not edit by hand.",
        "",
        "## Configuration",
        "",
        f"- Agent revision: `{env['agent_commit']}` (exported with `git archive`)",
        f"- Arena commit: `{env['arena_commit']}`; uv.lock sha256 "
        f"`{env['arena_uv_lock_sha256'][:16]}...`",
        f"- Python {env['python']} on {env['platform']}; PokerKit "
        f"{env['pokerkit']}",
        f"- Field: {len(results[0]['agents'])} teams: ours + `{env['lineup']}` "
        f"(`{env['lineup_spec']}`); table sizes "
        + ", ".join(sizes)
        + f"; `--hands {args.hands} --rounds {args.rounds}` "
        f"({results[0]['hands_per_size']} hands per team per size); "
        f"timeout {args.timeout_ms:g} ms",
        f"- Master seeds: {', '.join(str(r['seed']) for r in results)}",
        f"- Command: `{env['command']}`",
        "",
        "## Our agent",
        "",
        f"- Pooled over {len(results)} seeds: **{_fmt(pooled_bb)} bb/100** over "
        f"{total_hands} hands, net {total_chips:+d} chips",
        f"- Seed-level mean {_fmt(mean_bb)} bb/100, SD {sd_bb:.2f}, "
        f"standard error of the mean {se_seed:.2f} (seeds are independent "
        "tournaments)",
        f"- Faults: {faults['timeouts']} timeouts, {faults['invalid_actions']} "
        f"invalid actions, {faults['crashes']} crashes",
        "",
        "| Seed | Rank | Hands | Chips | bb/100 | "
        + " | ".join(f"{s}-seat bb/100" for s in sizes)
        + " | Faults |",
        "| ---: | ---: | ---: | ---: | ---: | "
        + " | ".join("---:" for _ in sizes)
        + " | ---: |",
    ]
    for row in by_seed_rows:
        lines.append(
            f"| {row['seed']} | {row['rank']}/{row['field_size']} | {row['hands']} | "
            f"{row['chips']:+d} | {_fmt(row['bb_per_100'])} | "
            + " | ".join(_fmt(row[f"bb_per_100_{s}"]) for s in sizes)
            + f" | {row['timeouts'] + row['invalid_actions'] + row['crashes']} |"
        )
    me_pooled = next(row for row in field_rows if row["team"] == team)
    lines.append(
        f"| pooled | | {total_hands} | {total_chips:+d} | {_fmt(pooled_bb)} | "
        + " | ".join(_fmt(me_pooled[f"bb_per_100_{s}"]) for s in sizes)
        + f" | {sum(faults.values())} |"
    )
    lines += [
        "",
        "## Whole field (pooled over seeds)",
        "",
        "| Team | Hands | bb/100 | Seed SD | "
        + " | ".join(f"{s}-seat" for s in sizes)
        + " | Faults | Seeds won |",
        "| :--- | ---: | ---: | ---: | "
        + " | ".join("---:" for _ in sizes)
        + " | ---: | ---: |",
    ]
    for row in field_rows:
        lines.append(
            f"| {row['team']} | {row['hands']} | {_fmt(row['bb_per_100'])} | "
            f"{row['seed_sd_bb_per_100']} | "
            + " | ".join(_fmt(row[f"bb_per_100_{s}"]) for s in sizes)
            + f" | {row['faults']} | {row['seeds_ranked_first']} |"
        )
    lines += [
        "",
        "## Action latency of our agent (ms, all seeds)",
        "",
        "| Table | Street | Decisions | Mean | p50 | p95 | p99 | Max | >250 ms "
        "| >500 ms |",
        "| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in lat_rows:
        lines.append(
            f"| {row['table_size']} | {row['street']} | {row['decisions']} | "
            f"{row['mean_ms']:.2f} | {row['p50_ms']:.2f} | {row['p95_ms']:.2f} | "
            f"{row['p99_ms']:.2f} | {row['max_ms']:.2f} | {row['over_250ms']} | "
            f"{row['over_500ms']} |"
        )
    lines += [
        "",
        "Latency is wall-clock time inside `act()` measured in-process with "
        f"{args.jobs} seed(s) running in parallel on the benchmark machine; it "
        "excludes referee overhead. The arena deadline applies per action.",
        "",
    ]
    text = "\n".join(lines)
    (out_dir / "report.md").write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--arena", type=Path, required=True)
    parser.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--rev", default="HEAD", help="git revision of our agent")
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4, 5])
    parser.add_argument("--hands", type=int, default=1000)
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--sizes", type=int, nargs="+", default=[2, 6, 9])
    parser.add_argument("--timeout-ms", type=float, default=500.0)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--keep-replays", action="store_true")
    parser.add_argument(
        "--lineup",
        default="random",
        help="a name from LINEUPS or a spec such as 'r01,station:2,bluffer:6'",
    )
    parser.add_argument(
        "--clone-spec",
        type=Path,
        help="JSON list of replay-calibrated opponents to add (see stage_clones)",
    )
    parser.add_argument(
        "--our-dirname",
        default=OUR_DIRNAME,
        help="folder name of our agent in the field (sets the seating order)",
    )
    parser.add_argument(
        "--set",
        dest="overrides",
        action="append",
        default=[],
        metavar="FILE:NAME=VALUE",
        help="override a module constant in the staged agent (repeatable)",
    )
    args = parser.parse_args(argv)
    lineup_spec = LINEUPS.get(args.lineup, args.lineup)

    from importlib.metadata import version

    import arena  # noqa: F401  (fail early if the arena is not installed)

    arena_root = args.arena.resolve()
    repo = args.repo.resolve()
    raw = args.raw_dir.resolve()
    if raw.is_relative_to(repo) and not raw.is_relative_to(repo / ".work"):
        parser.error("--raw-dir must be outside the repository (or under .work/)")
    field_root = raw / "field"
    if field_root.exists():
        shutil.rmtree(field_root)
    field_root.mkdir(parents=True)
    stage_lineup(arena_root, lineup_spec, field_root)
    if args.clone_spec:
        stage_clones(args.clone_spec.resolve(), field_root)
    agent_commit = stage_revision(repo, args.rev, field_root / args.our_dirname)
    overrides = apply_overrides(field_root / args.our_dirname, args.overrides)

    lock = arena_root / "uv.lock"
    env = {
        "agent_commit": agent_commit,
        "arena_commit": _git(arena_root, "rev-parse", "HEAD"),
        "arena_uv_lock_sha256": _sha256(lock) if lock.exists() else "",
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "pokerkit": version("pokerkit"),
        "seeds": " ".join(map(str, args.seeds)),
        "hands": str(args.hands),
        "rounds": str(args.rounds),
        "sizes": " ".join(map(str, args.sizes)),
        "timeout_ms": f"{args.timeout_ms:g}",
        "jobs": str(args.jobs),
        "lineup": args.lineup,
        "clone_spec": args.clone_spec.name if args.clone_spec else "",
        "lineup_spec": lineup_spec,
        "overrides": " ".join(overrides),
        "command": "python benchmarks/run_field_benchmark.py "
        + " ".join(
            "<path>" if os.path.isabs(a) else a  # keep local paths out of results
            for a in sys.argv[1:]
        ),
    }

    jobs = [
        {
            "seed": seed,
            "field_root": str(field_root),
            "out": str(raw / "runs" / f"seed-{seed}"),
            "hands": args.hands,
            "rounds": args.rounds,
            "sizes": args.sizes,
            "timeout_ms": args.timeout_ms,
            "keep_replays": args.keep_replays,
            "our_dirname": args.our_dirname,
        }
        for seed in args.seeds
    ]
    results = []
    with ProcessPoolExecutor(max_workers=args.jobs, max_tasks_per_child=1) as pool:
        for result in pool.map(run_seed, jobs):
            me = next(a for a in result["agents"] if a["team"] == result["our_team"])
            print(
                f"seed {result['seed']}: rank {me['rank']}, "
                f"{me['bb_per_100']:+.2f} bb/100, chips {me['chips']:+d}, faults "
                f"{me['timeouts']}/{me['invalid_actions']}/{me['crashes']}, "
                f"{result['elapsed_s']:.0f}s",
                flush=True,
            )
            results.append(result)
    (raw / "results.json").write_text(
        json.dumps(
            [{k: v for k, v in r.items() if k != "latencies"} for r in results],
            indent=1,
            allow_nan=False,
        ),
        encoding="utf-8",
    )
    (raw / "environment.json").write_text(
        json.dumps(env, indent=1, sort_keys=True), encoding="utf-8"
    )
    print(write_results(results, env, args, args.results.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
