# Mission 03 decision log

Mission 03A (correctness) and 03B (value policy), on branch
`feature/phase3-correctness-value`. Entries are dated; the experiment plan
(M3-D5 to M3-D9) was committed before any Mission 03 policy comparison was
run, and is not changed afterwards to favor a candidate.

## M3-D1. Start from the frozen A2 release (2026-12-06)

- **Decision.** Branch from `ae4d2ed` (the merge of pull request 3 into
  `main`), whose file tree is identical to A2 `893f4a1`. Bring over only the
  post-A2 tooling commits (`18a0cd6`, `e489d56`, `fba0d30`, `340744b`,
  cherry-picked with their source recorded) and, after review, A4's
  player-id statistics (`d79a3eb`). A3's equity code is rebuilt with its
  defects fixed rather than merged. `release/initial-holdem-893f4a1`, `main`,
  `feature/phase2-multiway` and `experiment/conditioned-ranges` are not
  modified (the experiment branch was pushed to preserve C1 and C2).
- **Check.** A2 reproduces exactly on this tooling: on seeds 1-10 the
  scoreboards, all matches and every decision equal the Phase 2 A2 runs on
  the value, bluffers, mixed, synthetic and random fields.

## M3-D2. One factor per commit (2026-12-06)

Correctness changes are separate commits, each measurable against the
previous one on identical seeds:

| Name | Commit | Change |
| :--- | :--- | :--- |
| B0 | `893f4a1` | A2, the submitted initial agent |
| M0 | `42d0af1` | equity engine and call classification loaded, not used (no behavior change) |
| E1 | `006d7ce` | ring postflop equity: multiway Monte Carlo instead of the placeholder; A2's value policy and call rule unchanged |
| E2 | `6f21287` | exact showdown EV for calls that end the betting into our pot (corrected classification); margin rule elsewhere |
| H1 | `8fc7395` | ring statistics keyed by player id (A4) |
| H2 | `700d497` | ring statistics from the complete public history of each hand |

## M3-D3. Terminal means no chip can enter our pot (2026-12-06)

A call is terminal only if nobody can act after it in this round and no
later street has two players able to bet into the pot we contest. Our being
all-in is terminal only when nobody is still to act behind us. When public
information cannot establish this, the agent uses the margin rule. The EV
uses the eligible pot (each contribution capped at our total), so partial
calls and side pots are valued on what we can win.

## M3-D4. Complete history from the finished hand (2026-12-06)

`HandResult.action_history` is the complete public history. The betting rounds
are rebuilt from public facts (starting stacks, button, blinds) and checked
against the engine's streets; no hidden state and no instructor replay is
used. Limitation: statistics still cover only preflop raises per hand (the
existing model); nothing else about an opponent is learned in Mission 03.

## M3-D5. Value-policy factors and levels (preregistered, 2026-12-06)

The three factors and their two levels each come from the source revisions:
A2's `post()` (placeholder era) and A3's `post()` (`9139417`).

| Factor | Constant | A2 level (0) | A3 level (1) |
| :--- | :--- | ---: | ---: |
| bet threshold | `BET_EQ` | 0.55 | 0.80 |
| raise threshold | `RAISE_EQ` | 0.78 | 0.92 |
| raise cap per street | `RAISE_CAP` | `None` (no limit) | `1` |

The full 2x2x2 factorial runs on H2 (`700d497`) with `--set
6to9table.py:NAME=VALUE` overrides. Everything else is fixed: equity
implementation, call rule (E2), opponent model (H2), bet and raise sizes, jam
rule, preflop, heads-up agent, arena `6fcd8d3`, opponent policies, seeds,
seating and 1,000 hands per size with 6 rounds. Configuration names are
`Fbrc` with the three levels, so F000 is H2 itself and F111 is A3's policy.

## M3-D6. Seeds and fields (preregistered, 2026-12-06)

- **Screening:** seeds 1-10 (development; inspected before) on six fields:
  `value`, `stations` (nine calling stations), `bluffers`, `mixed`,
  `synthetic`, `random`.
- **Confirmation:** fresh development seeds 3001-3020 on the same six fields,
  for at most three shortlisted configurations and A2.
- **Not used:** the Mission 02 holdout (seeds 1001-1010, lineups `holdout`
  and `holdout2`). No final holdout is opened in this mission.
- **Nine-seat bluffer check:** `bluffers` at 9 seats only (`--sizes 9`),
  seeds 1-10 and 3001-3020. The Mission 01 QA kit is not in the repository,
  so its exact method cannot be rerun.

## M3-D7. Uncertainty (preregistered, 2026-12-06)

- A comparison is paired by seed: same seed, lineup and schedule. For each
  seed, d = candidate bb/100 - control bb/100 (overall and per table size).
  Report mean, standard error SD/sqrt(n) and a 95% t interval.
- Pooled over fields: the equal-weight mean of the field means, with
  SE = sqrt(sum of squared field SEs) / number of fields.
- Factorial effects are computed per seed and then averaged: a main effect
  is the mean of the four high-level runs minus the mean of the four
  low-level runs; a two-way interaction is half the difference between the
  factor's effect at the other factor's two levels; the three-way
  interaction likewise. Each gets a seed-level SE. Effects are not assumed
  additive.
- Overall bb/100 follows the tournament rule (equal hands at 2, 6 and 9
  seats, so each size has equal weight). The ring changes cannot affect
  heads-up play, so their 2-seat difference is zero by construction.

## M3-D8. Acceptance criteria (preregistered, 2026-12-06)

A configuration is shortlisted for independent QA only if all hold:

1. The official validator passes; regression tests pass under both arenas;
   zero timeouts, invalid actions and crashes in every run; act() p99 below
   100 ms and maximum below 250 ms.
2. Correctness: the seed-1194 spot is not folded and the call-state tests
   pass.
3. No-regression gate: on every screening field, the paired difference
   against A2 is above minus two standard errors.
4. Pooled over the six fields, the paired difference against A2 is
   positive.
5. On the confirmation seeds, criteria 3 and 4 hold again.

## M3-D9. Stopping rules (preregistered, 2026-12-06)

- Screening runs exactly M0 (two fields, identity check), E1, E2, H1, H2 and
  the seven other factorial configurations on all six fields. No other policy
  values are tried in this mission.
- At most three configurations that meet criteria 1-3 on screening advance to
  confirmation, chosen by pooled screening difference against A2. If none
  meets criterion 3, the shortlist is empty and A2 stays the recommendation.
- Criteria are not changed after results are seen. Any deviation is logged
  here with its reason, before the affected result is used.

## M3-D10. Screening results and the shortlist (2026-12-06, before confirmation)

- **Screening** (seeds 1-10, six fields, 68 runs plus A2): every run had zero
  timeouts, invalid actions and crashes; worst act() p99 39.9 ms and worst
  single decision 162.3 ms (two benchmark queues sharing the CPU).
- **Correctness chain against A2, pooled:** E1 +145.29 ± 7.40, E2 +145.09,
  H1 +147.40, H2 +147.35. Each step against the previous: E2 -0.21 ± 0.45,
  H1 +2.32 ± 1.81, H2 -0.05 ± 0.77 (the equity fix carries the gain).
- **Factorial main effects** (A2 level to A3 level): bet threshold -162.21 ±
  11.22 on value and -217.13 ± 16.53 on stations; raise threshold -8.08 ±
  2.61 and -28.38 ± 5.69; raise cap about zero everywhere. A3's policy (F111)
  is -26.91 ± 7.82 against A2 on the value field.
- **Criteria 1-3 on screening:** met by E1, E2, H1, H2, F001, F010, F011,
  F100 and F101 (F100 and F101 only narrowly on the value field); not met by
  F110 and F111 (value field below -2 SE). Criterion 1's validator and test
  checks are completed for every shortlisted configuration before it is
  recommended.
- **Shortlist by pooled screening difference (M3-D9):** H1 (+147.40), H2
  (+147.35), F001 (+147.10). They advance to confirmation on seeds 3001-3020
  with A2 as the control, plus the nine-seat bluffer check. The three are
  statistically indistinguishable on screening; the confirmation decides
  criteria 4 and 5 for each, nothing else changes.
## M3-D11. Confirmation and the shortlist for QA (2026-12-06)

- **Confirmation** (fresh seeds 3001-3020, six fields, single queue): every
  run had zero timeouts, invalid actions and crashes; act() p99 29-31 ms and
  slowest decision 59-78 ms for the candidates (A2: 34 ms and 146 ms).
- **Criteria 4 and 5 against A2, pooled:** H1 +142.05 ± 4.78, H2 +141.89 ±
  4.82, F001 +141.75 ± 4.81; on every field each is above -2 SE (bluffers
  about +2.4, not significant; the others significantly positive). All
  three meet criteria 1-5.
- **Criterion 1 completed:** H1 `8fc7395` and H2 `700d497` pass the official
  validator; F001 was committed as `fc36110` (branch `candidate/phase3-f001`,
  H2 with `RAISE_CAP = 1`) and passes the validator, the tests under both
  arenas and the clean-build load check. The clean builds of H2 and F001 do
  not fold the seed-1194 spot.
- **Between the three:** pooled differences of at most 0.3 bb/100, far below
  one standard error. H2 against H1 is -0.16 ± 0.63 pooled but -1.98 ± 0.76
  on the value field in confirmation (-0.46 ± 0.90 in screening). F001's cap
  has no measurable effect.
- **Recommendation for independent QA (not for submission):**
  1. **H2** (`700d497`; branch tip carries identical runtime files): the full
     Mission 03A correctness set with A2's value-policy levels.
  2. **H1** (`8fc7395`): same chips, without the complete-history statistics
     (its statistics remain partial, Mission 03A.2 not met); slightly better
     on the value field in confirmation.
  3. **F001** (`fc36110`): no advantage over H2; listed because it met the
     criteria.
- **Nine-seat bluffer check** (9 seats only, 30 seeds): H2 against A2 -2.41 ±
  3.54, H1 -5.10 ± 3.71: no measurable change. At 9 seats against this field
  the ring agent faced only 10 unopened and 46 facing-bet postflop spots in
  20 seeds; the few changed hands are preflop decisions moved by the
  player-id statistics. The weakness, if it is there, is in the preflop
  charts, which this mission does not touch.
- A2 stays the submitted agent; A1 stays the fallback. Nothing is merged.