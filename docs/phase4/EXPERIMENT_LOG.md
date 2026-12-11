# Mission 04 experiment log

Every experiment is recorded here: hypothesis first, then the frozen baseline,
the candidate configuration, matched seeds, and the result (including failures).
Times are America/New_York, 11 December 2026.

## 0. Preregistration (written 04:08, before any candidate-versus-baseline result)

### Fields

| Field | Teams | Opponents | Role |
| :--- | ---: | :--- | :--- |
| `class` | 9 | DJMM + eight replay-calibrated models C1–C8 of the original class opponents (`benchmarks/clone_opponent.py`), seated as in the official tournament | primary |
| `stations`, `value`, `bluffers`, `mixed`, `synthetic`, `random` | 10 | Mission 03 synthetic and random lineups | robustness |

The class models are action-frequency tables measured from the official replays
(see §1). They imitate each opponent's observed frequencies by context and hand
strength; they do not reproduce any team's code, and they cannot represent
changes the teams made for their final submissions. Competitor code is not run
(no instructor authorization for executing other teams' submissions was found;
see DECISION_LOG P4-D2).

### Seeds

- Calibration only (never used to select a candidate): the official tournament
  seeds 31047982374, 42 and 1137.
- Screening: class field seeds 4001–4010; robustness fields seeds 4001–4004.
- Confirmation (fresh, opened only for the final shortlist): class field seeds
  5001–5016; robustness fields seeds 5001–5006.
- Codex's sealed holdout is not accessed.

Every comparison is paired: the same seeds, field and seating for both agents,
only the DJMM agent replaced.

### Metric and uncertainty

The official ranking metric: bb/100 over all hands, which weights 2-, 6- and
9-seat tables equally. For each seed, delta = candidate − reference. Mean delta
± standard error = sd(deltas) / sqrt(seeds); seeds are the independent units
(hands within a seed are not treated as independent). The reference is H2
(`700d4975`) unless stated; A2 (`893f4a13`) is run on every field as well.

### Decision rules

1. Screening (class field, seeds 4001–4010): a change proceeds if its mean delta
   against H2 is at least 1.5 SE above zero.
2. Robustness (seeds 4001–4004 on the six other fields): no field with a delta
   below −2 SE, and the equally weighted pooled delta not below −2 SE.
3. Confirmation (fresh seeds 5001–5016 class, 5001–5006 others): a candidate is
   accepted over H2 only if its class-field delta is at least 2 SE above zero,
   rule 2 holds on the fresh seeds, it has zero faults, its p99 decision latency
   is under 100 ms and its maximum under 300 ms.
4. Concentration: per-opponent chip flows are reported; a gain that comes from a
   single opponent model is flagged, and when two candidates are within one SE
   the simpler one is preferred.
5. Combinations of accepted single factors are confirmed as a unit; a single
   factor's screening result is not assumed to add.
6. If no candidate meets rule 3, the handoff is H2 if H2's class-field delta
   against A2 is non-negative on the confirmation seeds, otherwise A2.

### Hypotheses queued before results

| Id | Hypothesis | Factor (H2 value → test values) |
| :--- | :--- | :--- |
| X1 | H2's correct multiway equity beats A2 against the class field too (6/9 seats) | A2 vs H2 |
| X2 | Bet size: bigger value bets extract more from the class field's callers | BET_SIZE 0.6 → 0.45, 0.8, 1.0 |
| X3 | Value threshold: thinner or thicker value betting | BET_EQ 0.55 → 0.50, 0.62 |
| X4 | Raise threshold when facing a bet | RAISE_EQ 0.78 → 0.70, 0.86 |
| X5 | Calling margin when more betting can follow | CALL_MARGIN 0.03 → 0.0, 0.06 |
| X6 | Class opponents bet strong ranges (§1: most bet < 11% weak hands): demand extra equity to call, scaled by bet size | FACE_PREMIUM 0 → 0.08, 0.15 |
| X7 | All-in cutoff | JAM_AT 0.6 → 0.4, 0.9 |
| X8 | Raise size | RAISE_SIZE 0.75 → 0.5, 1.0 |

Preflop range changes and opponent adaptation are queued after these, with their
own entries written before their runs.

## 1. Calibration on the official seeds (04:02–04:12)

Replica of the official tournament: our arena, official seeds, folder and team
names, DJMM plus the eight models (`--clone-spec replica_field.json
--our-dirname DJMM`). The deals are identical to the official ones
(21,168 / 21,168 hands, `tools/phase4/verify_deals.py`).

| Seed | A2 real | A2 replica | H2 replica | H2 − A2: 2 / 6 / 9 seats |
| :--- | ---: | ---: | ---: | :--- |
| 31047982374 | +76.09 | +105.34 | +72.59 | 0 / −46 / −53 |
| 42 | +102.02 | +91.40 | +141.91 | 0 / −47 / +199 |
| 1137 | +167.25 | +163.11 | +140.05 | 0 / −109 / +39 |

The models reproduce A2's level (+120.0 against the real +115.1). H2's 6-seat
deficit on these three seeds was diagnosed (`tools/diagnose_runs.py`): calls
that A2 folded (−2,829 chips in 92 hands) and extra bets (−1,071). Most of it
came against C1's all-in raises (`tools/phase4/chip_flow.py`: −835 ± 479 chips
per seed). C1's raises are strong (median equity 0.80 against a random hand),
in the replays as in the model. These seeds are not used for selection.

## 2. Screening (class field, seeds 4001–4010)

Commits: tooling and constants `26ac003`/`9f2d33f` (defaults = H2), range
model `280c60a` (off), defence `d3b627f` (off), facing-only switch `618e7e8`
(off). A configuration is a commit plus `--set` overrides of module constants.
P0 (`9f2d33f`, no override) made the same 52,023 decisions as H2 on all ten
seeds.

Paired differences in bb/100 (mean ± SE over 10 seeds; 2-seat differences
are zero by construction, as the heads-up module is unchanged):

| Id | Configuration | Reference | All sizes | 6 seats | 9 seats | z | Decision |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| — | A2 | H2 | −15.66 ± 6.78 | −1.03 ± 8.54 | −45.96 ± 14.25 | −2.31 | H2 > A2 |
| X9 | RANGE_MODEL | H2 | +19.43 ± 5.27 | +45.73 ± 10.84 | +12.56 ± 14.20 | +3.68 | pass |
| X6a | FACE_PREMIUM 0.08 | H2 | +13.27 ± 2.09 | +29.77 ± 5.28 | +10.05 ± 5.58 | +6.34 | pass |
| X4a | RAISE_EQ 0.70 | H2 | −1.17 ± 2.55 | +6.12 ± 4.80 | −9.63 ± 4.97 | −0.46 | reject |
| X6b | FACE_PREMIUM 0.15 | H2 | +22.55 ± 3.50 | +42.15 ± 8.09 | +25.49 ± 7.90 | +6.45 | pass |
| X10b | DEFEND_FACTOR 0.8 | H2 | +2.72 ± 3.77 | +0.46 ± 4.75 | +7.71 ± 8.35 | +0.72 | reject |

Range-model follow-ups (reference X9 unless stated; P4-D6):

| Id | Configuration (all with RANGE_MODEL) | Reference | All sizes | 6 seats | 9 seats | z | Note |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| X9f | RANGE_FACING_ONLY | X9 | +3.79 ± 3.25 | +2.05 ± 6.02 | +9.33 ± 5.64 | +1.17 | restores flop value bets (+1,519 chips in 305 hands), mostly against C5 |
| X9v50 | VPIP_PRIOR 0.5, PRIOR_HANDS 10 | X9 | −2.84 ± 1.90 | −4.32 ± 4.33 | −4.19 ± 3.66 | −1.49 | keep the priors |
| X9e50 | BET_EQ 0.50 | X9 | +5.12 ± 2.40 | +3.32 ± 4.98 | +12.04 ± 4.18 | +2.14 | |
| X9fe50 | RANGE_FACING_ONLY, BET_EQ 0.50 | X9 | +9.34 ± 3.63 | +3.89 ± 8.61 | +24.11 ± 10.04 | +2.57 | vs X9f: +5.54 ± 1.59 |
| X9d8 | DEFEND_FACTOR 0.8 | X9 | +3.90 ± 3.38 | +1.59 ± 4.56 | +10.11 ± 8.51 | +1.16 | not supported |
| X9b8 | BET_SIZE 0.8 | X9 | +22.55 ± 2.13 | +33.52 ± 5.57 | +34.13 ± 4.44 | +10.58 | vs H2: +41.98 ± 5.73 |

Against H2 directly: X9f +23.23 ± 3.56, X9e50 +24.55 ± 6.04, X9fe50 +28.77 ±
3.66, X9b8 +41.98 ± 5.73 (all z > 4). X6b against X9: +3.12 ± 4.76 (the
simple premium is as good as the range model on this field).

## 3. Robustness (seeds 4001–4004, ten-team synthetic fields)

| Configuration | Field | Reference | All sizes | 6 seats | 9 seats | z | Rule 2 |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| X9 | stations | H2 | −24.76 ± 14.29 | −56.93 ± 37.11 | −17.36 ± 20.39 | −1.73 | holds |
| X9 | value | H2 | −53.62 ± 18.82 | −31.20 ± 24.54 | −129.65 ± 46.82 | −2.85 | **fails** |

X9 (ranges in every decision) is therefore not a candidate (P4-D7). The
facing-only variants are tested on the value and stations fields first.
