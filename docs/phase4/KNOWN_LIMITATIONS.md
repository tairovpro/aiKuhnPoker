# Mission 04 known limitations

What the evidence does not show, and where the agent is knowingly
approximate. Ordered by how much each could matter in the final tournament.

## Evidence

1. **The final opponents were not available as code.** Other teams' final
   submissions were not run or read (no instructor authorization was found;
   DECISION_LOG P4-D2). The class field consists of models of the *initial*
   agents' public behavior. Teams may have changed their agents since then.
   Any gain measured against the models is a gain against those initial
   behaviors, not a guarantee against the final ones.
2. **The opponent models are frequency tables, not agents.** They reproduce
   each opponent's action frequencies by context and hand-strength bucket.
   They do not reproduce within-bucket hand selection, adaptation, or how the
   real agents exploit each other. In the replica of the official tournament,
   A2's result matched (+120.0 against the real +115.1 bb/100), but one model
   (C1) did much better than the real agent (DECISION_LOG P4-D4). Per-opponent
   chip flows are reported for every accepted change so that gains
   concentrated on one model are visible.
3. **The range model and the opponent models share a premise.** Both treat a
   player's preflop entry as roughly a top-k% hand selection. The synthetic
   robustness fields use their own, different preflop logic and serve as the
   check that the gain does not depend on that premise.
4. **Development evidence only.** All seeds used here are development seeds
   (screening 4001–4010; confirmation 5001–5016 and 5001–5006). Codex's
   sealed holdout was not accessed. No result here is a final holdout result.
5. **Synthetic fields are not the class.** As in Mission 03, absolute bb/100
   against synthetic or random fields is much larger than against the class
   (A2 scored about +330 against synthetic fields and +115 against the real
   class). Only paired differences are compared.

## Agent

6. **Side pots and partial calls.** `classify_call` computes the eligible pot
   exactly, but the call EV uses one equity against all live opponents for
   the main and side pots together. That understates our share of a side pot
   we contest against fewer players, so it is conservative. With the
   tournament's equal 200-chip stacks reset every hand, no side pot or
   partial call can occur: all 21,168 official hands started every player at
   200. The limitation is therefore outside the official format. It is
   documented and tested (Mission 03 fixtures) rather than changed.
7. **Opponent ranges are coarse.** With `RANGE_MODEL`, a preflop raiser holds
   a hand from the best PFR share and a caller from the best VPIP share,
   ranked by heads-up equity against a random hand. Later streets, bet sizes
   and showdown reveals do not narrow the range further.
   `FACE_PREMIUM`, if enabled, is a fixed, bet-size-scaled discount and does
   not learn per opponent.
8. **Table-local statistics.** The arena creates a fresh agent for every
   table (84 or 168 hands), so player statistics start from the priors at
   every table. Adaptation is limited by those sample sizes.
9. **Heads-up play is A2's.** The heads-up module (2-seat tables, a third of
   the score) is unchanged from the submitted agent. It was the class's best
   2-seat result in the initial tournament (+167 bb/100 over three runs). No
   controlled experiment here tested changes to it.

## Runtime

10. **Latency under load.** Decision times are measured on this machine while
    other benchmark processes share the CPU. On Windows the arena measures the
    500 ms deadline after the fact. The agent's internal budget is 150 ms; if
    it expires before 100 draws the agent falls back to check, call or fold.
    The largest decision times seen are reported with each candidate.
