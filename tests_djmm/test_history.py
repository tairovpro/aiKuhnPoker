"""Betting rounds rebuilt from the public history, checked against the engine."""

import random

import pytest
from arena import Call, Check, Fold, RaiseTo
from arena.games.holdem import HoldemHand

STREETS = ("preflop", "flop", "turn", "river")


def random_hand(rng, n, stacks, hand_id):
    """Play a hand with random legal actions; return (hand, engine streets)."""
    hand = HoldemHand([f"p{i}" for i in range(n)], seed=rng.getrandbits(32),
                      hand_id=hand_id, starting_stacks=stacks)
    streets = []
    while not hand.finished:
        seat = hand.current_player
        o = hand.observe(seat)
        legal = hand.legal_actions(seat)
        roll = rng.random()
        kinds = {type(a): a for a in legal}
        if roll < 0.15 and Fold in kinds:
            action = kinds[Fold]
        elif roll < 0.7 or o.min_raise_to is None:
            action = kinds.get(Check) or kinds.get(Call) or legal[0]
        elif roll < 0.85:
            action = RaiseTo(o.max_raise_to)  # all-in
        else:
            action = RaiseTo(rng.randint(o.min_raise_to, o.max_raise_to))
        streets.append(STREETS.index(o.street))
        hand.apply_action(seat, action)
    return hand, streets


@pytest.mark.parametrize("n", [2, 3, 6, 9])
def test_rounds_match_the_engine_streets(loaded, n):
    module, _ = loaded
    history = module._MODULES["history"]
    try:
        HoldemHand([f"p{i}" for i in range(n)], seed=0, hand_id="probe")
    except ValueError:
        pytest.skip("this arena seats at most six players")
    rng = random.Random(1000 + n)
    checked = 0
    for k in range(400):
        stacks = (
            tuple(rng.choice((30, 80, 200)) for _ in range(n))
            if k % 2
            else (200,) * n
        )
        hand, streets = random_hand(rng, n, stacks, f"r{n}-{k}")
        result = hand.result()
        rounds = history.split_rounds(result.action_history, stacks, n - 1, 1, 2)
        rebuilt = [i for i, r in enumerate(rounds) for _ in r]
        assert rebuilt == streets  # every action in the engine's own street
        checked += len(streets)
    assert checked > 1000


def test_preflop_includes_actions_after_our_fold(loaded):
    module, _ = loaded
    history = module._MODULES["history"]
    hand = HoldemHand([f"p{i}" for i in range(6)], seed=3, hand_id="after-fold")
    for action in (Fold(), Call(), RaiseTo(8), Call(), Fold(), Call(), Call()):
        hand.apply_action(hand.current_player, action)
    while not hand.finished:
        legal = hand.legal_actions(hand.current_player)
        hand.apply_action(hand.current_player, next(
            a for a in legal if isinstance(a, Check | Call)))
    pre = history.preflop_actions(hand.result().action_history, (200,) * 6, 5, 1, 2)
    assert [e.seat for e in pre] == [2, 3, 4, 5, 0, 1, 3]
    assert [type(e.action).__name__ for e in pre][:3] == ["Fold", "Call", "RaiseTo"]
