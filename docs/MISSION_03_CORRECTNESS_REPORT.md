# Mission 03A: correctness report

Branch `feature/phase3-correctness-value`. Every claim below is backed by a
test in `tests_djmm/` (run under both arenas, `6fcd8d3` and the
template-pinned `42a81e9`) or by an engine check named here.

## Public API semantics relied on

From arena `6fcd8d3` (`src/arena/games/holdem.py`; identical in `42a81e9`
except the 6-seat limit):

- `Observation.pot` is the total of every player's chips in the hand;
  `current_bet` is the largest bet on this street; `amount_to_call` is that
  minus our street bet.
- `PublicPlayerState.committed` is the player's total for the hand
  (starting stack minus stack); per-street bets are not exposed. `all_in`
  means a stack of 0 without having folded.
- `RaiseTo(amount)` is the player's total bet on the current street.
- `HandResult.action_history` is the complete public history of the hand as
  (seat, player_id, action), with no street markers and no blind posts.
- Every hand starts at 200 chips, blinds 1/2, no ante, button in the last
  seat (heads-up the button posts the small blind). With equal stacks a call
  can never be partial and no side pot can form; the agent still handles
  both, and the tests build them with unequal starting stacks.

## Bug 1: the ring agent folded the nut straight (A2, submitted)

- **Cause.** `6to9table.equity()` was a placeholder, not an evaluator: a fixed
  number per hand type (0.8 two pair or better with a hole card, 0.6 or 0.4
  for top or lower pair, 0.62 or 0.3 for pocket pairs, 0.35 for a flush draw,
  otherwise 0.12), with no straight detection, multiplied by 0.9 per extra
  opponent. A made straight scored 0.12.
- **Effect.** Official arena hand seed 1194, six seats: holding Ah Kc on
  9d 6h Qs Tc Jc (the highest straight; no flush or full house is possible),
  facing 9 into 23 on the river, A2 folds. Exact equity against one random
  hand is 1 - 9/990/2 = 0.99545 (only the nine A-K combinations tie); even
  against a tying hand, calling gains 0.5 x 32 - 9 = +7 chips.
- **Fix.** `multiway.showdown_equity` (recovered from A3, `9139417`): share of
  the pot against every live opponent with uniformly random hands, ties
  split, ranked by the PokerKit-validated `cards.evaluate`; exact on the
  heads-up river. Wired in by E1 `006d7ce` with A2's value policy unchanged.
- **Evidence.** `tools/fixture_1194.py` on the clean builds: A2 `Fold()`, H2
  `RaiseTo(33)`. The equity equals 1 - 9/1980 exactly
  (`test_nut_straight_equity_is_exactly_one_minus_half_the_ties`).

## Bug 2: "our call puts us all-in" treated as terminal (A3, Phase 2)

- **Cause.** A3's `multiway.closes_betting` returned true whenever calling
  used our whole stack, before checking whether any opponent could still act.
  An opponent behind us can still call into the pot we contest, so the pot was
  not fixed. Its EV also used `pot + cost`, which counts chips a partial call
  cannot win, and it ignored the big blind's preflop option.
- **Fix.** `multiway.classify_call` (`42d0af1`) reports the real cost, whether
  the call is partial, the eligible pot (each player's contribution capped at
  our own total), who can still act, whether the round closes, and whether any
  chip can still enter our pot. A call is terminal only if nobody can act after
  it and no later street has two players able to bet into our pot. E2
  `6f21287` uses exact EV only for terminal calls and keeps A2's margin rule
  elsewhere.
- **Evidence** (`test_call_state.py`, `test_ring_policy.py`, engine-built
  states): all-in call with the big blind still to act, not terminal; river
  call that closes betting, terminal with eligible pot 32; every opponent
  all-in, terminal; partial call (stacks 30 vs 200), eligible pot 60 instead of
  130; covered side pots (stacks 50/120/200), eligible pot 290; dead money
  from folded players counted, folded players not competing; the big blind's
  option keeps a limped pot open; a flop call that closes the round is not
  terminal. Behavioral tests: a terminal call at equity 0.30 against a price
  of 0.281 calls (E1 folds); going all-in on the flop with a player behind at
  equity 0.50 against a price of 0.4925 folds (A3 would call); a partial flop
  call at equity 0.45 folds (A3's formula would show +14.9 chips).

## Bug 3: ring opponent statistics mixed players and missed actions

- **Cause.** A2's `RangeChartAgent` kept [hands seen, preflop raises] per
  *seat*, while the arena moves every player to a new seat each hand; and it
  counted only the actions it saw before its own preflop decisions, so
  anything after our fold or our last preflop action was missed and the
  denominator depended on our position. `hand_finished` was an alias of
  `new_hand` and threw the complete history away.
- **Fix.** H1 `8fc7395` (A4's change): key by `player_id`. H2 `700d497`:
  `history.split_rounds` rebuilds the betting rounds from the public history
  and the starting stacks, button and blinds of the `new_hand` observation;
  `hand_finished` then counts every opponent once per hand and each preflop
  raise once. Blind posts are not actions, postflop raises are not preflop
  raises, and a repeated callback does not count twice.
- **Evidence.** `test_history.py`: in 400 random engine hands at each of 2, 3,
  6 and 9 seats (folds, calls, raises, all-ins; unequal stacks in half), every
  action is assigned to the engine's own street. `test_identity.py`: a raise
  after our fold is counted; limps, blinds and a flop bet are not preflop
  raises; statistics follow players across seats; in a real 40-hand 6-seat
  match every opponent is seen exactly 40 times.
- **Limitation.** The model still holds only preflop raise frequency; Mission
  03 does not add other statistics (no new opponent-range model).

## Bug 4: the clean submission build omitted a new module (tooling)

- **Cause.** `tools/build_submission.py` copied a fixed file list, which did not
  include `history.py`; the clean build of H2 failed to load. The official
  validator did not catch it because it stages the whole repository.
- **Fix** (`95fc258`). The builder reads the helper list from `agent.py` and
  fails unless the built directory loads through the arena's loader;
  `test_build.py` checks that every module the agent loads is shipped. The
  submitted A2 has no `history.py` and was not affected.

## Equity engine: oracle tests

`test_multiway.py`, under both arenas:

- `cards.evaluate` orders 1,500 random hand pairs exactly like PokerKit.
- Exact heads-up river equity equals an enumeration over all 990 opponent
  hands ranked by PokerKit, in seven spots: two random, a nut flush with a
  straight flush possible, a wheel, a full house against board trips, a kicker
  decision and the seed-1194 nut straight.
- Monte Carlo agrees with an exact turn enumeration (within 0.015 with 20,000
  draws) and with an independent PokerKit simulation with two, three and four
  opponents (within 0.03).
- Draws never deal a card twice and never deal a known card.
- Board-only hands split 1/(k+1) for 1-5 opponents; an unbeatable hand has
  equity 1 for 1-8 opponents; equal seeds give equal results; the work limit
  (600 draws) and the 150 ms budget hold.

## Preserved from A2

Runtime budget (`safeguards.Budget`), the timeout re-raise, legal-action
handling (`rz` clamps to the legal range; fallback check, call, fold),
seeded determinism and module isolation (`agent._load_local`) are unchanged.
The heads-up agent and the preflop charts are unchanged.
