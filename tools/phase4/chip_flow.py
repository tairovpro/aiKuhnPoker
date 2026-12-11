"""Where our chips came from: per-opponent chip flow in benchmark replays.

In every hand our net result is split among the opponents in proportion to
their opposite results (our winnings in proportion to the losers' losses, our
losses in proportion to the winners' gains). Summed by table size and opponent,
this shows whether a gain is concentrated in one opponent.

One run:   python tools/phase4/chip_flow.py RAW_RUN_DIR
Two runs:  python tools/phase4/chip_flow.py BASE_RAW_DIR CANDIDATE_RAW_DIR
(paired runs: same seeds and field; prints candidate minus base per seed mean)
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

US = "DJMM"


def flows(raw: Path) -> dict:
    """seed -> size -> opponent -> chips (our perspective)."""
    out = {}
    for seed_dir in sorted((raw / "runs").glob("seed-*")):
        acc = defaultdict(lambda: defaultdict(float))
        for path in (seed_dir / "replays").glob("*.jsonl"):
            for line in path.open(encoding="utf-8"):
                h = json.loads(line)
                players, pay = h["players"], h["payouts"]
                if US not in players:
                    continue
                me = players.index(US)
                mine = pay[me]
                n = len(players)
                if mine > 0:
                    other = [(i, -pay[i]) for i in range(n) if i != me and pay[i] < 0]
                elif mine < 0:
                    other = [(i, pay[i]) for i in range(n) if i != me and pay[i] > 0]
                else:
                    continue
                total = sum(v for _, v in other) or 1
                for i, v in other:
                    acc[n][players[i]] += mine * v / total
        out[seed_dir.name] = acc
    return out


def table(per_seed: dict) -> dict:
    """size -> opponent -> (mean chips per seed, standard error)."""
    keys = {(n, t) for acc in per_seed.values() for n in acc for t in acc[n]}
    res = defaultdict(dict)
    for n, t in sorted(keys):
        vals = [per_seed[s][n].get(t, 0.0) for s in per_seed]
        se = (
            statistics.stdev(vals) / len(vals) ** 0.5 if len(vals) > 1 else float("nan")
        )
        res[n][t] = (statistics.fmean(vals), se)
    return res


def main() -> int:
    base = flows(Path(sys.argv[1]))
    if len(sys.argv) > 2:
        cand = flows(Path(sys.argv[2]))
        seeds = sorted(set(base) & set(cand))
        diff = {}
        for s in seeds:
            acc = defaultdict(lambda: defaultdict(float))
            for n in set(base[s]) | set(cand[s]):
                for t in set(base[s].get(n, {})) | set(cand[s].get(n, {})):
                    acc[n][t] = cand[s].get(n, {}).get(t, 0.0) - base[s].get(n, {}).get(
                        t, 0.0
                    )
            diff[s] = acc
        print(
            f"candidate minus base, chips per seed (mean ± SE over {len(seeds)} seeds)"
        )
        res = table(diff)
    else:
        print(f"chips per seed (mean ± SE over {len(base)} seeds)")
        res = table(base)
    for n in sorted(res):
        cells = ", ".join(
            f"{t}: {m:+.0f} ± {se:.0f}" for t, (m, se) in sorted(res[n].items())
        )
        print(f"  {n} seats: {cells}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
