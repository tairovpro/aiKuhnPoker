# Mission 03B: value-policy ablation

Which part of the Phase 2 value policy cost chips, measured one factor at a
time. Plan, seeds and criteria were committed before any run
([MISSION_03_DECISION_LOG.md](MISSION_03_DECISION_LOG.md), M3-D5 to M3-D9).

## Design

- **Levels from the source revisions.** A2's `post()`: bet at equity 0.55,
  raise at 0.78, no limit on raises per street. A3's `post()` (`9139417`):
  0.80, 0.92, one raise per street.
- **Two steps.** First the correctness chain, each step against the previous
  one: E1 (equity only), E2 (terminal-call EV), H1 and H2 (opponent
  statistics). Then a full 2x2x2 factorial of the three value-policy factors
  on H2 (`700d497`), set by `--set` overrides of `6to9table.py`, so that
  equity, call rule, opponent model, sizes, preflop, the heads-up agent,
  arena, opponents, seeds and hand counts are identical across the eight
  runs of every field.
- **Fields.** `value` (4 tags, 3 nits, 2 calling stations), `stations` (9
  calling stations), `bluffers` (2 aggressive random agents, 4 bluffers,
  2 maniacs, 1 station), `mixed`, `synthetic`, `random` (the arena's random
  agents). Screening seeds 1-10, 3,078 hands per seed for our agent.
- **Statistics.** Paired by seed; mean ± SE with a 95% t interval;
  factorial effects with +/-1 coding (main effect = mean of the four high
  runs minus the four low runs). Pooled values give each field equal weight.
  Overall bb/100 weights the 2, 6 and 9-seat tables equally, as the
  tournament does; the ring agent's changes cannot affect heads-up play.
- **Diagnostics.** `tools/diagnose_runs.py`: bet frequency when nobody has
  bet (and when a calling station is still in the hand), responses to bets,
  bet and raise sizes, showdown chips, chips by last street, and chips in
  hands whose decisions changed, grouped by the first changed decision.
  These describe what changed; they do not by themselves prove causation.

## Results: screening (seeds 1-10)

Overall bb/100, paired difference against A2, mean ± SE [95% t interval];
`*` above +2 SE, `-` below -2 SE. Full table with per-field values:
[benchmarks/mission03/screening_effects.csv](../benchmarks/mission03/screening_effects.csv).

| Config | value | stations | bluffers | mixed | synthetic | random | pooled |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| E1 | +147.01 ± 11.19 * | +602.09 ± 39.62 * | +8.46 ± 4.86 | +43.67 ± 9.48 * | +54.84 ± 11.17 * | +15.69 ± 6.15 * | +145.29 ± 7.40 |
| E2 | +145.39 ± 11.32 * | +601.56 ± 39.69 * | +9.46 ± 4.84 | +42.99 ± 9.36 * | +55.38 ± 10.40 * | +15.74 ± 5.90 * | +145.09 ± 7.37 |
| H1 | +145.07 ± 11.33 * | +601.89 ± 39.68 * | +9.90 ± 5.19 | +50.38 ± 11.98 * | +61.52 ± 11.83 * | +15.64 ± 10.50 | +147.40 ± 7.68 |
| H2 = F000 | +144.60 ± 11.50 * | +601.86 ± 39.67 * | +9.45 ± 4.37 * | +52.43 ± 11.40 * | +60.39 ± 11.11 * | +15.34 ± 11.24 | +147.35 ± 7.65 |
| F100 | -17.11 ± 10.43 | +391.77 ± 30.25 * | +8.77 ± 4.18 * | +43.00 ± 11.79 * | +50.66 ± 12.41 * | +8.71 ± 12.39 | +80.97 ± 6.43 |
| F010 | +136.31 ± 10.94 * | +580.32 ± 36.75 * | +9.58 ± 4.36 * | +51.01 ± 10.46 * | +60.93 ± 10.39 * | +12.77 ± 11.43 | +141.82 ± 7.14 |
| F001 | +143.08 ± 11.46 * | +601.57 ± 39.62 * | +9.45 ± 4.37 * | +52.70 ± 11.25 * | +60.47 ± 11.09 * | +15.34 ± 11.24 | +147.10 ± 7.63 |
| F110 | -25.98 ± 8.15 - | +356.21 ± 25.12 * | +8.89 ± 4.17 * | +38.97 ± 11.27 * | +50.58 ± 12.20 * | +8.66 ± 11.84 | +72.89 ± 5.60 |
| F101 | -19.20 ± 9.63 | +391.38 ± 30.20 * | +8.77 ± 4.18 * | +42.44 ± 12.16 * | +50.74 ± 12.40 * | +8.71 ± 12.39 | +80.47 ± 6.41 |
| F011 | +135.63 ± 10.94 * | +580.32 ± 36.75 * | +9.58 ± 4.36 * | +51.01 ± 10.46 * | +61.02 ± 10.38 * | +12.77 ± 11.43 | +141.72 ± 7.14 |
| F111 (A3 policy) | -26.91 ± 7.82 - | +356.21 ± 25.12 * | +8.89 ± 4.17 * | +38.79 ± 11.28 * | +50.67 ± 12.18 * | +8.66 ± 11.84 | +72.72 ± 5.59 |

### Correctness chain, step by step (pooled over six fields)

| Step | Against | Pooled difference | Notes |
| :--- | :--- | ---: | :--- |
| M0 (engine loaded, unused) | A2 | identical | 0 of 26,822 (value) and 29,453 (random) hands changed |
| E1 (equity) | A2 | +145.29 ± 7.40 | positive on every field |
| E2 (terminal EV) | E1 | -0.21 ± 0.45 | value -1.63 ± 0.37, stations -0.54 ± 0.23, others zero |
| H1 (player id) | E2 | +2.32 ± 1.81 | not significant |
| H2 (complete history) | H1 | -0.05 ± 0.77 | not significant |

### Factorial effects (H2 base; A2 level to A3 level)

| Effect | value | stations | bluffers | mixed | synthetic | random |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| bet threshold (B) | -162.21 ± 11.22 - | -217.13 ± 16.53 - | -0.69 ± 0.83 | -10.99 ± 3.09 - | -10.04 ± 5.39 | -5.37 ± 4.02 |
| raise threshold (R) | -8.08 ± 2.61 - | -28.38 ± 5.69 - | +0.12 ± 0.12 | -2.69 ± 1.59 | +0.23 ± 1.17 | -1.31 ± 1.15 |
| raise cap (C) | -1.31 ± 0.70 | -0.17 ± 0.12 | 0.00 | -0.12 ± 0.08 | +0.08 ± 0.09 | 0.00 |
| B x R | -0.21 ± 1.04 | -6.99 ± 2.07 - | 0.00 | -1.14 ± 0.96 | -0.31 ± 0.46 | +1.26 ± 0.90 |
| B x C | -0.20 ± 0.20 | -0.02 ± 0.02 | 0.00 | -0.25 ± 0.21 | 0.00 | 0.00 |
| R x C | +0.50 ± 0.40 | +0.17 ± 0.12 | 0.00 | +0.03 ± 0.09 | 0.00 | 0.00 |
| B x R x C | +0.08 ± 0.13 | +0.02 ± 0.02 | 0.00 | +0.16 ± 0.22 | 0.00 | 0.00 |

Reading: the bet threshold is the dominant factor; raising it from 0.55 to
0.80 costs 162 bb/100 on the value field and 217 on the stations field. The
raise threshold costs 8 and 28 there. The raise cap does essentially
nothing. One interaction is detectable (bet x raise threshold on stations,
-7), small next to the main effects, so the effects are close to additive
here but this was measured, not assumed. A3's value policy (F111) reproduces
the Phase 2 regression: -26.91 ± 7.82 against A2 on the value field.

### Value extraction (6 and 9 seats, seeds 1-10)

| Field | Config | Bets when nobody has bet | Facing a bet: fold / call / raise | Our showdown chips |
| :--- | :--- | ---: | :--- | ---: |
| stations | A2 | 0 / 13,940 = 0.0% | 51.2% / 48.8% / 0.0% | +287,497 |
| stations | H2 | 1,050 / 13,614 = 7.7% | 67.3% / 30.9% / 1.8% | +667,914 |
| stations | F100 | 359 / 13,723 = 2.6% | 65.0% / 32.8% / 2.2% | +538,401 |
| stations | F010 | 1,057 / 13,622 = 7.8% | 67.0% / 32.2% / 0.7% | +654,653 |
| value | A2 | 2,569 / 13,644 = 18.8% | 44.8% / 51.6% / 3.6% | +116,253 |
| value | H2 | 5,435 / 13,845 = 39.3% | 28.4% / 59.4% / 12.2% | +203,968 |
| value | F100 | 2,027 / 13,919 = 14.6% | 26.4% / 60.3% / 13.3% | +104,333 |

A calling station was still in the hand in nearly every spot where nobody had
bet (value field: 13,748 of 13,845 for H2), which is why value betting
dominates there. Bet sizes are the fixed 60% of the pot in every
configuration (median 0.60, quartiles 0.58-0.61); raises are 75% of pot plus
call (median increment 0.75 on value, 0.59 on stations, where all-in caps
apply). On the stations field A2 never bet when nobody had bet at 6 and 9
seats: with several calling stations in every pot, its placeholder equity,
discounted by 0.9 per extra opponent, never reached 0.55.

Chips in hands whose decisions changed (paired seeds; first changed decision):

- **A2 to H2, stations:** 1,832 hands, +370,508 chips: flop, turn and river
  checks that became value bets (+122,597, +93,689, +59,911) and river calls
  that became folds against stations' rare bets (+23,000).
- **H2 to F100 (bet threshold 0.55 to 0.80), stations:** 545 hands,
  -129,335 chips, every one a value bet that became a check (flop -64,321,
  turn -39,105, river -25,909).
- **H2 to F100, value:** 1,918 hands, -99,551 chips, again only bets that
  became checks (flop -82,415).

So the value-heavy regression came from betting less, not from calling more:
the higher bet threshold checks hands that calling stations would pay off.
These counts describe what changed; together with paired seeds (identical
deals, memoryless synthetic opponents, chips in changed hands equal to the
total difference) they make the attribution strong, but they are not a
controlled experiment on each hand.
## Results: confirmation (fresh seeds 3001-3020)

The shortlist chosen on screening (H1, H2, F001) and A2, 20 seeds per field
([confirmation_effects.csv](../benchmarks/mission03/confirmation_effects.csv),
per-run rows in [confirmation_runs.csv](../benchmarks/mission03/confirmation_runs.csv)).

| Config | value | stations | bluffers | mixed | synthetic | random | pooled |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| H1 | +156.20 ± 7.62 * | +578.94 ± 24.82 * | +2.30 ± 4.09 | +31.84 ± 6.65 * | +56.71 ± 7.90 * | +26.31 ± 5.04 * | +142.05 ± 4.78 |
| H2 | +154.22 ± 7.83 * | +577.28 ± 24.79 * | +2.50 ± 3.92 | +33.51 ± 7.50 * | +57.65 ± 8.21 * | +26.15 ± 4.61 * | +141.89 ± 4.82 |
| F001 | +153.51 ± 7.80 * | +577.04 ± 24.75 * | +2.50 ± 3.92 | +33.43 ± 7.49 * | +57.58 ± 8.23 * | +26.40 ± 4.64 * | +141.75 ± 4.81 |

H2 by table size (pooled over fields): 2 seats 0 (the heads-up agent is
unchanged), 6 seats +223.40 ± 9.28, 9 seats +202.25 ± 11.23. Overall bb/100
weighs the three sizes equally, as the tournament does.

Our results (net chips over 20 seeds, overall bb/100, faults, act() p99 and
maximum):

| Field | A2 chips | A2 bb/100 | H2 chips | H2 bb/100 | Faults | H2 p99 / max ms |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| value | +276,362 | +224.47 | +466,243 | +378.69 | 0 | 23.3 / 77.7 |
| stations | +780,108 | +633.62 | +1,490,857 | +1,210.90 | 0 | 30.4 / 55.6 |
| bluffers | +402,879 | +327.22 | +405,955 | +329.72 | 0 | 31.8 / 56.7 |
| mixed | +424,153 | +344.50 | +465,415 | +378.02 | 0 | 29.1 / 53.0 |
| synthetic | +403,347 | +327.60 | +474,324 | +385.25 | 0 | 30.3 / 58.0 |
| random | +370,249 | +300.72 | +402,444 | +326.87 | 0 | 26.5 / 51.8 |

## Nine-seat bluffer check

The Mission 01 QA kit is not in the repository, so its method could not be
rerun. Substitute: the `bluffers` field at 9 seats only, seeds 1-10 and
3001-3020 ([nine_seat_bluffers.csv](../benchmarks/mission03/nine_seat_bluffers.csv)).

| Config | seeds 1-10 | seeds 3001-3020 | pooled |
| :--- | ---: | ---: | ---: |
| H1 | -5.17 ± 5.80 | -5.03 ± 4.64 | -5.10 ± 3.71 |
| H2 | -0.71 ± 5.55 | -4.12 ± 4.41 | -2.41 ± 3.54 |
| F001 | -0.71 ± 5.55 | -4.12 ± 4.41 | -2.41 ± 3.54 |

No measurable change. Calling decisions and value extraction were examined
separately (seeds 3001-3020, A2 to H2): our ring agent met only 10 spots
where nobody had bet (no bets by either version) and 46 postflop bets (A2
folded 60.9% and called 39.1%; H2 folded 55.3%, called 39.5%, raised 5.3%).
Of the 123 hands that changed, 116 changed first preflop (88 calls became
folds, 15 raises became calls, 13 folds became calls), moved by the
player-id statistics; net -1,689 chips. Against this field at nine seats
the agent's results come from its preflop charts, which Mission 03 does not
change, so the repairs neither fix nor worsen whatever weakness is there.

## Conclusions

1. The Phase 2 value-heavy regression came from the value *betting*
   threshold (0.80): it checks hands that calling stations pay off. It was
   not caused by calling too much, and the raise cap is irrelevant.
2. With correct equity and A2's own thresholds (bet 0.55, raise 0.78, no
   cap), the ring agent gains about +142 bb/100 pooled against A2 on fresh
   seeds, positive or neutral on every field.
3. The correctness fixes after the equity (terminal-call EV, player ids,
   complete history) are worth about zero chips here; they are kept because
   they make the agent's arithmetic and statistics right, not because they
   win on these fields.