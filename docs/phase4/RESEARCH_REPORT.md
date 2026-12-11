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
