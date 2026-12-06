# Strategy

What the agent does on `feature/phase2-multiway` (A4 = `d79a3eb`), how well
it does, where it is weak, and what comes next. The heads-up policy and the
preflop charts are unchanged from `main` (`e0e23a3`) and serve as controls;
the ring agent's play after the flop, its opponent statistics and the
reliability safeguards changed in Phase 2. Baseline numbers are in
[benchmarks/baseline/summary.md](../benchmarks/baseline/summary.md), Phase 2
numbers in [benchmarks/phase2/summary.md](../benchmarks/phase2/summary.md);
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
situation always gets the same answer. Since Phase 2 the work is capped at
4,500 draws per decision and by a 150 ms wall-clock budget; neither changes a
decision in normal play (identical 10-seed replay).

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

The idea: tight, position-aware, raise-or-fold preflop charts and, since
Phase 2, multiway equity against the price of calling after the flop.

**Preflop.**

- Positions BTN, CO, HJ, LJ, MP, UTG1, UTG, SB, BB from the seating (verified
  at 2, 6 and 9 seats). 6-max charts for up to 6 seats, 9-max charts above.
- First in: open the position's chart to 2.5 bb from BTN or CO and 3 bb
  elsewhere, plus 1 bb per limper. In the big blind, raise limpers with TT+,
  AQs+, AKo, otherwise check.
- Facing one raise: classify the raiser's position as early, middle or late,
  shift one step looser if their raise rate is above 25.5% or tighter if
  below 10.2% (prior 17%, 20 pseudo-hands; per player id since Phase 2), then 3-bet the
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

**After the flop** (Phase 2, `multiway.py`). Until Phase 1 this was a
placeholder: a fixed equity per hand type (0.12 for anything without a pair or
flush, straights included), discounted by 0.9 per extra opponent. It folded
the nut straight in the seed-1194 hand. Now:

- **Equity** is our share of the pot at showdown against every opponent still
  in the hand (all-in players included), each holding a uniformly random hand:
  600 seeded Monte Carlo draws dealing opponents and the rest of the board
  without replacement, wins 1, losses 0, k-way ties 1/k, ranked by the
  validated `cards.evaluate`; exact enumeration of all 990 hands heads-up on
  the river. Bounded by the 150 ms decision budget.
- **Nobody has bet:** bet 60% of the pot at equity 0.80 or more, otherwise
  check. Never bluffs.
- **Facing a bet:** raise 75% of pot plus call at 0.92 or more, at most once
  per street. Otherwise call when the call gains chips:
  `equity * (pot + cost) - cost > 0` when the call ends all betting (river
  with nobody left to act, every opponent all-in, or our call puts us all-in),
  or above a margin of 0.03 of the pot after calling when more betting can
  follow.
- Uniform hands overstate our chances against players who bet, so these
  thresholds are strict (calibrated before any benchmark; see D22). The
  action-conditioned alternative is the separate experiment C1.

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

## Weaknesses, most costly first (after Phase 2)

1. **Uniform opponent ranges.** The ring agent's equity assumes every live
   opponent holds a random hand, which overstates our chances against players
   who bet or raise. The thresholds are strict to compensate; the
   action-conditioned experiment (C1) tests the alternative.
2. **No bluffing or hand reading in ring games.** The ring agent bets only
   for value and never uses `TableReader` or `Bluffer` (A6).
3. **No cross-match learning**: the arena creates a fresh agent each match,
   so every heads-up match starts from the priors and has 171 hands (in a
   10-team field) to learn in. The priors deserve tuning.
4. **Ring statistics see part of each hand**: only preflop actions before our
   own preflop decisions are counted (the public history has no streets).
5. **Showdown statistics** see only 88% of showdown hands (A11), biased
   toward winners.

## Phase 2 (done)

Reliability (A2), multiway equity and call EV (A3) and stable opponent
identity (A4), each in its own commit with regression tests, validated on
both arenas and measured on paired seeds against the random field and four
synthetic lineups; see [benchmarks/phase2/summary.md](../benchmarks/phase2/summary.md).

## Next phase (proposal)

1. **Hand reading in ring games**: conditioned ranges (if C1 holds up),
   then per-street updates from betting actions, with streets recovered by
   the validated `table_reader.street_split`.
2. **`TableReader` and `Bluffer`** behind a switch in ring postflop, after
   fixing `bluffing.py`'s import at hand time (A6) and loading both through
   the isolated loader.
3. **Heads-up**: tune the priors on synthetic heads-up opponents; keep the
   board after an all-in (rest of A8).
4. **Preflop review** of steal and blind-defence ranges against non-random
   opponents, without retuning every chart at once.
5. **Hygiene**: package layout instead of the loader, Kuhn files to
   `legacy/kuhn/`, a CI job running `tools/validate_official.py` and
   `tests_djmm`.
## How a change is accepted

1. The official validator passes (`tools/validate_official.py`), on the
   revision and on the clean submission built from it
   (`tools/build_submission.py`).
2. The regression tests pass under both arenas (`python -m pytest
   tests_djmm`), and the audit shows no new FAIL (`tools/audit_checks.py`).
3. A behavior-preserving change replays the benchmark identically, decision
   by decision (`tools/compare_runs.py`).
4. A behavior change is measured with paired 10-seed benchmarks (seeds 1-10)
   on the random field and the synthetic lineups, reporting the mean per-seed
   difference in bb/100 with its standard error, overall and per table size
   (`tools/paired_compare.py`).
5. Zero timeouts, invalid actions and crashes; act() p99 latency under
   100 ms.
6. The final choice is checked once on fresh seeds and lineups never used for
   tuning, under a rule written down before those runs (D25).