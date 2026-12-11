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
