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
