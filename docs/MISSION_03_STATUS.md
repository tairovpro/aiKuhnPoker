# Mission 03 status

Branch `feature/phase3-correctness-value` (pushed; not merged). Frozen and
untouched: A2 `893f4a1` (the submitted initial agent, `release/initial-holdem-893f4a1`),
`main` `ae4d2ed`, `feature/phase2-multiway`, `experiment/conditioned-ranges`.

Related documents: [MISSION_03_DECISION_LOG.md](MISSION_03_DECISION_LOG.md)
(preregistered plan), [MISSION_03_CORRECTNESS_REPORT.md](MISSION_03_CORRECTNESS_REPORT.md),
[MISSION_03_VALUE_ABLATION.md](MISSION_03_VALUE_ABLATION.md).

## Commits on the branch

| Commit | What |
| :--- | :--- |
| `52ddb10`, `52b86c5`, `672a5d8`, `cf40c5c` | post-A2 tooling cherry-picked from Phase 2 (`18a0cd6`, `e489d56`, `fba0d30`, `340744b`) |
| `202d92e` | benchmark: staged overrides (`--set`), richer traces, `stations` lineup, `tools/diagnose_runs.py` |
| `42d0af1` | M0: equity engine and call classification (loaded, not used) |
| `006d7ce` | E1: ring postflop uses multiway equity, A2's value policy unchanged |
| `6f21287` | E2: exact call EV only when the call ends the betting into our pot |
| `8fc7395` | H1: ring statistics keyed by player id (A4, cherry-picked) |
| `700d497` | H2: ring statistics from the complete public history |
| `b5ebf00` | preregistered experiment plan (before any policy comparison) |
| `95fc258` | clean builder derives the file list from `agent.py` and checks it loads; also adds `tools/factorial.py` |
| `d6cdb15` | correctness report |
| `dd780f5` | screening results and shortlist, recorded before confirmation |
| `a18ffd9` | `tools/summarize_runs.py` and the screening, confirmation and nine-seat CSVs |
| `fc36110` | candidate F001 (H2 with `RAISE_CAP = 1`), on branch `candidate/phase3-f001` |
| later | documentation only (ablation report, status, decision log) |

Runtime files at the branch tip are identical to H2 `700d497`.

## Outcome

Mission 03A found and fixed four defects (see the correctness report): the
placeholder equity that folded the seed-1194 nut straight, the all-in call
treated as terminal with players still to act, statistics that mixed seats
and missed actions after our fold, and a clean build that omitted a module.
Mission 03B separated the three value-policy factors: the bet threshold
caused the Phase 2 value-heavy regression; the raise cap does nothing.

## Shortlist for independent QA

All three meet the preregistered criteria 1-5 (M3-D8). Confirmation seeds
3001-3020, paired against A2, pooled over six fields:

| Rank | Name | Commit | Pooled vs A2 | Official validator (42a81e9) | Tests (6fcd8d3 / 42a81e9) | Clean build: loads, contract on 6fcd8d3, seed 1194 |
| ---: | :--- | :--- | ---: | :--- | :--- | :--- |
| 1 | **H2** | `700d497` | +141.89 ± 4.82 | pass | 75 / 73 + 2 skipped | yes, 9/9, RaiseTo(33) |
| 2 | H1 | `8fc7395` | +142.05 ± 4.78 | pass | 69 / 68 + 1 skipped | yes, 9/9, RaiseTo(33) |
| 3 | F001 | `fc36110` | +141.75 ± 4.81 | pass | 75 / 73 + 2 skipped | yes, 9/9, RaiseTo(33) |
| ref | A2 (submitted) | `893f4a1` | 0 | pass | 18 / 18 | yes, 9/9, Fold |

The three are statistically indistinguishable in chips. H2 is ranked first
because it is the only one that also meets Mission 03A.2 (complete opponent
history); H1 was 1.98 ± 0.76 bb/100 better on the value field in
confirmation but not in screening; F001's cap has no measurable effect.
Zero timeouts, invalid actions and crashes in all 106 Mission 03 runs.
Recommendation only: no candidate replaces the submitted A2 without the
team's explicit decision.
## Candidate matrix

Every configuration is a commit, plus `--set` overrides of `6to9table.py`
constants applied to the staged copy only (`benchmarks/run_field_benchmark.py`).
Value-policy levels come from the source: A2 (0.55, 0.78, no cap) and A3
(0.80, 0.92, cap 1).

| Name | Commit | `BET_EQ` | `RAISE_EQ` | `RAISE_CAP` | Notes |
| :--- | :--- | ---: | ---: | ---: | :--- |
| A2 | `893f4a1` | (0.55) | (0.78) | (none) | placeholder equity; frozen baseline |
| M0 | `42d0af1` | (0.55) | (0.78) | (none) | identical decisions to A2 (checked) |
| E1 | `006d7ce` | 0.55 | 0.78 | None | multiway equity, A2 call rule |
| E2 | `6f21287` | 0.55 | 0.78 | None | + terminal-call EV |
| H1 | `8fc7395` | 0.55 | 0.78 | None | + player-id statistics |
| H2 = F000 | `700d497` | 0.55 | 0.78 | None | + complete-history statistics |
| F100 | `700d497` | 0.80 | 0.78 | None | |
| F010 | `700d497` | 0.55 | 0.92 | None | |
| F001 | `700d497` | 0.55 | 0.78 | 1 | |
| F110 | `700d497` | 0.80 | 0.92 | None | |
| F101 | `700d497` | 0.80 | 0.78 | 1 | |
| F011 | `700d497` | 0.55 | 0.92 | 1 | |
| F111 | `700d497` | 0.80 | 0.92 | 1 | A3's value policy |

## Reproducing

Environment as in [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md#reproducing)
(`$py` = the arena venv's Python, arena `6fcd8d3`). One configuration on one
field, seeds 1-10, for example F111 on the value field:

```powershell
& $py benchmarks/run_field_benchmark.py --arena .work/external/AIPokerArena --rev 700d497 --seeds 1 2 3 4 5 6 7 8 9 10 --hands 1000 --rounds 6 --lineup value --set 6to9table.py:BET_EQ=0.80 --set 6to9table.py:RAISE_EQ=0.92 --set 6to9table.py:RAISE_CAP=1 --raw-dir .work/bench-runs/p3-F111-value --results .work/bench-runs/p3-F111-value/results --jobs 10
```

Paired differences against A2 and the factorial effects:

```powershell
& $py tools/factorial.py --bench .work/bench-runs --control A2 --configs E1 E2 H1 H2 F100 F010 F001 F110 F101 F011 F111 --fields value stations bluffers mixed synthetic random
```

Decision-level diagnostics and chips in changed hands:

```powershell
& $py tools/diagnose_runs.py .work/bench-runs/p3-A2-value .work/bench-runs/p3-E1-value --sizes 6 9
```

## Remaining limitations and failure cases

- **Opponent model.** Ring equity treats every live opponent as holding a
  random hand. Against players who bet only strong hands this overstates our
  chances; it is why the terminal-call EV (E2) costs 1.6 bb/100 on the value
  field. Conditioned ranges were tested in Phase 2 (C1, C2) and did not help;
  a real per-player bluff and value model is future work.
- **Statistics.** The ring agent learns only each opponent's preflop raise
  frequency. The heads-up agent is unchanged.
- **Benchmarks are synthetic.** Every development field is built from the
  arena's random agents and five simple synthetic profiles written by us.
  Large gains against calling stations (+602 bb/100) will not transfer at that
  size to the class; the direction (value-bet thin against players who call
  too much) should.
- **No final holdout in this mission.** All Mission 03 seeds are development
  seeds; the confirmation seeds (3001-3020) are fresh but were chosen by us
  and are not an independent holdout.
- **Nine-seat bluffer weakness.** The Mission 01 QA kit is not in the
  repository, so its exact method could not be rerun; the nine-seat bluffer
  check here is a substitute.
- **Latency.** The slowest decision seen was 162 ms (two benchmark queues
  sharing the CPU). The 150 ms budget stops simulations, not other work, so a
  much slower grading machine could exceed it; the arena deadline is 500 ms.
- **Side pots.** They cannot arise with the tournament's equal stacks; they
  are handled and tested with unequal stacks, but never exercised in a real
  tournament run.

## For the presentation (Max)

1. **What was wrong.** Our 6-to-9 seat agent estimated its hand strength with
   a placeholder, not an evaluator. It called a made straight "nothing"
   (0.12) and folded the best possible hand in a real arena deal (seed 1194:
   Ah Kc on 9-6-Q-T-J, which beats 981 of the 990 possible opposing hands and
   ties the other 9; equity 99.5%). It also shrank every estimate by
   10% per extra opponent, so against several opponents it almost never bet.
2. **The fix.** A Monte Carlo estimate of our share of the pot against every
   opponent still in the hand, using our hand evaluator (checked against
   PokerKit on 60,000 hands): ties split, cards dealt without replacement,
   exact enumeration of all 990 hands heads-up on the river.
3. **What we learned.** Fixing the estimate alone was worth about +145
   bb/100 against our test fields, and the Phase 2 loss against
   value-heavy tables was not about calling too much: a 2x2x2 experiment
   showed the stricter bet threshold (bet only above 80% equity) made us
   check hands that calling stations would pay. Raising that threshold from
   55% to 80% cost 162 bb/100 on that field; the raise cap cost nothing.
4. **How we know.** Every change is one commit, measured against the
   previous one on the same seeded deals; plans and pass/fail rules were
   committed before the runs; correctness has 75+ automated tests, several
   against an independent oracle (PokerKit or exact enumeration).