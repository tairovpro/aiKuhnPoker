"""Replay the seed-1194 regression spot against a submission.

Official arena hand seed 1194, six seats: seat 0 (small blind) holds Ah Kc and
the board runs 9d 6h Qs Tc Jc, the nut straight. Seat 1 bets 9 into 14 on the
river, so seat 0 faces pot 23 with 9 to call. The Phase 1 ring agent folded
here. The spot is rebuilt from the engine with a scripted, legal betting line;
the submission is loaded with the arena's own loader and asked for its action.

    python tools/fixture_1194.py PATH/TO/SUBMISSION [PATH ...]
"""

from __future__ import annotations

import sys
from pathlib import Path

from arena import Call, Check, Fold, RaiseTo
from arena.games.holdem import HoldemHand
from arena.submissions import load_submission


def spot() -> HoldemHand:
    hand = HoldemHand([f"p{i}" for i in range(6)], seed=1194, hand_id="seed-1194")
    script = [
        Call(), Fold(), Fold(), Fold(), Call(), Check(),  # preflop
        Check(), Check(), Check(),  # flop 9d 6h Qs
        Check(), RaiseTo(4), Fold(), Call(),  # turn Tc
        Check(), RaiseTo(9),  # river Jc
    ]
    for action in script:
        hand.apply_action(hand.current_player, action)
    return hand


def main(paths: list[str]) -> int:
    for path in paths:
        hand = spot()
        seat = hand.current_player
        o, legal = hand.observe(seat), hand.legal_actions(seat)
        agent = load_submission(Path(path)).agent
        agent.new_hand(o)
        action = agent.act(o, legal)
        print(
            f"{Path(path).name}: hole {' '.join(o.private_cards)}, board "
            f"{' '.join(o.board_cards)}, pot {o.pot}, to call {o.amount_to_call} "
            f"-> {action!r} ({'FOLDS' if isinstance(action, Fold) else 'continues'})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
