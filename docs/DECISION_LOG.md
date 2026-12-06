# Decision log

Engineering decisions, newest last. Each entry gives the decision, why it was
made, the alternatives considered and what follows from it. Strategy
decisions will be added here in Phase 2.

## D1. Isolated feature branch, no merges (2026-12-06)

- **Decision.** All Phase 1 work is on `feature/math-integration`, branched
  from `main` = `e0e23a3`. Nothing is committed to `main`, nothing is merged,
  nothing is force-pushed, and the branch is pushed only with the team's
  approval.
- **Why.** `main` is the team's shared submission; teammates' work must stay
  intact and every change should be reviewable.
- **Follows.** Changes reach `main` through a reviewed pull request.

## D2. Everything on D:, scratch under `.work/` (2026-12-06)

- **Decision.** All files stay in `D:\GitHub\aiKuhnPoker`. Clones, virtual
  environments, the uv cache, uv-managed Pythons, raw benchmark output and
  temp files go under `.work/`, excluded through `.git/info/exclude`.
  `UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR`, `TEMP` and `TMP` point into
  `.work/`; uv is installed into `.work/bootstrap`.
- **Why.** Project constraint. Using `.git/info/exclude` instead of
  `.gitignore` keeps scratch out of commits without touching a team file.
- **Follows.** Anyone reproducing must set the same variables (see
  [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md#reproducing)).

## D3. Measure committed revisions, not the working tree (2026-12-06)

- **Decision.** The benchmark, the official validator and the audit run on
  `git archive` exports of a named revision.
- **Why.** Every number then belongs to a commit hash, and uncommitted edits
  cannot leak into a result.
- **Follows.** Commit before measuring. The reports record the agent and
  arena commits.

## D4. Official code paths, two arena versions (2026-12-06)

- **Decision.** Benchmarks call the arena's own `run_table_tournament`,
  `build_report` and `write_report`, load agents with `load_submission`, and
  use the arena's nine random tournament agents, on arena `main` (`6fcd8d3`,
  2 to 9 seats). Submission validity is checked with the template's own
  `validate_submission.py` on the arena it pins (`42a81e9`, 2 to 6 seats).
- **Why.** Results should mean what the tournament means. The pinned arena
  cannot seat 9 players, the newer one can.
- **Alternatives.** A custom simulator (faster, but could disagree with the
  referee); `scripts/run_tournament.py` as a subprocess (cannot time `act()`).
- **Follows.** Latency is measured by a thin proxy around `act()` that
  forwards everything else unchanged.

## D5. Ten seeds at tournament scale (2026-12-06)

- **Decision.** Master seeds 1 to 10, `--hands 1000 --rounds 6`, table sizes
  2, 6 and 9: 3,078 hands per seed and 30,780 in total for our agent, with
  the standard error computed across seeds.
- **Why.** One seed is not evidence. Seeds are independent tournaments, so
  their spread gives an honest error bar (SD 70.75 bb/100 at baseline).
- **Follows.** About one minute per seed on the benchmark machine; with
  `--jobs 10` all ten seeds run at once.

## D6. Results as CSV and Markdown, not JSON (2026-12-06)

- **Decision.** Committed results are CSV and Markdown. Raw JSON reports stay
  in `.work/bench-runs`.
- **Why.** The repository root is the submission directory, and the arena's
  loader strictly parses every `.json` file in it
  (`src/arena/submissions.py:300-301`). A committed result file with `NaN`
  or a duplicate key would make the whole submission fail to load.
- **Follows.** Never commit generated JSON into this repository.

## D7. Baseline first; fix only blockers, one commit each (2026-12-06)

- **Decision.** The baseline benchmark and audit were committed (`d1b4f6c`)
  before any code change. Phase 1 changed agent code only to fix the two
  submission blockers, each in its own commit with proof that no decision
  changed.
- **Why.** Project constraint, and it makes every later improvement
  measurable against a fixed reference.
- **Follows.** Defects A3 to A12 are documented, not fixed (D12).

## D8. Ruff fix: formatting only (2026-12-06)

- **Decision.** Fix all 37 errors by rewriting code (line wraps, import
  order, local functions instead of assigned lambdas, `zip(strict=True)`,
  `contextlib.suppress`). No `# noqa`, no configuration change.
- **Why.** The template's configuration is what graders run. Suppressing
  rules would only hide the problem.
- **Proof.** Static comparison of every table and helper in `6to9table.py`,
  and an identical 10-seed replay.

## D9. Cross-team isolation by a loader in `agent.py` (2026-12-06)

- **Decision.** `agent.py` loads `cards.py` and `headsup_table.py` as
  `djmm_holdem_cards` and `djmm_holdem_headsup_table`. During the load the
  bare names point at our files; afterwards `sys.modules` is restored.
- **Why.** It removes the collision with the smallest possible change and
  leaves every teammate's file as it was: the files still import each other
  by bare name and still work when run on their own.
- **Alternatives.**
  - Rename files (`djmm_cards.py`, ...): edits teammates' imports and breaks
    their local scripts.
  - Package with relative imports: the cleanest end state, but touches every
    file and changes how teammates run their code. Proposed for P2, once the
    team agrees.
  - Do nothing and hope no other team ships a `cards.py`: one collision
    stops the whole tournament.
- **Follows.** Any helper added to the agent (for example `table_reader.py`
  or `bluffing.py`) must be loaded through `_load_local` and listed in
  `_SIBLINGS`, and must not import a sibling at call time (see A6).

## D10. The template's validator is run, not copied (2026-12-06)

- **Decision.** `tools/validate_official.py` stages the unmodified template
  and our revision in `.work/validation/` and runs the template's own
  validator there. The template's tests are not vendored into this
  repository.
- **Why.** The template stays the authority and is never edited; a vendored
  copy would drift.
- **Follows.** The validator needs a local clone of the template.

## D11. Audit ground truth from the engine, never from hidden state (2026-12-06)

- **Decision.** `tools/audit_checks.py` gets ground truth by driving the
  arena's `HoldemHand` itself (for example, each player's hole cards in a hand
  the harness dealt). It never reads hidden cards in a live game, referee
  internals during play, or instructor replays.
- **Why.** Project constraint and academic integrity; the agent itself
  only ever sees its `Observation`.

## D12. Known defects deferred to Phase 2 (2026-12-06)

- **Decision.** The timeout handling (A3), seat-keyed statistics (A4) and the
  other open findings are documented and scheduled (P0 to P2 in
  [STRATEGY.md](STRATEGY.md#phase-2-plan)), not fixed in Phase 1.
- **Why.** They change behavior and were not blocking submission. Fixing them
  with the baseline in hand lets each fix be measured.

## D13. Latency measured in-process, with seeds in parallel (2026-12-06)

- **Decision.** Report wall-clock time inside `act()` per table size and
  street, with 5 or 10 seeds running in parallel.
- **Why.** It isolates our own cost from referee overhead. Running seeds in
  parallel adds contention, so the figures overstate single-process latency
  (heads-up max 49.9 ms in the benchmark, 26.5 to 30.4 ms in the audit's
  single-process stress test).

## D14. Phase 2 on its own branch, stacked on Phase 1 (2026-12-06)

- **Decision.** Pull request 2 (`feature/math-integration`, `0e05cac`) was
  open and unmerged when Phase 2 started, so `feature/phase2-multiway` branches from
  `0e05cac`. Pull request 2 stays reviewable on its own. Each change is its own
  commit. The range-model experiment lives on `experiment/conditioned-ranges`.
- **Revisions.** A0 `e0e23a3` (baseline), A1 `0e05cac` (Phase 1 fixes), A2
  `893f4a1` (reliability safeguards), A3 `9139417` (multiway equity and call
  EV), A4 `d79a3eb` (stable opponent identity), C1 `6c8dd4b` (A4 plus
  action-conditioned ranges, experimental).

## D15. Re-raise the arena's own timeout class (2026-12-06)

- **Decision.** Both agents re-raise `DEADLINE_ERRORS` =
  (`arena.match.timeout.ActionTimeoutError`, `TimeoutError`) before their
  broad `except Exception`. Every other exception still falls back as before.
- **Why.** In both arena versions (42a81e9 and 6fcd8d3) the class is defined
  in `arena/match/timeout.py` as a subclass of `TimeoutError`, and the referee
  catches exactly that class. Importing it states the contract; also listing
  `TimeoutError` keeps working if a later arena changes the base class. The
  import is guarded, so an arena without that module still loads us.

## D16. Deterministic work limit first, wall clock second (2026-12-06)

- **Decision.** Every simulation has a fixed draw limit (heads-up 4,500
  draws per decision, equal to the most the old code could use; ring 600
  draws per estimate), and a 150 ms budget from the start of `act()`, read
  every 16 draws through a replaceable clock. A cut-short estimate is used if
  at least 20 (heads-up) or 100 (ring) draws were accepted; otherwise the
  agent plays its normal fallback.
- **Why.** The draw limit makes decisions machine-independent; the clock
  only protects a slow machine and never feeds the random stream, so
  decisions are unchanged whenever it does not fire (A2b and A2c replay A1
  with 0 of 29,454 hands changed).

## D17. Lifecycle hooks go to both sub-agents (2026-12-06)

- **Decision.** `TeamAgent.new_match` and `match_finished` call every
  sub-agent that defines the hook.
- **Why.** `MatchContext` has no seat count, so the right sub-agent cannot
  be chosen at `new_match`; `match_finished` mirrors it.

## D18. Shared modules owned by Max, one loader for everything (2026-12-06)

- **Decision.** `safeguards.py` and `multiway.py` hold the shared reliability
  and equity code; teammates' files change only where they call it. The
  ring agent is now loaded by the same isolated loader as the other helpers.
- **Why.** Keeps Jonah's and Mukhammed's files small to review, and the
  math testable on its own.

## D19. Regression tests in `tests_djmm/`, not `tests/` (2026-12-06)

- **Decision.** Our tests live in `tests_djmm/`, run with
  `python -m pytest tests_djmm` under both arenas.
- **Why.** The template's pytest collects only `tests/`, and our tests use
  9-seat tables that the pinned arena rejects (those skip themselves there).
  The official check stays exactly the template's.

## D20. Uniform ranges first, conditioned ranges as a separate test (2026-12-06)

- **Decision.** A3 simulates every live opponent with a uniformly random
  hand. Action-conditioned ranges are a separate experiment (C1) with the same
  thresholds, so the effect of the range model is measured alone.
- **Why.** A controlled first step: uniform equity is exact and easy to
  verify, and it already fixes the folded nut straight. Its known bias (it
  overstates our chances against players who bet) is what C1 tests.

## D21. A terminal call EV, a margin elsewhere (2026-12-06)

- **Decision.** Call when `equity * (pot + cost) - cost` is positive if the
  call ends all betting (river with nobody left to act, every opponent
  all-in, or our call puts us all-in); otherwise require 0.03 of the pot
  after calling (the old margin).
- **Why.** The formula assumes one pot and no later bets. Equal 200-chip
  stacks rule out side pots; later bets are real before the river and when
  players act after us.

## D22. Thresholds fixed before any benchmark (2026-12-06)

- **Decision.** Bet 60% of the pot at equity 0.80, raise 75% of pot plus
  call at 0.92 at most once per street; sizes and the 60%-of-stack jam rule
  unchanged.
- **Why.** Chosen from a calibration of uniform equity by hand type on random
  deals (heads-up: top pair or overpair has a median of about 0.80, straights
  or better clear 0.92 about 60% of the time; against two or more opponents
  a single pair almost never reaches 0.80), to bet roughly the old hand
  classes heads-up and fewer multiway. Not tuned on benchmark results.

## D23. Ring statistics by player id (2026-12-06)

- **Decision.** Key the raise statistics by `player_id`, keep the seat only
  for position, keep the counting window (actions seen before our preflop
  decisions, each player once per hand).
- **Why.** Seats rotate every hand. The window is a documented limitation:
  the public history has no street markers and the agent does not reread
  finished hands.

## D24. Synthetic opponents and reserved holdout (2026-12-06)

- **Decision.** Five simple synthetic profiles (station, bluffer, tag,
  maniac, nit) staged with generated metadata. Tuning: seeds 1-10 on the
  lineups `random`, `synthetic`, `bluffers`, `value`, `mixed`. Final
  evaluation only: fresh seeds 1001-1010 on `holdout`, `holdout2` and
  `random`, none of them used for any choice before.
- **Why.** The random field cannot show whether looser calling is punished
  by value bettors or rewarded by bluffers. Paired comparisons on identical
  seeds remove most of the deal noise.

## D25. The submission rule, written before the holdout runs (2026-12-06)

- **Decision.** The recommended initial submission is the most advanced
  revision among A1, A2, A3/A4 and C1 that meets all of:
  1. the official validator passes and the regression tests pass on both
     arenas;
  2. zero timeouts, invalid actions and crashes in every benchmark run;
  3. on every tuning lineup its paired bb/100 difference against A1 is not
     significantly negative (mean above minus two standard errors);
  4. on the holdout lineups its pooled paired difference against A1 is not
     significantly negative;
  5. for C1 only: it beats A4 on the tuning lineups pooled and is not worse
     than A4 on the holdout pooled.
  A1 remains the validated fallback throughout.
- **Why.** Fixes the criterion before seeing the holdout, so the holdout is
  a real test and not another tuning step. A change that fixes a correctness
  bug (folding the nut straight) needs to be safe, not necessarily
  significantly better against random agents.
## D26. Amendment: C2 joins the candidates (2026-12-06, before any holdout result)

- **Decision.** Add C2 (`7ad0543`, branch `experiment/conditioned-ranges`):
  C1 with a value-heavy model of the player whose bet we face (made hands 1,
  draws 0.6, air 0.15). Of C1 and C2, the one with the higher pooled tuning
  difference against A4 becomes the conditioned candidate; that choice uses
  tuning results only. The rule in D25 is otherwise unchanged.
- **Why.** On the `value` tuning lineup A3 and A4 lost to A1 by about 26
  bb/100 (about three standard errors), mostly by calling value bets that
  uniform ranges make look cheap, so they fail criterion 3. C2 tests whether
  a stronger reading of a bet fixes that. Recorded before reading any holdout
  output.