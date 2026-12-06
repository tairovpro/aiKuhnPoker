# Mission 03 status

Branch `feature/phase3-correctness-value` (pushed; not merged). Frozen and
untouched: A2 `893f4a1` (the submitted initial agent, `release/initial-holdem-893f4a1`),
`main` `ae4d2ed`, `feature/phase2-multiway`, `experiment/conditioned-ranges`.

Related documents: [MISSION_03_DECISION_LOG.md](MISSION_03_DECISION_LOG.md)
(preregistered plan), [MISSION_03_CORRECTNESS_REPORT.md](MISSION_03_CORRECTNESS_REPORT.md),
[MISSION_03_VALUE_ABLATION.md](MISSION_03_VALUE_ABLATION.md).

## Commits on the branch

| Commit | What |
| :--- | :--- |
| `52ddb10`, `52b86c5`, `672a5d8`, `cf40c5c` | post-A2 tooling cherry-picked from Phase 2 (`18a0cd6`, `e489d56`, `fba0d30`, `340744b`) |
| `202d92e` | benchmark: staged overrides (`--set`), richer traces, `stations` lineup, `tools/diagnose_runs.py` |
| `42d0af1` | M0: equity engine and call classification (loaded, not used) |
| `006d7ce` | E1: ring postflop uses multiway equity, A2's value policy unchanged |
| `6f21287` | E2: exact call EV only when the call ends the betting into our pot |
| `8fc7395` | H1: ring statistics keyed by player id (A4, cherry-picked) |
| `700d497` | H2: ring statistics from the complete public history |
| `b5ebf00` | preregistered experiment plan (before any policy comparison) |
| `95fc258` | clean builder derives the file list from `agent.py` and checks it loads; also adds `tools/factorial.py` |
| `d6cdb15` | correctness report |

## Candidate matrix

Every configuration is a commit, plus `--set` overrides of `6to9table.py`
constants applied to the staged copy only (`benchmarks/run_field_benchmark.py`).
Value-policy levels come from the source: A2 (0.55, 0.78, no cap) and A3
(0.80, 0.92, cap 1).

| Name | Commit | `BET_EQ` | `RAISE_EQ` | `RAISE_CAP` | Notes |
| :--- | :--- | ---: | ---: | ---: | :--- |
| A2 | `893f4a1` | (0.55) | (0.78) | (none) | placeholder equity; frozen baseline |
| M0 | `42d0af1` | (0.55) | (0.78) | (none) | identical decisions to A2 (checked) |
| E1 | `006d7ce` | 0.55 | 0.78 | None | multiway equity, A2 call rule |
| E2 | `6f21287` | 0.55 | 0.78 | None | + terminal-call EV |
| H1 | `8fc7395` | 0.55 | 0.78 | None | + player-id statistics |
| H2 = F000 | `700d497` | 0.55 | 0.78 | None | + complete-history statistics |
| F100 | `700d497` | 0.80 | 0.78 | None | |
| F010 | `700d497` | 0.55 | 0.92 | None | |
| F001 | `700d497` | 0.55 | 0.78 | 1 | |
| F110 | `700d497` | 0.80 | 0.92 | None | |
| F101 | `700d497` | 0.80 | 0.78 | 1 | |
| F011 | `700d497` | 0.55 | 0.92 | 1 | |
| F111 | `700d497` | 0.80 | 0.92 | 1 | A3's value policy |

## Reproducing

Environment as in [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md#reproducing)
(`$py` = the arena venv's Python, arena `6fcd8d3`). One configuration on one
field, seeds 1-10, for example F111 on the value field:

```powershell
& $py benchmarks/run_field_benchmark.py --arena .work/external/AIPokerArena --rev 700d497 --seeds 1 2 3 4 5 6 7 8 9 10 --hands 1000 --rounds 6 --lineup value --set 6to9table.py:BET_EQ=0.80 --set 6to9table.py:RAISE_EQ=0.92 --set 6to9table.py:RAISE_CAP=1 --raw-dir .work/bench-runs/p3-F111-value --results .work/bench-runs/p3-F111-value/results --jobs 10
```

Paired differences against A2 and the factorial effects:

```powershell
& $py tools/factorial.py --bench .work/bench-runs --control A2 --configs E1 E2 H1 H2 F100 F010 F001 F110 F101 F011 F111 --fields value stations bluffers mixed synthetic random
```

Decision-level diagnostics and chips in changed hands:

```powershell
& $py tools/diagnose_runs.py .work/bench-runs/p3-A2-value .work/bench-runs/p3-E1-value --sizes 6 9
```
