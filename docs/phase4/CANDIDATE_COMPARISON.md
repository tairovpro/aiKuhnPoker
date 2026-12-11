# Mission 04 candidate comparison

All numbers are paired differences in bb/100 (mean ± standard error over
seeds; seeds are the independent unit), measured on **fresh development seeds**
that played no part in any selection: class field 5001–5016 (16 seeds, 9
teams, official schedule), other fields 5001–5006 (6 seeds, 10 teams). bb/100
is the official metric: all hands, so 2-, 6- and 9-seat tables weigh equally.
The heads-up module is identical in every candidate, so every 2-seat
difference is exactly 0.

## Candidates

| Label | Commit | Branch | Ring (3–9 seats) strategy | Status |
| :--- | :--- | :--- | :--- | :--- |
| A2 | `893f4a13e3b9bb8ebe3b783aaaadb45ff5d41d2d` | `release/initial-holdem-893f4a1` | submitted initial agent (placeholder ring equity) | frozen baseline |
| H2 | `700d49757b9a3e41cb9ce609094b080022d65c1e` | `feature/phase3-correctness-value` | correct multiway equity, A2 thresholds | Phase 3 reference |
| **P4-002** | `c84b83872c27784105101bdcde0b82de0d53826f` | `feature/phase4-final-optimization` | H2 + opponent ranges when facing a bet (robust priors, loose cutoffs) + bet threshold 0.50 + bets 0.8 pot | **recommended** |
| P4-003 | `13061b6cf83112cf393e6382424f5124b111fb65` | `candidate/p4-003-betting-only` | H2 + bet threshold 0.50 + bets 0.8 pot (no ranges) | alternate (simplest) |
| P4-001 | `524356a9a4b25ae7f69508873f3d5f6af73ac474` | ancestor of P4-002 | P4-002 without the robust priors and cutoffs | not accepted (P4-D10) |

Each candidate is a commit whose module constants are its configuration.
Nothing is passed at run time. P4-001 and P4-002 reproduce, decision for
decision, the screening configurations X9feb8 and wL35v70 (51,340 decisions
compared for P4-001).

## Confirmation against H2 (fresh seeds)

| Field (seeds) | P4-002 | P4-003 | P4-001 |
| :--- | ---: | ---: | ---: |
| class (16) | **+50.92 ± 3.92** | +31.33 ± 1.55 | +58.83 ± 3.31 |
| value-heavy (6) | +103.87 ± 6.06 | +102.05 ± 3.73 | +101.89 ± 6.48 |
| all stations (6) | +94.99 ± 14.97 | +92.00 ± 14.38 | +74.57 ± 18.28 |
| bluffers (6) | −1.20 ± 2.36 | −0.27 ± 2.12 | −3.49 ± 3.77 |
| mixed (6) | +6.74 ± 5.47 | +6.13 ± 4.37 | −0.34 ± 10.17 |
| synthetic (6) | +7.76 ± 3.49 | +7.61 ± 2.70 | −9.33 ± 10.73 |
| random (6) | +12.85 ± 9.87 | +13.93 ± 9.41 | +18.06 ± 9.22 |

Class field by table size (fresh seeds, against H2):

| Candidate | 2 seats | 6 seats | 9 seats |
| :--- | ---: | ---: | ---: |
| P4-002 | 0 | +63.56 ± 8.40 | +89.21 ± 9.21 |
| P4-003 | 0 | +42.17 ± 4.93 | +51.82 ± 6.31 |
| P4-001 | 0 | +83.52 ± 7.22 | +92.98 ± 9.05 |

Direct comparisons on the class field (fresh seeds): P4-002 − P4-003
+19.59 ± 2.99 (z 6.6). Against A2: H2 +13.54 ± 6.76, P4-003 +44.87 ± 6.64,
**P4-002 +64.46 ± 7.00**, P4-001 +72.37 ± 6.40. Absolute levels on the class
field: A2 +126.9, H2 +140.5, P4-003 +171.8, P4-002 +191.4 bb/100.

## Robustness at the screening seeds (4001–4004, against H2)

| Field | P4-002 | P4-001 | P4-003 config (X2e50) |
| :--- | ---: | ---: | ---: |
| value | +115.05 ± 13.46 | +121.18 ± 17.53 | |
| stations | +95.24 ± 16.03 | | |
| bluffers | +1.22 ± 3.40 | | |
| mixed | +0.69 ± 6.65 | | |
| synthetic | −1.58 ± 7.15 | **−23.25 ± 3.86** (fails rule 2) | +9.13 ± 3.80 |
| random | −3.27 ± 6.08 | | |

## Preregistered acceptance (EXPERIMENT_LOG §0)

| Rule | P4-002 | P4-003 | P4-001 |
| :--- | :--- | :--- | :--- |
| 1 Screening: class ≥ +1.5 SE | +47.45 ± 3.77 | +32.63 ± 3.98 | +54.06 ± 4.52 |
| 2 Robustness (screening seeds): no field < −2 SE | pass | synthetic pass; others not run at 4001–4004 | **fail** (synthetic) |
| 3 Confirmation: class ≥ +2 SE, rule 2 on fresh seeds, 0 faults, p99 < 100 ms, max < 300 ms | pass (z 13.0; p99 32.1, max 176.5) | pass (z 20.2; p99 33.0, max 193.4) | class passes; rule 2 already failed |
| 4 Concentration | gain from all eight models; the station model C5 gives about half (bet size); the range part (P4-002 − P4-003) is spread over C1, C2, C3, C5, C6 | mostly C5 | |

## Correctness and packaging

| Check | P4-002 | P4-003 | P4-001 |
| :--- | :--- | :--- | :--- |
| `tests_djmm` (arena 6fcd8d3) | 88 passed | 87 passed | 85 passed |
| Official validator on the clean build (ruff, 3 template tests, arena contract) | pass | pass | pass |
| Faults in all Phase 4 runs | 0 | 0 | 0 |
| Clean build hashes equal committed blobs | yes (`tools/build_submission.py`, `eb6d7ad`) | yes | yes |

Runtime files (all candidates): `agent.py`, `6to9table.py`, `cards.py`,
`headsup_table.py`, `history.py`, `multiway.py`, `safeguards.py`,
`metadata.json` (team DJMM, agent DJMM Holdem, version 0.4.2 / 0.4.3 /
0.4.0), `requirements.txt` (no dependencies). SHA-256 of each file are in
`coordination/candidate_manifest.json` and in each build's `MANIFEST.txt`.

## Recommendation

**P4-002** (`c84b838`) is the strongest candidate that meets every
preregistered rule. It gains +50.9 bb/100 over H2 and +64.5 over A2 against
the models of the real class, and it is non-negative on every synthetic
field. Its remaining risks are in `KNOWN_LIMITATIONS.md`. The two most
important: the models represent the initial agents, not the final ones, and
the bet-size gain rests largely on the calling-station model. **P4-003** is
the fallback if reviewers prefer no opponent modelling: its gain is smaller
but simpler to explain and nearly as robust.
