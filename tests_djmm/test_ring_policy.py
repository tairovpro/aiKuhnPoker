"""Ring agent after the flop: equity wiring and value-policy mechanics."""

import itertools

import pytest
from arena import Call, Check, Fold, RaiseTo
from arena.games.holdem import HoldemHand
from conftest import decision, is_legal, play


def ring_module(loaded):
    module, team = loaded
    return module._MODULES["6to9table"], module._MODULES["safeguards"], team


def seed_1194_river(three_way=False):
    """Official arena hand seed 1194, six seats: seat 0 holds Ah Kc and the
    board runs 9d 6h Qs Tc Jc. Heads-up on the river seat 1 bets 9 into 14
    (pot 23, 9 to call); three-way seat 2 bets 9 and seat 1 acts after us."""
    hand = HoldemHand([f"p{i}" for i in range(6)], seed=1194, hand_id="seed-1194")
    play(hand, Call(), Fold(), Fold(), Fold(), Call(), Check())  # preflop
    play(hand, Check(), Check(), Check())  # flop
    if three_way:
        play(hand, Check(), RaiseTo(4), Call(), Call())  # turn
        play(hand, Check(), Check(), RaiseTo(9))  # river
    else:
        play(hand, Check(), RaiseTo(4), Fold(), Call())  # turn
        play(hand, Check(), RaiseTo(9))  # river
    assert hand.current_player == 0
    return hand


@pytest.mark.parametrize("three_way", [False, True])
def test_the_nut_straight_is_never_folded(loaded, three_way):
    *_, team = ring_module(loaded)
    hand = seed_1194_river(three_way)
    o, legal = decision(hand)
    assert o.private_cards == ("Ah", "Kc")
    assert o.board_cards == ("9d", "6h", "Qs", "Tc", "Jc")
    action = team.act(o, legal)
    assert not isinstance(action, Fold) and is_legal(hand, action)


def spy_on_equity(monkeypatch, ring, value=0.5):
    seen = {}

    def spy(hole, board, opponents, seed, budget, *args, **kwargs):
        seen["opponents"] = opponents
        seen["widths"] = kwargs.get("widths")
        return value, 0

    monkeypatch.setattr(ring, "showdown_equity", spy)
    return seen


def test_equity_counts_live_opponents_including_all_ins(loaded, monkeypatch):
    ring, _, team = ring_module(loaded)
    hand = HoldemHand(["short", "hero", "villain"], seed=21, hand_id="all-in",
                      starting_stacks=(40, 200, 200))
    play(hand, Call(), RaiseTo(40), Call(), Call())  # short stack all-in preflop
    o, legal = decision(hand)
    seen = spy_on_equity(monkeypatch, ring)
    team.act(o, legal)
    assert seen["opponents"] == 2  # the all-in player and the villain


def test_opponent_count_is_live_players_not_table_size(loaded, monkeypatch):
    ring, _, team = ring_module(loaded)
    o, legal = decision(seed_1194_river(three_way=True))
    seen = spy_on_equity(monkeypatch, ring)
    team.act(o, legal)
    assert len(o.players) == 6 and seen["opponents"] == 2


def test_raise_cap_limits_raises_per_street(loaded, monkeypatch):
    ring, _, team = ring_module(loaded)
    monkeypatch.setattr(ring, "RAISE_CAP", 1)
    spy_on_equity(monkeypatch, ring, value=0.99)
    hand = HoldemHand(["hero", "villain"], seed=7, hand_id="cap")
    play(hand, Call(), Check(), Check(), RaiseTo(4))  # villain bets the flop
    o, legal = decision(hand)
    team.ring.new_hand(o)
    first = team.ring.act(o, legal)
    assert isinstance(first, RaiseTo)
    play(hand, first, RaiseTo(first.amount * 3))  # villain re-raises
    o, legal = decision(hand)
    second = team.ring.act(o, legal)
    assert not isinstance(second, RaiseTo)  # capped: call or fold only


def test_no_cap_allows_reraising(loaded, monkeypatch):
    ring, _, team = ring_module(loaded)
    monkeypatch.setattr(ring, "RAISE_CAP", None)
    spy_on_equity(monkeypatch, ring, value=0.99)
    hand = HoldemHand(["hero", "villain"], seed=7, hand_id="nocap")
    play(hand, Call(), Check(), Check(), RaiseTo(4))
    o, legal = decision(hand)
    team.ring.new_hand(o)
    first = team.ring.act(o, legal)
    play(hand, first, RaiseTo(first.amount * 3))
    o, legal = decision(hand)
    assert isinstance(team.ring.act(o, legal), RaiseTo)


def test_out_of_time_postflop_uses_the_safe_fallback(loaded, monkeypatch):
    _, safeguards, team = ring_module(loaded)
    ticks = itertools.count()
    monkeypatch.setattr(safeguards, "clock", lambda: 1.0 * next(ticks))
    hand = seed_1194_river()
    o, legal = decision(hand)
    action = team.act(o, legal)
    assert is_legal(hand, action)  # check, else call, else fold


def test_nine_seat_postflop_decision_is_legal(loaded):
    *_, team = ring_module(loaded)
    try:
        hand = HoldemHand([f"p{i}" for i in range(9)], seed=9, hand_id="nine")
    except ValueError:
        pytest.skip("this arena seats at most six players")
    play(hand, *[Call()] * 8, Check())  # everyone limps, big blind checks
    o, legal = decision(hand)
    assert is_legal(hand, team.act(o, legal))


# ---- E2: exact EV only when the call ends the betting (Mission 03A.1) ---------
def test_terminal_river_call_uses_exact_ev(loaded, monkeypatch):
    ring, _, team = ring_module(loaded)
    spy_on_equity(monkeypatch, ring, value=0.30)  # price 9/32 = 0.281
    o, legal = decision(seed_1194_river())
    assert isinstance(team.ring.act(o, legal), Call)  # EV 0.30 * 32 - 9 > 0
    monkeypatch.setattr(ring, "TERMINAL_EV", False)  # E1: margin rule
    assert isinstance(team.ring.act(o, legal), Fold)  # 0.30 < 0.281 + 0.03


def test_a_player_behind_keeps_the_margin_rule(loaded, monkeypatch):
    ring, _, team = ring_module(loaded)
    spy_on_equity(monkeypatch, ring, value=0.27)  # price 9/36 = 0.25
    o, legal = decision(seed_1194_river(three_way=True))
    assert isinstance(team.ring.act(o, legal), Fold)  # needs 0.28


def test_going_all_in_with_a_player_behind_is_not_terminal(loaded, monkeypatch):
    """A3 treated any call that put us all-in as terminal (Mission 03A.1)."""
    ring, _, team = ring_module(loaded)
    hand = HoldemHand(["p0", "p1", "hero"], seed=3, hand_id="allin-behind")
    play(hand, Call(), Call(), Check())  # everyone limps
    play(hand, Check(), RaiseTo(198))  # flop: p0 checks, p1 moves all-in
    o, legal = decision(hand)
    assert o.players[2].stack == o.amount_to_call == 198  # calling is all-in
    spy_on_equity(monkeypatch, ring, value=0.50)  # price 198/402 = 0.4925
    assert isinstance(team.ring.act(o, legal), Fold)  # p0 can still act: needs 0.52


def test_partial_call_is_valued_on_the_pot_we_can_win(loaded, monkeypatch):
    ring, _, team = ring_module(loaded)
    hand = HoldemHand(["hero", "villain"], seed=5, hand_id="partial-flop",
                      starting_stacks=(60, 200))
    play(hand, Call(), Check(), Check(), RaiseTo(100))  # flop bet over our stack
    o, legal = decision(hand)
    assert o.amount_to_call == 100 and o.players[0].stack == 58
    spy_on_equity(monkeypatch, ring, value=0.45)
    # Eligible pot 120 (60 each): 0.45 * 120 - 58 < 0. The whole pot plus the
    # call (162) would wrongly show a profit.
    assert isinstance(team.ring.act(o, legal), Fold)