# Mission 04 decision log

Decisions in the order they were made (America/New_York, 11 December 2026).
Each entry gives the decision, the evidence available at the time, and what
would change it.

## P4-D1 Inputs located and verified (03:52–04:00)

The input directory is `C:\Users\MAX\OneDrive\桌面\DJMM_Mission04` (the
Desktop is under OneDrive). All 11 archives pass `zipfile.testzip()`; the
originals were not modified. SHA-256:

| Archive | Bytes | SHA-256 |
| :--- | ---: | :--- |
| BluffBaffoons.zip | 18,851 | `6498b96781d7cb4f1432a8a59e899a391f6ea5c8f390409e21a556cb072042cd` |
| HarryRadcliffe.zip | 2,106,120 | `4aa2a724ca7aad7e1fd2d71817a75a93b45342017db9f046aa803327e42bf2fe` |
| InitialRunFull1.zip | 1,513,173 | `64ec7c3f8531882ae06e6db855bbf38d5e7c556abde9e997983d9f308dee088e` |
| InitialRunFull2.zip | 1,509,820 | `c3b959f1d5ecadc5f132cec8e5dd870044258280559805872954c1852b3f1217` |
| InitialRunFull3.zip | 1,507,323 | `17d23e55ceea76179931756ced3c994c6e0ab3c2d73510b44c5e1d8b9a38e32d` |
| KuhnArtists.zip | 97,572 | `c5e7ece161aa8aaf1638826636201157fb6988ca67e17753ecce7ff32dbd8a9c` |
| NLN.zip | 37,662 | `58ac2f4a61f002b0cfdeddce633f2bdd7bf20eb0f3eb58bb09410b2322bdc865` |
| NthTimesTheFold.zip | 985,653 | `4813256c2e43b431fdf1a188e8ee681b27043ac0b1025d095e48572c2493450a` |
| RandomAgentExample.zip | 53,627 | `20a15d4ee917467fc2fdf5a94d56e7d8109d3c5b9e9a922bb2eee29a5b2efc79` |
| Texas Hold'em Inital Submission.zip | 1,358,349 | `2e9b1c6c30b17aadbfa999556c9e90d41499115f973d46b64a89c3b5cc96c2ac` |
| WePickOurMoments.zip | 2,997,544 | `987add9b7e277e2315b74f7274f666b6375f5ab6b43faf4b67b0c2aac885bfad` |

The optional `DJMM_H2_Submission_Candidate.zip` and
`prepare_djmm_final_benchmark.py` were not in the directory.

The DJMM folder inside the initial-submission archive is byte-identical to
A2 `893f4a13` for `agent.py`, `cards.py`, `headsup_table.py`, `6to9table.py`,
`safeguards.py`, `metadata.json` and `requirements.txt` (SHA-256 of each file
equals that of the committed blob).

## P4-D2 Competitor code is quarantined (03:58)

Neither the inputs nor the repository contain an instructor authorization to
run, read or test against other teams' submissions; Mission 03 forbade
inspecting them without one, and the mission makes Field I and Field II
conditional on authorization ("where authorized"). Claude therefore did not
extract, open or execute any other team's file (the initial-submission
archive was read only to hash DJMM's own files; the six final-submission
archives were listed and hashed). Report and replay data, which the mission
directs us to analyse offline, were extracted to `.work/phase4/data`, outside
version control.

Would change if: Max or Codex documents an instructor authorization and an
isolated runner; Field I/II could then be run with the same tooling
(`run_field_benchmark.py` stages any folder).

## P4-D3 Branch and worktree (04:00)

`feature/phase4-final-optimization`, worktree `.work/wt-phase4`, created from
`f30df25` (the reviewed Phase 3 tip, whose runtime files equal H2 `700d4975`:
`git diff 700d497 f30df25` is empty for every runtime file). The main
checkout (`feature/phase3-correctness-value`), `main`, the A2 release branch
and all Phase 3 branches are untouched.

## P4-D4 Opponents modelled from the replays (04:00–04:10)

Substitute for Field I: each of the eight original opponents is modelled as an
action-frequency table measured from its decisions in the three official
replays (table size, position class, street, preflop raise count or the size
of the bet faced, number of opponents, and a hand-strength bucket from its
own hole cards), played by `benchmarks/clone_opponent.py`. The models see
only their own cards and public information when they play. They copy no
code. Hole cards in the replays are used offline only, to condition the
frequencies on strength.

Validation before use:

- Replica tournament (official seeds and seating, A2 as DJMM): A2 scored
  +105.3, +91.4 and +163.1 bb/100 (mean +120.0) against the real +76.1,
  +102.0 and +167.3 (mean +115.1). The strongest opponent (C2) and the two
  biggest losers (C5, C7) keep their places.
- Known distortion: the C1 model finished +54 to +127 bb/100 where the real
  agent lost −49 to −135. Its public behavior matches the real agent closely:
  preflop raise rate 4.3–4.8% against 3.7–4.7%, postflop raise rate about 13%,
  the same strength distribution of raises (median 0.80, 10% weak), and the
  same fold/call rates facing bets (30% / 60%). The likely reason is that the
  models do not exploit each other as the real top teams did, so less of
  C1's money flows to them. Results are therefore also reported per
  opponent (`tools/phase4/chip_flow.py`).
- Limitation: the models cannot represent changes the teams made for their
  final submissions.

## P4-D5 Preregistration (04:08)

Seeds, fields, metric, uncertainty and decision rules were written to
`EXPERIMENT_LOG.md` §0 before any candidate-versus-baseline comparison was
run. The official seeds are used for calibration only.

## P4-D6 Remaining screens rebased on the range model (04:20)

X9 (per-player VPIP/PFR ranges, `RANGE_MODEL`) passed screening against H2
with +19.43 ± 5.27 bb/100 (z 3.68), the gain spread over seven of the eight
opponents. As any final candidate would carry it, the remaining parameter
screens were reordered to run on top of X9 (reference X9). The H2-based
single-factor screens already started (X6a, X4a) and some of the others (X6b,
X3b, X2b, X4b, X5a, X10b) still run for the record. The rest were dropped to
save compute (X2a, X2c, X3a, X5b, X7a, X7b, X8a, X8b, X10a), and none of them
had produced a result. This reordering was decided from X9's result only, not
from any result of the reordered tests.

## P4-D7 Ranges only when facing a bet (04:30)

X9 failed robustness rule 2 on the value field (−53.62 ± 18.82 against H2,
z −2.85; 9 seats −129.65). Narrow ranges for tight players lower our equity
in every multiway pot they are in, including when nobody has bet, so value
bets against the stations in the same pot are lost. With RANGE_FACING_ONLY
the ranges apply only to call, fold or raise decisions against a bet, which
is where the class-field gain came from (calls turned into folds). X9 itself
is dropped; X9f-based configurations (with BET_EQ 0.50 and/or BET_SIZE 0.8)
go to robustness on the value and stations fields first, the fields where the
risks lie.

## P4-D8 Candidate P4-001 (04:38)

`524356a`: RANGE_MODEL and RANGE_FACING_ONLY on, BET_EQ 0.50, BET_SIZE 0.8
(screening configuration X9feb8: +54.06 ± 4.52 bb/100 against H2 on the
class field, +121.18 ± 17.53 on the value field; X9fb8, its 0.6-threshold
sibling, was −3.02 ± 4.26 on the bluffers field). metadata.json version
0.4.0. The clean build (`tools/build_submission.py`, now exporting the
committed bytes, `eb6d7ad`) passed the official validator: ruff, the
template's 3 tests and the arena contract (`.work/validation/P4-001`).
Confirmation on fresh seeds started at 04:39.

## P4-D9 The bet-size evidence needs a finer opponent model (04:41)

X9fb10 (bets of 1.0 pot) beat X9fb8 (0.8) by +11.27 ± 1.43 on the class
field, and 0.8 beat 0.6 by about +22. The v1 opponent models cannot tell
these sizes apart. They band a bet by amount-to-call / pot with edges 0.35
and 0.75, which puts 0.6-, 0.8- and 1.0-pot bets in the same band. The
synthetic profiles are also largely insensitive to size. The real class
players were sensitive: with weak hands they folded 47% to bets of 0.45–0.7
pot, 52% at 0.7–0.9, 61% at 0.9–1.3 and 78% above 1.3. With strong hands the
rates were 7.5%, 12%, 17.5% and 25%.

So the size results so far overstate the gain from bigger bets. Class field
v2 (`6ac5e7c`; models with five bands on the bet as a fraction of the pot
before it) is used to re-test bet size: H2, P4-001 and P4-001 with bets of
0.6 and 1.0 on the same seeds. 1.0 is not adopted on v1 evidence. If v2 does
not support 0.8 over 0.6, the shortlist will carry a 0.6 version.

## P4-D10 P4-001 is not accepted as is: synthetic-field weakness (05:00)

P4-001 failed robustness rule 2 on the synthetic field at the screening
seeds (−23.25 ± 3.86 against H2, 9 seats −65.74). Its confirmation runs had
already been started before that result arrived (a deviation from the
planned order, recorded in EXPERIMENT_LOG §4). On fresh seeds it was
−9.33 ± 10.73, which does not cancel the screening evidence.

Cause (EXPERIMENT_LOG §5): flop folds against random-hand raisers (synthetic
maniacs and bluffers) in multiway pots with stations; their ranges were
overstated. The betting part of P4-001 (BET_EQ 0.50, BET_SIZE 0.8 without
ranges) gained there (+9.13 ± 3.80). A cutoff that keeps players at or
above a 0.35 rate random removed the loss but cost about 12 bb/100 on the
class field, because it also stopped narrowing the class's loose callers.

Next: separate cutoffs for raisers (PFR 0.35; no class ring player raises
that often, the most aggressive raised 21–23%) and callers (VPIP 0.70),
`e58c875`. This is a general rule about how frequent raising must be before
it stops being strength-based. It is not tuned to an opponent identity. If
it passes the synthetic and bluffers fields and keeps most of the class gain,
it becomes P4-002; otherwise the betting-only change is the fallback
candidate.

## P4-D11 Candidates P4-002 and P4-003 (05:10)

- **P4-002** `c84b838` = P4-001 with VPIP_PRIOR 0.70, PFR_PRIOR 0.30,
  LOOSE_CUTOFF 0.35 and LOOSE_VPIP 0.70 (screening wL35v70: synthetic −1.58
  ± 7.15, class +47.45 ± 3.77 against H2). Version 0.4.2.
- **P4-003** `13061b6` (branch `candidate/p4-003-betting-only`) = H2's ring
  agent with BET_EQ 0.50 and BET_SIZE 0.8 only, no ranges (screening X2e50:
  class +32.63 ± 3.98, synthetic +9.13 ± 3.80). Version 0.4.3. It is the
  simplest supported change and the fallback.

## P4-D12 Shortlist and recommendation (05:35)

Fresh-seed confirmation (EXPERIMENT_LOG §7): P4-002 and P4-003 meet every
preregistered rule; P4-001 does not (rule 2, P4-D10). P4-002 beats P4-003 on
the class field by +19.59 ± 2.99, more than one SE, so rule 4's preference
for the simpler candidate does not apply. Recommended for independent
evaluation: **P4-002**. Alternate: P4-003. P4-001 is kept on record only.
The FACE_PREMIUM add-on was rejected (§7.1). Neither candidate is submitted
or merged; that requires Codex's evaluation and Max's approval.
