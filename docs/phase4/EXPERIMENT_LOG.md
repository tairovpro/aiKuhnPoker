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

### 3.1 Facing-only variants (04:30–04:47)

| Configuration (vs H2, seeds 4001–4004) | value | bluffers | mixed | synthetic | random | stations |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| X9f (ranges facing only) | +7.86 ± 2.82 | | | −30.51 ± 5.08 | | |
| X9fe50 (+ BET_EQ 0.50) | +32.44 ± 11.69 | | | | | |
| X9fb8 (+ BET_SIZE 0.8) | +90.98 ± 4.91 | −3.02 ± 4.26 | −12.60 ± 18.51 | **−25.28 ± 4.04** | −2.89 ± 9.59 | |
| X9feb8 = P4-001 | +121.18 ± 17.53 | | | **−23.25 ± 3.86** | | |
| X2b (H2 + BET_SIZE 0.8) | +82.53 ± 6.09 | | | | | |
| X6b (FACE_PREMIUM 0.15) | +15.45 ± 6.71 | | | | | |

Class field (reference H2, seeds 4001–4010): X9fb8 +48.33 ± 3.70; X9feb8
+54.06 ± 4.52; X2b +25.92 ± 2.28; X9fb10 +59.60 ± 4.51 (bet 1.0 pot; P4-D9);
X6bb8 (premium 0.15 + bet 0.8) +48.07 ± 3.05; X6c (premium 0.25) +34.96 ± 3.49;
X9e45 +29.04 ± 3.77; X9r70 +18.40 ± 5.88.

## 4. P4-001 (`524356a`) confirmation, fresh seeds (04:39–05:02)

Paired against H2 on the same fresh seeds (class 5001–5016, others 5001–5006):

| Field | P4-001 − H2 | 6 seats | 9 seats | z |
| :--- | ---: | ---: | ---: | ---: |
| class | +58.83 ± 3.31 | +83.52 ± 7.22 | +92.98 ± 9.05 | +17.75 |
| value | +101.89 ± 6.48 | +174.45 ± 10.84 | +131.21 ± 23.64 | +15.73 |
| stations | +74.57 ± 18.28 | +174.73 ± 52.54 | +48.97 ± 27.68 | +4.08 |
| bluffers | −3.49 ± 3.77 | −10.47 ± 11.31 | 0.00 | −0.93 |
| mixed | −0.34 ± 10.17 | −0.09 ± 23.02 | −0.92 ± 19.14 | −0.03 |
| synthetic | −9.33 ± 10.73 | −4.89 ± 15.21 | −23.11 ± 24.70 | −0.87 |

Against A2 on the class field (fresh seeds): P4-001 +72.37 ± 6.40; H2
+13.54 ± 6.76. P4-001 made exactly the decisions of X9feb8 on seeds
4001–4010 (51,340 decisions). Faults 0; largest decision time 160 ms.

Process note: P4-001's confirmation runs were started (04:39) before its
stage-2 robustness run on the synthetic field had finished. That run then
failed rule 2 (−23.25 ± 3.86 on seeds 4001–4004). The fresh-seed synthetic
result (−9.33 ± 10.73) does not overturn that evidence. P4-001 is therefore
not accepted as is; §5 investigates the cause.

## 5. The synthetic-field weakness (04:48–05:05)

Re-runs with replays (`p4r-*`, seeds 4001–4004) attribute X9f's 9-seat loss
to 22 flop folds facing bets from the synthetic maniacs (15 hands, −3,113
chips) and bluffers (7, −3,007) in multiway pots with stations. Those players
raise and call with random hands, and the PFR/VPIP-share ranges (pulled
toward the priors early in each table) overstate them.

| Configuration (P4-001 + …) | synthetic (vs H2) | class (vs H2) |
| :--- | ---: | ---: |
| — (P4-001) | −23.25 ± 3.86 | +54.06 ± 4.52 |
| PRIOR_HANDS 5 | −20.47 ± 5.45 | +50.32 ± 4.81 |
| VPIP_PRIOR 0.7, PFR_PRIOR 0.3 | −12.55 ± 5.54 | +49.32 ± 4.17 |
| LOOSE_CUTOFF 0.5 | −19.86 ± 6.38 | +48.88 ± 4.16 |
| wide priors + LOOSE_CUTOFF 0.5 | −4.98 ± 8.55 | +41.39 ± 4.05 |
| LOOSE_CUTOFF 0.35 | −5.88 ± 7.68 | +41.62 ± 3.89 |
| ranges off (X2e50: H2 + BET_EQ 0.50 + BET_SIZE 0.8) | +9.13 ± 3.80 | +32.63 ± 3.98 |
| split cutoffs (LOOSE_CUTOFF 0.35, LOOSE_VPIP 0.70) | −18.80 ± 3.17 | +53.41 ± 4.10 |
| wide priors + split cutoffs (wL35v70 = P4-002) | **−1.58 ± 7.15** | **+47.45 ± 3.77** |

wL35v70 on the bluffers field: +1.22 ± 3.40. The split cutoffs alone left the
9-seat result unchanged (−65.74, as P4-001). The misread players in those
spots were callers early in each table, held below the 0.70 caller cutoff by
the 0.40 VPIP prior. Wide priors fix that, and the cutoffs keep frequent
raisers random.

## 6. Bet size on class field v2 (seeds 4001–4010)

v2 models answer five bands of bet size (P4-D9). Against H2: P4-001 +52.44 ±
6.65; with bets of 0.6 pot +25.21 ± 3.28; with 1.0 pot +39.94 ± 5.05; P4-002
+47.03 ± 7.84. Paired: 0.8 against 0.6 +27.22 ± 7.04 (z 3.87); 0.8 against
1.0 +12.49 ± 7.58 (z 1.65). 0.8 pot is kept.

## 7. P4-002 / P4-003 confirmation, fresh seeds (05:11–05:32)

P4-002 = `c84b838`, P4-003 = `13061b6` (branch
`candidate/p4-003-betting-only`). Against H2 on the same fresh seeds; the H2
runs are those of §4:

| Field | P4-002 | P4-003 |
| :--- | ---: | ---: |
| class (5001–5016) | +50.92 ± 3.92 | +31.33 ± 1.55 |
| value | +103.87 ± 6.06 | +102.05 ± 3.73 |
| stations | +94.99 ± 14.97 | +92.00 ± 14.38 |
| bluffers | −1.20 ± 2.36 | −0.27 ± 2.12 |
| mixed | +6.74 ± 5.47 | +6.13 ± 4.37 |
| synthetic | +7.76 ± 3.49 | +7.61 ± 2.70 |
| random | +12.85 ± 9.87 | +13.93 ± 9.41 |

P4-002 − P4-003 on the class field: +19.59 ± 2.99. P4-002 robustness at the
screening seeds (4001–4004): value +115.05, stations +95.24, bluffers +1.22,
mixed +0.69, synthetic −1.58, random −3.27 (all within rule 2).

### 7.1 Call premium on top of P4-002 (rejected)

| P4-002 + FACE_PREMIUM | class (vs P4-002) | bluffers | synthetic |
| :--- | ---: | ---: | ---: |
| 0.08 | +8.75 ± 2.71 | +0.98 ± 1.13 | **−11.59 ± 3.27** |
| 0.15 | +12.95 ± 3.60 | −2.92 ± 3.60 | **−41.22 ± 7.53** |

Both fail rule 2 on the synthetic field: a fixed discount on every bet faced
over-folds against random bettors.

## 8. Files

- `benchmarks/phase4/screening_class.csv`: every class-field configuration
  against H2, seeds 4001–4010.
- `benchmarks/phase4/robust_<field>.csv`: robustness runs against H2, seeds
  4001–4004.
- `benchmarks/phase4/confirm_<field>.csv` and `confirm_class_vs_A2.csv`:
  fresh-seed confirmation.
- `benchmarks/phase4/class_v2.csv`: bet-size runs on class field v2.
- `benchmarks/phase4/runs_p4.csv`, `runs_p4cal.csv`, `runs_p4r.csv`: one row
  per run (commit, overrides, seeds, chips, bb/100 by size, faults, latency).
- Raw outputs (replays, traces, per-seed reports) stay outside version
  control in `.work/bench-runs/p4-*`, `p4cal-*`, `p4r-*`. Opponent models and
  replay-derived data stay in `.work/phase4/analysis*`.
