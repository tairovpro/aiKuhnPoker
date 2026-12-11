# Mission 04 research report

Branch `feature/phase4-final-optimization`, worktree
`.work/wt-phase4`, started from `f30df25` (runtime identical to H2
`700d4975`). Times are America/New_York, 11 December 2026. This report is the
summary; every run is listed in `EXPERIMENT_LOG.md`, every decision in
`DECISION_LOG.md`, and the candidates in `CANDIDATE_COMPARISON.md`.

## 1. The real competition baseline (Phase 04A)

### 1.1 Inputs and what was used

| Input | Content | Use |
| :--- | :--- | :--- |
| `InitialRunFull1-3.zip` | instructor reports (`report.json/md`, scoreboard, dashboard) and 78 replays each, with every player's hole cards | offline analysis only |
| `RandomAgentExample.zip` | an example report and replays of random agents | not needed |
| `Texas Hold'em Inital Submission.zip` | all nine teams' initial agents (source and bytecode) | only DJMM's own files were hashed; nothing else was opened or run |
| six final-submission zips | other teams' final agents | quarantined: listed and hashed, not extracted, read or run |

No instructor authorization to run or read other teams' submissions was found
in the inputs or the repository (DECISION_LOG P4-D2), so Field I and Field II
of the mission were not built from team code. Instead the opponents were
modelled from their public behavior in the official replays (§2).

Every archive passed a zip integrity test; SHA-256 hashes are in
`DECISION_LOG.md` (P4-D1). The originals were not modified.

### 1.2 Configuration, independently verified

From the report files and confirmed from the replays:

- Arena commit `6fcd8d3c` (the version in `.work/external/AIPokerArena`),
  Python 3.12.11.
- Seeds 31047982374, 42 and 1137, one tournament each.
- Table sizes 2, 6 and 9; target 1000 hands per team per size, played as
  1008 (six rounds of 84-hand tables at 2 and 6 seats, six 168-hand tables at
  9 seats); 7,056 hands per tournament, 78 tables.
- Every hand starts every player at 200 chips with blinds 1/2 (checked in all
  21,168 hands); 500 ms action timeout.
- Ranking by total chips, reported as bb/100 = 100 x chips / (2 x hands); as
  every team plays the same number of hands at each size, the three sizes
  weigh equally.
- Faults: zero timeouts, invalid actions and crashes for every team in all
  three runs.

Two independent checks:

1. Rebuilding every hand from its replay (blinds, calls, raises, folds) and
   summing payouts reproduces every team's official chips and hands at every
   table size in all three runs, and every hand's payouts are consistent with
   the chips each player committed (0 inconsistent hands).
2. Running our copy of the arena with the official seeds and the official
   folder and team names (DJMM plus eight opponent models, §2) dealt exactly
   the official cards: 21,168 of 21,168 hands match in players, seats, hand
   seeds, hole cards, stacks, blinds and button, and the boards agree on every
   card both revealed (`tools/phase4/verify_deals.py`).

### 1.3 DJMM's actual results (A2 `893f4a13`)

| Run (seed) | Rank | Chips | bb/100 | 2 seats | 6 seats | 9 seats |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 (31047982374) | 4 / 9 | +4,602 | +76.09 | +81.40 | +68.80 | +78.08 |
| 2 (42) | 5 / 9 | +6,170 | +102.02 | +199.45 | +82.39 | +24.21 |
| 3 (1137) | 3 / 9 | +10,115 | +167.25 | +221.33 | +13.79 | +266.62 |
| All three | | +20,887 | +115.12 | +167.39 | +54.99 | +122.97 |

The previously reported results are confirmed exactly. The winners scored
+182 to +226 bb/100 (Bluff Protocol) and +53 to +209 (BluffBaffoons). DJMM's
heads-up result was the best in the class on average; its 6-seat result was
its weakest and the most variable.

### 1.4 Where A2 won and lost (three runs pooled; bb/100 within each group)

- **Position.** 2 seats: big blind +219.6, small blind +115.2. 6 seats: early
  +74.8, late (cutoff and button) +54.4, big blind +74.8, small blind −3.2. 9
  seats: early +123.2, late +234.4, big blind −3.0, small blind +26.5.
- **How the hand ended.** Showdowns won heavily at every size (+829, +565 and
  +1,424 bb/100 of those hands at 2, 6 and 9 seats). Folding after the flop
  cost 300–620 bb/100 of the hands concerned.
- **Starting-hand strength** (six buckets by heads-up percentile). At 6 seats
  the top 5% earned +915 and the next 10% +247, but hands ranked 15–30% lost
  −84 (447 hands).
- **Opponents on the flop.** Results were positive for 1, 2, 3 and 4+
  opponents at every size; most 6- and 9-seat hands ended preflop (2,272 and
  2,475 of 3,024).
- **Value betting.** After the flop with nobody betting, A2 at 6 seats bet
  only 0.3% of hands whose equity against a random hand was 0.30–0.50, 0.8%
  at 0.50–0.65 and 18% at 0.65–0.80. It bet 54% at 0.80–0.90 and 78% at 0.90 or
  more (n = 400, 360, 308, 181, 96). At 9 seats the shares were similar.
  This is the placeholder evaluator that Mission 03 replaced.
- **Facing bets.** At 6 seats A2 folded 63% of hands with 0.50–0.65 equity
  against a random hand, 22% at 0.65–0.80 and 8% at 0.80–0.90 (n = 116, 138,
  84). It folded 76% against bets larger than 0.75 of the pot (n = 70).
- **Facing one preflop raise.** At 6 and 9 seats, with a top-15% starting
  hand, A2 folded 49 of 58 times against raises of at most 3 big blinds and
  38 of 40 times against raises of 3–6 big blinds. 292 of the 647 single
  raises it faced came from one opponent (C6), the loosest raiser in the class.

Counterfactual chip values of changed historical decisions are not treated as
evidence; every change below was measured in fresh simulations.

### 1.5 The opponents

Measured from public actions in the replays (hole cards were used only to
measure how strong the hands they bet were). Aliases: C1–C8 (the mapping to
teams is kept out of the repository with the other replay-derived data).

| Alias | 6–9 seat style (VPIP / PFR, after the flop) | Heads-up style |
| :--- | :--- | :--- |
| C1 | loose-passive (50% / 5%); every raise is an all-in, 90% of them with better-than-random hands | similar |
| C2 | tight-aggressive (21–25% / 10–16%); bets 0.65 pot, rarely weak | loose-aggressive (55% / 43%) |
| C3 | tight (16% / 4%); aggressive after the flop, bets 0.5 pot | tight |
| C4 | moderate (19–33% / 12–20%); passive after the flop, almost never bluffs | very loose (90% / 67%) |
| C5 | calling station (82% / 7%); folds to 22–27% of bets | station |
| C6 | loose-aggressive (39–48% / 21–23%); bets 1.2 pot, 13–26% of bets weak, a quarter of raises all-in | hyper-aggressive |
| C7 | extremely tight (5–6% / 0%) but bets weak hands after the flop | extremely tight |
| C8 | tight (23% / 6%); aggressive after the flop with strong hands only, folds to 59–64% of bets | folds to 82% of bets |

A2's chip flow (each hand's result split among the opponents in proportion to
their opposite results) shows most of its 6- and 9-seat profit came from C5.
At 6 seats it lost to C3 (−1,088 chips) and C8 (−611).

## 2. How candidates were measured

- **Class field** (primary): DJMM plus eight models of the original class
  opponents, seated as in the official tournament (9 teams, the official
  schedule). Each model plays the action frequencies its team showed in the
  three official runs, by table size, position class, street, preflop raise
  count or bet size faced, number of opponents and hand-strength bucket
  (`benchmarks/clone_opponent.py`, built by `tools/phase4/replay_analysis.py`).
  On the official seeds this field reproduced A2's real result (+120.0
  against +115.1 bb/100) and dealt exactly the official cards.
- **Class field v2**: the same models with five bands for the bet faced
  (0.45 / 0.7 / 0.9 / 1.3 pot) instead of two. v1 cannot see the difference
  between 0.6-, 0.8- and 1.0-pot bets; v2 can (DECISION_LOG P4-D9).
- **Robustness fields**: the six Mission 03 fields (value-heavy, all stations,
  bluffers, mixed, synthetic, random; ten teams). They contain opponent types
  the class did not have, such as players who raise random hands half the
  time.
- **Protocol** (preregistered, EXPERIMENT_LOG §0): paired seeds, seeds as the
  independent unit, standard errors from per-seed differences. Screening on
  class seeds 4001–4010 and robustness seeds 4001–4004; confirmation on fresh
  seeds (class 5001–5016, others 5001–5006). The official seeds were used only
  for calibration. Codex's sealed holdout was not touched.
- **Per-opponent chip flow** (`tools/phase4/chip_flow.py`) and changed-decision
  diagnostics (`tools/diagnose_runs.py`) for every accepted change.

## 3. What changed in the agent

Only the 3–9-seat module (`6to9table.py`) and the equity engine
(`multiway.py`) changed. The heads-up module, the preflop charts and the
call classification are H2's. Every change is a module constant whose H2
value reproduces H2 exactly (P0: 52,023 identical decisions).

1. **Opponent ranges when facing a bet** (`RANGE_MODEL`,
   `RANGE_FACING_ONLY`). When we face a bet, the equity simulation deals each
   live opponent a hand from a narrowed range instead of a random hand:
   - a player who raised preflop this hand holds a hand from the best
     (smoothed PFR) share of starting hands;
   - a player who called holds one from the best (smoothed VPIP) share;
   - a big blind who only checked keeps a random hand.

   Rates are per player id, counted from the complete public history of every
   finished hand at the table. With nobody betting, equity stays against
   random hands. This answers the diagnosed H2 leak: against the class's tight
   players, calls based on random-hand equity lost (−2,829 chips in 92
   changed hands on the calibration seeds). Using ranges for our own betting
   decisions as well (X9) lost value bets on the value field, so it was
   restricted to facing bets.
2. **Robust starting ranges** (P4-002: `VPIP_PRIOR` 0.70, `PFR_PRIOR` 0.30,
   `LOOSE_CUTOFF` 0.35 for raisers, `LOOSE_VPIP` 0.70 for callers). The arena
   gives every table a fresh agent, so each table starts with no data and the
   priors dominate its first few dozen hands. A player now starts close to
   random and is narrowed only as the table shows tight play. A player who
   raises 35% or enters 70% of hands keeps a random hand: raising that often
   is not strength-based. No class player raised that often at 6–9 seats;
   the most aggressive raised 21–23%. This removed the synthetic-field loss
   that P4-001 showed against random-hand raisers.
3. **Value betting** (`BET_EQ` 0.55 → 0.50, `BET_SIZE` 0.6 → 0.8 pot). The
   real class players called bets of 0.7–0.9 pot nearly as often as
   0.45–0.7-pot bets (weak hands folded 52% against 47%). On v2, 0.8-pot bets
   beat 0.6-pot bets by +27.22 ± 7.04 bb/100 and 1.0-pot bets by +12.5. The
   1.0-pot advantage seen on v1 was an artifact of its coarse bands.

## 4. Results

Fresh confirmation seeds, paired against H2 (details and all fields in
`CANDIDATE_COMPARISON.md`):

| Candidate | Class field | value | stations | bluffers | mixed | synthetic | random |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **P4-002** `c84b838` | **+50.92 ± 3.92** | +103.87 | +94.99 | −1.20 ± 2.36 | +6.74 | +7.76 | +12.85 |
| P4-003 `13061b6` | +31.33 ± 1.55 | +102.05 | +92.00 | −0.27 ± 2.12 | +6.13 | +7.61 | +13.93 |
| P4-001 `524356a` | +58.83 ± 3.31 | +101.89 | +74.57 | −3.49 ± 3.77 | −0.34 | −9.33 | +18.06 |

Against A2 on the class field: H2 +13.54 ± 6.76, P4-002 +64.46 ± 7.00. P4-002
by table size against H2: 2 seats 0 (unchanged), 6 seats +63.56 ± 8.40, 9
seats +89.21 ± 9.21. Zero timeouts, invalid actions or crashes in 110 Phase 4
benchmark runs (2.44 million hands, 4.07 million of our decisions). The
worst p99 decision time was 48 ms; the largest single decision took 284 ms,
recorded while about 34 benchmark processes shared 32 hardware threads.
P4-002's own worst was 177 ms.

## 5. Rejected or not adopted, and why

| Change | Evidence (bb/100, against the stated reference) | Reason |
| :--- | :--- | :--- |
| Ranges in every decision (X9) | value field −53.62 ± 18.82 vs H2 | lost value bets against stations sharing a pot with tight players |
| P4-001 priors (VPIP 0.40, PFR 0.17), no cutoffs | synthetic −23.25 ± 3.86 vs H2 | overstated random-hand raisers; fixed in P4-002 |
| Bets of 1.0 pot | v2 class: 0.8 pot beat 1.0 by +12.49 ± 7.58 | v1 advantage was an artifact of its coarse size bands |
| Raise threshold 0.70 (X4a, X9r70) | −1.17 ± 2.55; X9 +18.40 vs X9 alone +19.43 | no effect |
| Preflop defence vs one small raise (X10b, X9d8) | +2.72 ± 3.77; +3.90 ± 3.38 over X9 | not significant |
| Faster-adapting priors (X9v50) | −2.84 ± 1.90 vs X9 | no gain |
| Call premium scaled by bet size, on H2 (X6a/b/c) | class +13 to +35, but on top of P4-002 synthetic −11.59 ± 3.27 (0.08) and −41.22 ± 7.53 (0.15) | over-folds against random bettors |
| Wide priors alone, cutoffs alone (P4-001w, L5, L35, L35v70) | synthetic −12.6, −19.9, −5.9, −18.8; class +49.3, +48.9, +41.6, +53.4 | each failed one of the two fields; the combination (P4-002) passed both |

Not attempted: CFR or other learned strategies (out of scope by the Mission 03
rules and the overnight time box); bluffing (no fold-equity experiment was
run; the agent still bets only for value); heads-up changes (heads-up was the
class's best result and was preserved).

## 6. Does it generalize?

- **Table sizes.** The ring changes help at both 6 and 9 seats (fresh class
  seeds +63.6 and +89.2). 2-seat play is identical to A2 by construction.
- **Opponent types.** Large gains against callers (value +104, stations +95)
  come mainly from the larger value bets. Against bluffers, random players
  and mixed fields the effect is near zero to mildly positive. No field is
  significantly negative on fresh seeds.
- **Concentration.** Against the class models, P4-002's gain over H2 comes
  from all eight opponents. The calling-station model (C5) supplies about
  half of it at 6 and 9 seats. The range model's own gain over P4-003
  (+19.6) is spread over C1, C2, C3, C5 and C6.
- **What is not known.** How the final submissions play. The models describe
  the initial agents.

## 7. Recommendation

Consider submitting **P4-002, commit
`c84b83872c27784105101bdcde0b82de0d53826f`** (branch
`feature/phase4-final-optimization`). A clean build is at
`.work/submission/P4-002`, and the ZIP and its hashes are listed in
`coordination/candidate_manifest.json`. If reviewers prefer the simplest
change, P4-003 (`13061b6`) keeps two thirds of the class-field gain without
the opponent model. Neither is approved for submission by this report: Codex's
independent evaluation and Max's decision are still required.
