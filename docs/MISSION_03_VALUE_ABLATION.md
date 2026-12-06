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
