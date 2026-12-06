"""Check that two benchmark runs produced identical tournaments.

Compares, seed by seed, the official scoreboard (every team's chips, per-size
bb/100, wins/losses/pushes, showdowns, action counts, faults), every match's
per-player chip result from report.json, and, when both runs recorded one, our
agent's per-decision trace (hand id, table size, street, action). Identical
output means the agent made the same decision at every one of its decision
points. When traces differ, the number of hands in which any of our decisions
changed is reported, with the first such hand.

    python tools/compare_runs.py RAW_DIR_A RAW_DIR_B
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

IGNORED = {"source"}  # absolute path of the staged agent file


def scoreboard(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return [
            {k: v for k, v in row.items() if k not in IGNORED}
            for row in csv.DictReader(f)
        ]


def matches(path: Path) -> list[tuple[str, dict[str, int]]]:
    report = json.loads(path.read_text(encoding="utf-8"))
    return [(m["id"], m["chips"]) for m in report["matches"]]


def hands(path: Path) -> dict[str, list[tuple[str, str]]] | None:
    """hand id -> our (street, action) sequence, or None without a trace."""
    if not path.exists():
        return None
    out: dict[str, list[tuple[str, str]]] = {}
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out.setdefault(row["hand_id"], []).append((row["street"], row["action"]))
    return out


def main(a: str, b: str) -> int:
    root_a, root_b = Path(a) / "runs", Path(b) / "runs"
    seeds = sorted(p.name for p in root_a.iterdir() if p.is_dir())
    if seeds != sorted(p.name for p in root_b.iterdir() if p.is_dir()):
        print("different seed sets")
        return 1
    bad = 0
    changed_total = hands_total = 0
    for seed in seeds:
        same_board = scoreboard(root_a / seed / "scoreboard.csv") == scoreboard(
            root_b / seed / "scoreboard.csv"
        )
        ma, mb = matches(root_a / seed / "report.json"), matches(
            root_b / seed / "report.json"
        )
        same_matches = ma == mb
        line = (
            f"{seed}: scoreboard {'identical' if same_board else 'DIFFERENT'}, "
            f"{len(ma)} matches {'identical' if same_matches else 'DIFFERENT'}"
        )
        ha = hands(root_a / seed / "djmm_trace.csv")
        hb = hands(root_b / seed / "djmm_trace.csv")
        same_trace = True
        if ha is not None and hb is not None:
            ids = sorted(set(ha) | set(hb))
            changed = [h for h in ids if ha.get(h) != hb.get(h)]
            same_trace = not changed
            changed_total += len(changed)
            hands_total += len(ids)
            line += f", trace: {len(changed)} of {len(ids)} hands differ"
            if changed:
                first = changed[0]
                line += f" (first {first}: {ha.get(first)} vs {hb.get(first)})"
        print(line)
        bad += not (same_board and same_matches and same_trace)
    if hands_total:
        print(f"trace total: {changed_total} of {hands_total} hands differ")
    print("ALL IDENTICAL" if not bad else f"{bad} seed(s) differ")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
