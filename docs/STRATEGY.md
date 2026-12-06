# Strategy

What the agent does today (`main` = `e0e23a3`; the Phase 1 fixes replay
identically over 10 seeds), how well it does, where it is weak, and the plan
for Phase 2. Numbers come from the 10-seed field benchmark in
[benchmarks/baseline/summary.md](../benchmarks/baseline/summary.md);
defects are referenced by their IDs in
[ENGINEERING_AUDIT.md](ENGINEERING_AUDIT.md).

## Routing

`TeamAgent` (`agent.py`) sends every hand at a 2-seat table to
`HeadsUpAgent` (`headsup_table.py`) and every hand at 3 or more seats to
`RangeChartAgent` (`6to9table.py`). `TableReader` and `Bluffer` exist but are
not called (A6).

## Heads-up: `HeadsUpAgent`

The idea: estimate equity by Monte Carlo against the range this opponent
would play the way they did, then compare it with pot odds.

**Opponent model**, kept per player id for the current match (the arena
creates a fresh agent each match). Every rate is shrunk toward a prior worth
8 pseudo-observations, `(k + prior * 8) / (n + 8)`:

| Statistic | Prior | Used for |
| :--- | ---: | :--- |
| raises when first to act preflop | 0.55 | width of their opening range |
| re-raises when facing a raise | 0.12 | width of their 3-bet range |
| folds to a preflop raise | 0.40 | width of their calling range; when to steal or 3-bet light |
| folds to a postflop bet | 0.40 | bluff frequency; "calling station" below 0.25 |
| bets with nothing, from shown hands | 0.30 (6 pseudo-obs.) | how much weight a bet gives to air |

Hands they raised preflop and later showed widen the estimated opening range
when they show weak cards.

**Range.** Preflop actions set a percentile width over the 169 hand classes
(open: opening rate; 3-bet: 3-bet rate; 4-bet: half that; call: 1 minus fold
rate, at least 15%; limp: 90%). Classes inside the width weigh 1, the rest
0.04. On each later street where they bet, hands with no pair using a hole
card and no flush or open-ended straight draw are multiplied by the bluff
weight; where they called, by 0.35 (0.7 against players who fold to bets 30%
of the time or less).

**Equity.** Rejection sampling: up to 4,000 draws to accept 500 opponent
hands according to the range weights, evaluated with `cards.evaluate`. The
random generator is seeded from hand id, seat and history length, so the same
situation always gets the same answer.

**Preflop.**

- Small blind, first in: raise to 2.5 bb with the top 75% of hands (95%
  against players who fold to raises more than 60%, 60% against players who
  3-bet more than 30%), otherwise fold.
- Big blind after a limp: raise to 4 bb with the top 30%, otherwise check.
- Facing a raise: re-raise when equity is at least 0.58 (one raise), 0.62
  (two) or 0.55 (three or more), to 3.5x in position or 4x out of position,
  2.3x, or all-in. Against a player who folds to raises more than 55%,
  3-bet the top 45% with probability 0.4. Otherwise call when equity times a
  realization factor (0.9 in position, 0.8 out) covers the pot odds.

**After the flop.**

- Nobody has bet: bet 66% of the pot with equity 0.72 or more (80% against
  calling stations, the full pot on the river at 0.85 or more), 45% of the pot
  at 0.58 or more. Against calling stations never bluff. Otherwise bluff half
  the pot: as preflop raiser on the flop with probability 0.35 + 0.4 x their
  fold rate; with weak hands, with probability (fold rate - 0.3) x 1.3 in
  position or x 0.9 out of position.
- Facing a bet: raise 80% of the pot with equity 0.82 or more (0.88 on the
  river); call when equity covers the pot odds (scaled by 0.93 out of
  position before the river).

**Sizing.** Targets are rounded and clamped to the legal
`[min_raise_to, max_raise_to]`; a target of 55% or more of the maximum
becomes all-in.

## 3 to 9 seats: `RangeChartAgent`

The idea: tight, position-aware, raise-or-fold preflop charts, and a simple
made-hand table after the flop.

**Preflop.**

- Positions BTN, CO, HJ, LJ, MP, UTG1, UTG, SB, BB from the seating (verified
  at 2, 6 and 9 seats). 6-max charts for up to 6 seats, 9-max charts above.
- First in: open the position's chart to 2.5 bb from BTN or CO and 3 bb
  elsewhere, plus 1 bb per limper. In the big blind, raise limpers with TT+,
  AQs+, AKo, otherwise check.
- Facing one raise: classify the raiser's position as early, middle or late,
  shift one step looser if their raise rate is above 25.5% or tighter if
  below 10.2% (prior 17%, 20 pseudo-hands; but see A4), then 3-bet the
  bucket's value range (3x in position, 4x out, plus one per cold caller, at
  most two) or call its calling range (big-blind defence ranges in the BB,
  one step tighter in the SB) if the call is at most 25% of the stack or the
  hand is premium (QQ+, AK).
- Facing a 3-bet: as the opener 4-bet QQ+ and AK, otherwise KK+ and AKs, to
  2.3x (all-in if that commits 35% of the stack); call JJ-99, AQs, AJs, KQs
  (opener) or QQ-TT, AKo, AQs if the call is at most 25% of the stack.
- Facing a 4-bet or more: all-in with KK+ and AKs, call with QQ and AKo,
  fold the rest.
- A push/fold mode for stacks of 12 bb or less never runs, because every hand
  starts at 100 bb (A10).

**After the flop** (placeholder, A5). A fixed equity per hand type (0.8 strong
made hands, 0.6 top pair, 0.12 for anything else, including straights),
discounted by 0.9 per extra opponent. Unopened: bet 60% of the pot at 0.55
or more. Facing a bet: raise 75% at 0.78 or more, call when equity beats pot
odds by 0.03.

## Not wired in yet

- **`TableReader`** keeps profiles per player id (VPIP, preflop raise, 3-bet,
  fold to raise and to 3-bet, fold to bet, c-bet, fold to c-bet, aggression,
  went to showdown, bluff rate) and turns an observation into a `TableRead`:
  pot odds, stack-to-pot ratio, position, board texture, who has the
  initiative, and how likely the remaining opponents are to fold to a bet of
  a given size.
- **`Bluffer`** picks a bluff size among 0.33, 0.5, 0.75 and 1.0 pot by
  expected value from that fold estimate and the hand's draw equity, and
  passes unless the best EV exceeds 2% of the pot. It never bluffs a hand with
  showdown value or a known calling station, or into more than two opponents.
  It targets a bluff share of f/(1 + 2f) of its bets for a bet of f x pot,
  adjusts for street, draws, blockers, position, the table's fold rate, its
  own recent balance and the match score, and mixes with a seeded random
  draw. Preflop it adds an occasional light 3-bet against raisers who fold to
  3-bets 60% of the time or more.

Both need small fixes before use (A6, A7).

## Results so far

Against the arena's nine random agents, 10 seeds, 30,780 hands:

| Table size | bb/100 |
| ---: | ---: |
| 2 | +340.42 |
| 6 | +255.15 |
| 9 | +214.37 |
| all | **+269.98** (seed SD 70.75, SE 22.37) |

Zero timeouts, invalid actions and crashes; first in 4 seeds, second in 4,
third in 2. The best random agent made +38.50 bb/100.

What this does **not** show: the random agents do not adapt, punish
predictable lines or play ranges, so tight play beats them easily. The ring
agent folds most hands preflop: it made 622 flop decisions in 10,260 six-seat
hands and 87 in 10,260 nine-seat hands. Against the class, its postflop play
(A5) and blind defence should matter far more.

## Weaknesses, most costly first

1. **Ring postflop** is a placeholder (A5): straights, kickers and board
   pairing are ignored, and it never bluffs.
2. **Ring opponent model** mixes players (A4), so its range adjustments are
   noise.
3. **No cross-match learning**: the arena creates a fresh agent each match,
   so every heads-up match starts from the priors and has 171 hands (in a
   10-team field) to learn in. The priors deserve tuning.
4. **Showdown statistics** see only 88% of showdown hands (A11), biased
   toward winners.
5. **Reliability edge cases**: hidden timeouts on Linux (A3), no time budget
   (A9).

## Phase 2 plan

Rules: one change per commit; every change explainable in this file and in
[DECISION_LOG.md](DECISION_LOG.md); measured before merging; nothing tuned to
one seed or only to the random field.

**P0, reliability (small, ship first).**

1. Re-raise `TimeoutError` in both `act` methods (A3).
2. Time-box Monte Carlo at about 150 ms (A9).
3. Forward `new_match` and `match_finished`; set `self.me` in `new_hand`
   (A7, A8).
4. Key ring statistics by player id (A4).

Items 1 to 3 should replay identically to the baseline (`compare_runs.py`);
item 4 changes decisions and is measured like P1.

**P1, strength (only with measurement).**

1. Ring postflop: Monte Carlo equity against every live opponent, with each
   opponent's hand drawn from the range their preflop action implies (the
   same charts, widened for random-looking players), reusing the validated
   `cards.evaluate` and the heads-up sampling code; decisions by EV against
   pot odds instead of fixed thresholds.
2. Integrate `TableReader` (fold-to-bet estimates per player) and `Bluffer`
   behind a switch, starting with ring postflop, where the agent never bluffs.
3. Preflop review: steal and blind-defence ranges, which the random field does
   not test.

**P2, hygiene.** A package layout instead of the loader shim, Kuhn files to
`legacy/kuhn/`, a CI job running `tools/validate_official.py`.

## How a change is accepted

1. The official validator passes (`tools/validate_official.py`).
2. The audit shows no new FAIL (`tools/audit_checks.py`).
3. A 10-seed field benchmark with the baseline's seeds (1 to 10), so both
   runs face the same schedule and seeded deals. Report the per-seed
   difference in bb/100, overall and per table size, with its standard
   error. Accept an improvement larger than twice that standard error, or a
   behavior-neutral change shown identical by `compare_runs.py`.
4. Zero timeouts, invalid actions and crashes; heads-up p99 latency under
   100 ms.
5. A second opponent pool beyond random agents, so the change does not just
   fit the random field: the arena's AlwaysRaise agent, a calling station, a
   tight-aggressive rules bot, and our own baseline `e0e23a3`.
