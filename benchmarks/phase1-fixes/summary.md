# Phase 1 fixes: equivalence and validation

Evidence that the two blocker fixes (findings A1 and A2 in
[docs/ENGINEERING_AUDIT.md](../../docs/ENGINEERING_AUDIT.md)) made the
submission valid without changing any decision measured in the benchmark.

## Same decisions as the baseline

Each fix was benchmarked exactly like the [baseline](../baseline/summary.md)
(seeds 1 to 10, `--hands 1000 --rounds 6`, sizes 2/6/9, arena `6fcd8d3`) and
compared with `tools/compare_runs.py`, which checks every team's scoreboard row
(chips, bb/100 per size, action counts, faults) and every match's chip result.

| Revision | Change | Result |
| :--- | :--- | :--- |
| `889bb16` | A1: pass the official ruff check | `ALL IDENTICAL`: 10 of 10 scoreboards, 1,200 of 1,200 matches |
| `a6e7507` | A2: load helper modules under team-unique names | `ALL IDENTICAL`: 10 of 10 scoreboards, 1,200 of 1,200 matches |

Commits after `a6e7507` (`4730c81`, `f7289ee`) change only `tools/`; the
agent files at `f7289ee` are those of `a6e7507`.

```powershell
python benchmarks/run_field_benchmark.py --arena .work/external/AIPokerArena --rev 889bb16 --seeds 1 2 3 4 5 6 7 8 9 10 --hands 1000 --rounds 6 --raw-dir .work/bench-runs/ruff-fix --results .work/bench-runs/ruff-fix/results --jobs 10
python tools/compare_runs.py .work/bench-runs/baseline .work/bench-runs/ruff-fix
python benchmarks/run_field_benchmark.py --arena .work/external/AIPokerArena --rev a6e7507 --seeds 1 2 3 4 5 6 7 8 9 10 --hands 1000 --rounds 6 --raw-dir .work/bench-runs/isolation-fix --results .work/bench-runs/isolation-fix/results --jobs 10
python tools/compare_runs.py .work/bench-runs/baseline .work/bench-runs/isolation-fix
```

## Official validator

`tools/validate_official.py` with template `c3091ae` (arena pin `42a81e9`):

| Revision | ruff (0.17.6) | Public tests | `arena test --game holdem` | Exit code |
| :--- | :--- | :--- | :--- | ---: |
| `e0e23a3` (baseline) | 37 errors, validation stops | not reached | not reached | 1 |
| `f7289ee` | `All checks passed!` | 3 passed | 9 of 9 checks | 0 |

```powershell
python tools/validate_official.py --template .work/external/PokerAgentSubmissionTemplate --uv .work/bootstrap/Scripts/uv.exe --rev f7289ee --out .work/validation/f7289ee
```

## Audit after the fixes

[audit_checks.md](audit_checks.md) is the audit of a `git archive` export of
`f7289ee`. Compared with the [baseline audit](../baseline/audit_checks.md),
the module-collision check now passes in both load orders. Every other result
is unchanged: the deadline-interrupt check and the seat-keyed statistics check
still fail (findings A3 and A4, scheduled for Phase 2).
