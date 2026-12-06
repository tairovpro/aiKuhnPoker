# Engineering audit

Audit of the team agent at `main` = `e0e23a3`, of the Phase 1 fixes on
`feature/math-integration` and of the Phase 2 fixes on
`feature/phase2-multiway` (status updated after Phase 2). Every result below comes from a command that was
run; the commands are in [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md#reproducing).

## Method

- **Read** every file the arena loads (`agent.py`, `headsup_table.py`,
  `cards.py`, `6to9table.py`) and the two helpers that are not loaded yet
  (`table_reader.py`, `bluffing.py`), against the arena source at `6fcd8d3`.
- **Official validator.** `tools/validate_official.py` copies the template
  (`c3091ae`) and our committed revision into a fresh directory, installs the
  template's `requirements-dev.txt` with uv and runs its
  `validate_submission.py`: ruff, the public pytest suite, then `arena test
  --game holdem` (30 hands against AlwaysRaise, twice, for determinism).
- **Audit checks.** `tools/audit_checks.py` loads the submission through the
  arena's own loader and checks it against ground truth from the arena's
  engine (`HoldemHand`), driven by the harness. It never reads hidden cards
  of a live game, referee internals or instructor replays. Results:
  [baseline](../benchmarks/baseline/audit_checks.md),
  [after the Phase 1 fixes](../benchmarks/phase1-fixes/audit_checks.md),
  [after Phase 2](../benchmarks/phase2/audit_checks.md).
- **Field benchmark.** `benchmarks/run_field_benchmark.py` runs the official
  `run_table_tournament` against the arena's nine seeded random agents, 10
  master seeds, at tournament scale. See
  [benchmarks/baseline/summary.md](../benchmarks/baseline/summary.md).
- **Equivalence.** `tools/compare_runs.py` compares two 10-seed runs
  scoreboard by scoreboard and match by match. Identical output means the
  agent made the same decision at every decision point.

Severity: **Blocker** stops a valid submission or the tournament; **High**
costs chips or faults under tournament conditions; **Medium** degrades
decisions in some situations; **Low** is hygiene or future-proofing; **Info**
is context for strategy work.

## Findings

| ID | Severity | Finding | Status |
| :--- | :--- | :--- | :--- |
| A1 | Blocker | Official validator fails at code quality: 37 ruff errors | **Fixed** in `889bb16` |
| A2 | Blocker | Helper modules imported by bare name collide with other teams' modules in the shared tournament process | **Fixed** in `a6e7507` |
| A3 | Medium | The POSIX deadline interrupt is swallowed by `except Exception` | **Fixed** in `6e125de` |
| A4 | Medium | `RangeChartAgent` keys opponent raise statistics by seat, not player | **Fixed** in `d79a3eb` |
| A5 | Medium | Multiway postflop equity is a placeholder; a made straight counts as nothing | **Fixed** in `9139417` (uniform ranges) |
| A6 | Low | `TableReader` and `Bluffer` are not integrated, and `bluffing.py` imports at hand time | Open (out of scope in Phase 2) |
| A7 | Low | `TeamAgent` does not forward `new_match` / `match_finished` | **Fixed** in `f2b5288` |
| A8 | Low | `HeadsUpAgent` learns its own id and the board only inside `act` | Identity **fixed** in `893f4a1`; board still open |
| A9 | Low | Monte Carlo equity has no clock check | **Fixed** in `54d9224` |
| A10 | Info | Push/fold and the heads-up branch of `RangeChartAgent` never run | Documented |
| A11 | Info | PokerKit reveals 88.2% of showdown hands, so showdown statistics are biased | Documented |
| A12 | Info | Kuhn-era files sit in the submission root | Open, P2 |

### A1. Official validator fails at code quality (Blocker, fixed)

- **Evidence.** On `e0e23a3`, `validate_submission.py` stops with
  `Found 37 errors` / `Validation failed during: Code quality`, exit code 1.
  Template config (ruff 0.17.6; rules E, F, I, UP, B, SIM; line length 88;
  Python 3.12): 27 E501 line-too-long, 3 E731 lambda-assignment, 3 I001
  unsorted-imports, 3 B905 zip-without-strict, 1 SIM105
  suppressible-exception. By file: 33 in `6to9table.py`, 3 in `bluffing.py`,
  1 in `headsup_table.py`.
- **Fix** (`889bb16`). Formatting only: wrapped lines, sorted imports, local
  `def`s instead of assigned lambdas, `zip(..., strict=True)` where the
  lengths are equal by construction, `contextlib.suppress` in place of
  `try/except/pass`. No `# noqa`, no configuration change.
- **Proof of no behavior change.** Static: every chart and lookup table in
  `6to9table.py`, and `chen`, `hc` and `position` over all inputs, are
  identical before and after. Dynamic: the 10-seed field benchmark of
  `889bb16` is identical to the baseline (`compare_runs.py`: all 10
  scoreboards and all 1200 matches identical).
- **Result.** The validator passes on `f7289ee`: ruff `All checks passed!`,
  public tests `3 passed`, `arena test` 9/9, `All submission checks passed.`,
  exit code 0.

### A2. Module-name collision between submissions (Blocker, fixed)

- **Cause.** The tournament imports every team's `agent.py` into one Python
  process. `agent.py` and `headsup_table.py` imported their helpers by bare
  name (`from headsup_table import ...`, `from cards import ...`), so the
  modules were cached in `sys.modules` as `cards` and `headsup_table` and
  shared with every other submission. A submission that fails to load stops
  the whole tournament (`scripts/run_tournament.py:123, 211`).
- **Evidence** (audit check, official loader, a second team that also ships
  `cards.py`). Other team loaded first: ours fails with
  `cannot import name 'DECK' from 'cards'`. Ours loaded first: the other team
  fails with `cannot import name 'deal' from 'cards'`. `cards.py` is a
  common file name for poker code.
- **Fix** (`a6e7507`). `agent.py` executes `cards.py` and `headsup_table.py`
  from its own directory as `djmm_holdem_cards` and
  `djmm_holdem_headsup_table`. While they load, the bare names point at our
  files so their sibling imports bind correctly; afterwards the previous
  `sys.modules` entries are restored. No strategy file changed. The reasoning
  is in [DECISION_LOG.md](DECISION_LOG.md) (D9).
- **Proof.** Both load orders now load both teams, and no bare name is left
  behind. `arena test` passes 9/9 with the baseline's payouts (266, -266).
  The 10-seed benchmark of `a6e7507` is identical to the baseline (all
  scoreboards and all 1200 matches).

### A3. Deadline interrupt swallowed on Linux and macOS (Medium, open)

- **Cause.** On POSIX the arena raises `ActionTimeoutError`, a subclass of
  `TimeoutError` and therefore of `Exception`, inside the agent's code when
  the deadline passes (`src/arena/match/timeout.py:39-52`).
  `HeadsUpAgent.act` (`headsup_table.py:257-260`) and `RangeChartAgent.act`
  (`6to9table.py:176-182`) wrap all decision code in `except Exception`.
- **Effect.** A late decision becomes the agent's own fallback instead of a
  timeout. The referee logs no fault, so the problem is invisible in the
  report. Heads-up, the fallback is check-else-fold where the referee would
  check-else-call. Never triggered so far: the slowest of 44,218 benchmark
  decisions took 49.9 ms against a 500 ms deadline. Grading hardware is
  unknown.
- **Evidence.** Audit check: with the evaluator patched to raise
  `ActionTimeoutError`, `act()` returned `Check()` and no timeout reached the
  referee (still FAIL after the Phase 1 fixes).
- **Fix (P0).** Add `except TimeoutError: raise` before `except Exception`
  in both `act` methods, and give Monte Carlo a time budget (A9).

### A4. Ring-table statistics keyed by seat (Medium, open)

- **Cause.** `RangeChartAgent.st` maps *seat* to [hands seen, hands raised]
  (`6to9table.py:162-163, 186-193`), and the raiser's preflop raise rate is
  looked up by seat (`self.pfr(rs)`, `6to9table.py:213, 246-248`). The arena
  moves every player to a new seat each hand.
- **Effect.** Each entry mixes several opponents, so the adjustment that
  widens or narrows the raiser's range (raise rate above 25.5% or below
  10.2%) follows a table average rather than the raiser.
- **Evidence.** After a 6-seat match the statistics are keyed by
  `[0, 1, 2, 3, 4, 5]`.
- **Fix (P0).** Key by `e.player_id`, as `HeadsUpAgent` and `TableReader`
  already do; keep seats only for position.

### A5. Multiway postflop equity is a placeholder (Medium, open)

- **Cause.** `equity()` (`6to9table.py:142-157`) maps the hand to one of a
  few fixed values: 0.8 for a flush that uses a hole card, a set, or hole
  ranks that appear at least twice on the board (two pair or trips); 0.6 or
  0.4 for top or lower pair; 0.62 or 0.3 for an overpair or underpair; 0.35
  for a flush draw before the river; 0.12 otherwise. It is
  discounted by 0.9 per extra opponent. There is no straight detection, so a
  made straight scores 0.12 and folds to almost any bet. Kickers, board
  pairs and opponent ranges are ignored.
- **Effect.** Postflop is the weakest part of the 3+-seat agent. It matters
  little against the random field (the ring agent saw 622 flop decisions
  against 11,165 preflop decisions at 6 seats, and 87 against 10,758 at 9
  seats), but more against the class.
- **Fix (P1).** Multiway Monte Carlo equity using `cards.evaluate`, which
  matched PokerKit in 60,000 comparisons, against ranges implied by the
  preflop action. See [STRATEGY.md](STRATEGY.md).

### A6. TableReader and Bluffer not integrated (Low, open)

- `agent.py` imports neither module, so they have no effect on play.
- `bluffing.py` imports `street_split` inside `Bluffer.hand_finished`
  (`bluffing.py:169`). At that moment our directory is no longer on
  `sys.path` and `table_reader` in `sys.modules` may be another team's
  module or missing, so that line would crash in a shared tournament
  process. Move the import to the top of the file and load the module through
  the `agent.py` loader when integrating.
- `bluffing.py` and `table_reader.py` import `cards` inside
  `try/except Exception` and fall back to `None`. A broken import would
  silently disable features instead of failing in testing.

### A7. Lifecycle hooks not forwarded (Low, open)

`TeamAgent` defines `new_hand`, `act` and `hand_finished` only. No current
strategy needs `new_match` or `match_finished`, but `Bluffer.new_match` does.
Forward both hooks to whichever sub-agents define them.

### A8. Heads-up agent learns its id and the board only in act (Low, open)

`HeadsUpAgent` sets `self.me` and `self.board` in `act`
(`headsup_table.py:255-256`). If a match's first hand ends before we act,
`hand_finished` skips it (`self.me` is still `None`). After an all-in the
board is dealt without another `act`, so `self.board` is short and showdown
bluff statistics for later streets are skipped (`HandResult` has no board).
Set `self.me` in `new_hand`; record the board from the last observation
available.

### A9. Monte Carlo has no clock check (Low, open)

`HeadsUpAgent.equity` draws up to 4,000 samples to accept 500, then reruns
without range weights if fewer than 40 were accepted
(`headsup_table.py:233-251`). Measured cost: in the benchmark, heads-up p99
29.5 ms and max 49.9 ms (5 seeds in parallel); in the audit's single-process
stress test, p99 18.3 ms and max 30.4 ms on the baseline, p99 17.9 ms and max
26.5 ms after the fixes. That is a 10x margin on this machine, not a
guarantee. Fix (P0): check `time.perf_counter()` every few dozen samples and
stop at a budget (about 150 ms). This keeps decisions deterministic on any
machine fast enough never to hit the budget.

### A10. Code paths that never run (Info)

- **Push/fold.** `RangeChartAgent` switches to push/fold at an effective stack
  of 12 bb or less (`6to9table.py:228-236`). Every hand starts at 100 bb, so
  this never happens. The same holds for `Bluffer`'s 12 bb minimum.
- **Heads-up branch.** `RangeChartAgent.pre` has a 2-seat branch
  (`6to9table.py:222-227`), but `TeamAgent` sends every 2-seat hand to
  `HeadsUpAgent`.

### A11. Showdown reveal rate (Info)

9,011 of 10,216 hands that reached showdown (88.2%) were revealed. PokerKit
mucks some losing hands, so statistics built from shown cards (`shown_pre`,
`shown_air`) over-represent hands that won.

### A12. Kuhn-era files in the submission root (Info, open)

`KingStrategy`, `jackfunction.py`, `queen_agent.py` and `math strategy.py`
are not imported and pass ruff, but they ship with the submission. Move them
to `legacy/kuhn/` (P2).

## Checks that passed

| Area | Result |
| :--- | :--- |
| Hand evaluator | `cards.evaluate` vs PokerKit: 60,000 random comparisons (20,000 each with 5, 6 and 7 cards), 0 ordering or category mismatches; all edge cases correct |
| Preflop tables | `HU_ORDER` has all 169 classes exactly once and covers all 1,326 combos; all 29 range charts parse to valid classes |
| Positions | labels match the engine's seating at 2, 6 and 9 seats |
| Action-history parsing | `split_streets`: 6,000 engine-driven heads-up hands, 0 actions on the wrong street; `table_reader.street_split`: 1,500 hands at each of 2, 6 and 9 seats, 0 |
| Showdown parsing | `parse_cards`: 9,011 revealed hands, 0 mismatches with the player's own hole cards |
| Exception handlers in normal play | 2,269 decisions over 400 hands at each of 2, 6 and 9 seats: 0 exceptions swallowed, 0 faults |
| Determinism | two fresh loads with the same seed give identical payouts at 6 and 9 seats |
| `RaiseTo` legality | both agents clamp to `[min_raise_to, max_raise_to]`: 0 invalid actions in 30,780 benchmark hands |
| Latency | 0 of 44,218 benchmark decisions above 250 ms; heads-up max 49.9 ms, 6 and 9 seats max 2.1 ms |
| Table sizes | benchmark at 2, 6 and 9 seats on arena `6fcd8d3`; official validator on arena `42a81e9` |

## Risk checklist

| Risk raised at kickoff | Outcome |
| :--- | :--- |
| Bluffing and TableReader not integrated | Confirmed: A6 |
| Multiway postflop equity is a placeholder | Confirmed: A5 |
| Statistics keyed by seat instead of player id | Confirmed in `RangeChartAgent`: A4. `HeadsUpAgent` and `TableReader` key by player id. |
| Broad exception handlers | Swallow the POSIX timeout: A3. No other exception was swallowed in normal play. |
| Lifecycle hook propagation | A7, A8 |
| `RaiseTo` legal range | Pass |
| Monte Carlo against the action deadline | 10x margin, no budget: A9 |
| Legacy Kuhn files interfering | No interference: A12 |
| Hand evaluation, positions, action-history parsing | Pass |
| Cross-team interference (found during the audit) | Blocker, fixed: A2 |
| Official validator (found during the audit) | Blocker, fixed: A1 |

## Commits on `feature/math-integration`

| Commit | Change | Behavior |
| :--- | :--- | :--- |
| `d1b4f6c` | Baseline benchmark, audit tool, baseline results | no agent change |
| `889bb16` | A1: pass the official ruff check | identical over 10 seeds |
| `a6e7507` | A2: load helper modules under team-unique names | identical over 10 seeds |
| `4730c81` | Audit tool patches the module the agent actually loaded | tooling only |
| `f7289ee` | `tools/compare_runs.py`, `tools/validate_official.py` | tooling only |

## Phase 2 fixes

Branch `feature/phase2-multiway`, one commit per change; every revision
passes the official validator (template `c3091ae`, arena pin `42a81e9`) and
the current arena's contract check (`6fcd8d3`, 9 of 9), and its regression
tests in `tests_djmm/` pass under both arenas. Paired benchmark results are in
[benchmarks/phase2/summary.md](../benchmarks/phase2/summary.md).

| Finding | Commit | Fix | Evidence |
| :--- | :--- | :--- | :--- |
| A3 | `6e125de` | `safeguards.DEADLINE_ERRORS` = (`arena.match.timeout.ActionTimeoutError`, `TimeoutError`), re-raised by both `act()` methods before the broad handler | both agents re-raise both types and still fall back on other errors; in a real `run_match` with a simulated alarm the referee records timeouts, not crashes, at 2 and 6 seats; audit check PASS |
| A9 | `54d9224` | heads-up work limit (4,500 draws per decision, both passes) and a 150 ms wall-clock budget read every 16 draws, with a safe fallback | fake-clock tests stop the simulation after 32 draws and at 0 draws; 10-seed replay identical to A1 (0 of 29,454 hands changed) |
| A7 | `f2b5288` | `TeamAgent` broadcasts `new_match` and `match_finished` to both sub-agents | spies receive both hooks, also through the arena's loader; audit check PASS; replay identical to A1 |
| A8 | `893f4a1` | `HeadsUpAgent.new_hand` records our player id | a hand we never act in now updates the opponent model; 117 of 29,469 hands changed, all heads-up, as intended |
| A5 | `9139417` | `multiway.py`: Monte Carlo share of the pot against every live opponent (uniform hands, ties split 1/k, exact on the heads-up river), terminal call EV, `closes_betting`; ring `post()` uses it with thresholds 0.80 (bet) and 0.92 (raise) | `cards.evaluate` agrees with PokerKit; exact river equity equals a PokerKit enumeration; Monte Carlo matches an exact turn enumeration; the seed-1194 nut straight is never folded (A1 and A2 fold it, A3 raises to 33: `tools/fixture_1194.py`) |
| A4 | `d79a3eb` | ring statistics keyed by `player_id`, seat kept only for position | statistics follow a player across seats and count each player once per hand; audit check PASS |

Still open: A6 (`TableReader`/`Bluffer` integration, deliberately out of
scope), the board half of A8, A10-A12. Two limitations are documented in the
code rather than fixed: uniform ranges overstate our equity against players
who bet (tested separately as the conditioned-range experiment C1), and the
ring agent only counts preflop actions seen before its own preflop decisions,
because the public history has no street markers.