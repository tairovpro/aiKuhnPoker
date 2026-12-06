# Phase 2 benchmarks: summary

Hand-written summary of the Phase 2 measurements. Raw runs stay in
`.work/bench-runs/` (not committed); the paired results behind every table
are in [paired_tuning.csv](paired_tuning.csv) and
[paired_holdout.csv](paired_holdout.csv), produced by
`tools/paired_compare.py`.

## Revisions

| Name | Commit | What changed |
| :--- | :--- | :--- |
| A0 | `e0e23a3` | original baseline (`main`) |
| A1 | `0e05cac` | Phase 1 submission fixes (pull request 2) |
| A2 | `893f4a1` | reliability safeguards: timeout re-raise (`6e125de`), work limit and 150 ms budget (`54d9224`), lifecycle hooks (`f2b5288`), heads-up identity (`893f4a1`) |
| A3 | `9139417` | multiway showdown equity and terminal call EV in the ring agent |
| A4 | `d79a3eb` | ring opponent statistics keyed by player id |
| C1 | `6c8dd4b` | experiment, branch `experiment/conditioned-ranges`: A4 with action-conditioned opponent ranges |

## Method

- Official tournament code (`run_table_tournament`, arena `6fcd8d3`), table
  sizes 2, 6 and 9, `--hands 1000 --rounds 6`: 3,078 hands for our agent per
  seed, 30,780 per 10-seed run. 10 seeds in parallel; act() latency measured
  in-process.
- Lineups of nine opponents (`LINEUPS` in `benchmarks/run_field_benchmark.py`):
  `random` (the arena's nine random agents, the Phase 1 field), `synthetic`
  (2 stations, 2 bluffers, 2 tags, 2 maniacs, 1 nit), `bluffers` (two
  aggressive random agents, 4 bluffers, 2 maniacs, 1 station), `value` (4
  tags, 3 nits, 2 stations), `mixed` (3 random agents, 2 stations, 2
  bluffers, 1 tag, 1 maniac). The synthetic profiles are in
  `benchmarks/synthetic_opponents.py`.
- **Tuning:** seeds 1-10 on those five lineups. **Final evaluation:** fresh
  seeds 1001-1010 on `holdout`, `holdout2` (compositions never used before)
  and `random`, under the rule written down before these runs (D25 in
  [DECISION_LOG.md](../../docs/DECISION_LOG.md)).
- Every comparison is paired: both revisions play the same schedule and the
  same seeded deals, and the table reports the mean of the per-seed
  differences in our bb/100 with its standard error (mean ± SE).
- Behavior-preserving changes are checked decision by decision with
  `tools/compare_runs.py` (scoreboards, every match, and our per-decision
  trace).

## Behavior preserved where it should be

| Check | Lineup | Result |
| :--- | :--- | :--- |
| New benchmark tooling, A1 against the Phase 1 baseline run | random | all 10 scoreboards and 1,200 matches identical |
| A2b (timeout re-raise + work limit and budget) against A1 | random | identical; 0 of 29,454 hands with our decisions changed |
| A2c (+ lifecycle hooks) against A1 | random | identical; 0 of 29,454 hands changed |
| A2 (+ heads-up identity) against A1 | random | 117 of 29,469 hands changed, all heads-up (intended) |

## The seed-1194 regression spot

`tools/fixture_1194.py` rebuilds the hand from the engine (six seats, seat 0
holds Ah Kc, board 9d 6h Qs Tc Jc, pot 23, 9 to call) and asks each
submission, through the arena's loader, for its action:

| Revision | Action |
| :--- | :--- |
| A1 | Fold (placeholder equity 0.12) |
| A2 | Fold |
| A3 | RaiseTo(33) (exact equity 0.9955) |
| A4 | RaiseTo(33) |

## Validation of every revision

Official validator: template `c3091ae` with its pinned arena `42a81e9`
(`tools/validate_official.py`). Current arena: `python -m arena.cli test
<export> --game holdem` with arena `6fcd8d3`. Regression tests: the
revision's own `tests_djmm/`, under both arenas (9-seat tests skip on
`42a81e9`, which seats at most six).

| Revision | Official validator | Contract, arena `6fcd8d3` | Tests, `6fcd8d3` | Tests, `42a81e9` |
| :--- | :--- | :--- | :--- | :--- |
| A0 `e0e23a3` | fails: 37 ruff errors, exit 1 | not run (fails the official check) | n/a | n/a |
| A1 `0e05cac` | passes (ruff clean, 3 public tests, 9/9), exit 0 | 9/9 | n/a | n/a |
| A2 `893f4a1` | passes, exit 0 | 9/9 | 18 passed | 18 passed |
| A3 `9139417` | passes, exit 0 | 9/9 | 40 passed | 39 passed, 1 skipped |
| A4 `d79a3eb` | passes, exit 0 | 9/9 | 45 passed | 44 passed, 1 skipped |

All contract runs paid out (266, -266) against AlwaysRaise.

## Clean submission directories

`tools/build_submission.py` builds a directory with only `agent.py`,
`cards.py`, `safeguards.py`, `multiway.py`, `headsup_table.py`, `6to9table.py`,
`metadata.json`, `requirements.txt` and a `MANIFEST.txt` of SHA-256 sums. Each
was checked away from the repository: the official validator on the directory
alone, the current arena's contract check run from an unrelated folder, and
the arena's own `scripts/run_tournament.py` with the nine random agents at 2,
6 and 9 seats (60-hand smoke tournament).

| Revision | Official validator | Contract, `6fcd8d3` | `run_tournament.py` |
| :--- | :--- | :--- | :--- |
| A1 (fallback) | passes, exit 0 | 9/9 | completed, 0 timeouts, 0 invalid actions, 0 crashes |
| A4 | passes, exit 0 | 9/9 | completed, 0 timeouts, 0 invalid actions, 0 crashes |