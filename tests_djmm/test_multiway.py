"""Regression tests for Phase 2B: multiway equity and call EV in the ring agent."""

import itertools
import random

import pytest
from arena import Call, Check, Fold, RaiseTo
from arena.games.holdem import HoldemHand
from conftest import decision, is_legal, play
from pokerkit import StandardHighHand

INF = float("inf")


def parts(loaded):
    module, team = loaded
    m = module._MODULES
    return m["cards"], m["multiway"], m["safeguards"], m["6to9table"], team


def seed_1194_river(keep_seat_2=False):
    """The Independent Work Mode fixture: official arena hand seed 1194, six
    seats. Seat 0 (small blind) holds Ah Kc; the board runs 9d 6h Qs Tc Jc.
    On the river seat 1 bets 9 into 14: pot 23, 9 to call."""
    hand = HoldemHand([f"p{i}" for i in range(6)], seed=1194, hand_id="seed-1194")
    play(hand, Call(), Fold(), Fold(), Fold(), Call(), Check())  # preflop
    play(hand, Check(), Check(), Check())  # flop
    if keep_seat_2:
        # Three stay; on the river seat 2 bets after two checks, so seat 1
        # still acts after us.
        play(hand, Check(), RaiseTo(4), Call(), Call())  # turn
        play(hand, Check(), Check(), RaiseTo(9))  # river
    else:
        play(hand, Check(), RaiseTo(4), Fold(), Call())  # turn, seat 2 folds
        play(hand, Check(), RaiseTo(9))  # river
    assert hand.current_player == 0
    return hand


# ---- the evaluator we reuse -----------------------------------------------------
def test_cards_evaluate_orders_hands_like_pokerkit(loaded):
    cards, *_ = parts(loaded)
    rng = random.Random(405)
    for _ in range(1500):
        dealt = rng.sample(cards.DECK, 9)
        a, b, board = dealt[:2], dealt[2:4], dealt[4:]
        mine, theirs = cards.evaluate(a + board), cards.evaluate(b + board)
        pa = StandardHighHand.from_game("".join(a), "".join(board))
        pb = StandardHighHand.from_game("".join(b), "".join(board))
        assert (mine > theirs, mine == theirs) == (pa > pb, pa == pb)


# ---- equity --------------------------------------------------------------------------
def test_pot_share_scores_wins_losses_and_k_way_ties(loaded):
    _, multiway, *_ = parts(loaded)
    assert multiway.pot_share(5, [3, 4]) == 1.0
    assert multiway.pot_share(5, [6, 4]) == 0.0
    assert multiway.pot_share(5, [5, 4]) == 0.5
    assert multiway.pot_share(5, [5, 5, 1]) == pytest.approx(1 / 3)

    def lazy():
        yield 6
        raise AssertionError("evaluated past the first winning opponent")

    assert multiway.pot_share(5, lazy()) == 0.0


def test_exact_river_equity_matches_pokerkit_enumeration(loaded):
    cards, multiway, safeguards, *_ = parts(loaded)
    rng = random.Random(7)
    for _ in range(3):
        dealt = rng.sample(cards.DECK, 7)
        hole, board = dealt[:2], dealt[2:]
        eq, n = multiway.showdown_equity(hole, board, 1, "x", safeguards.Budget(INF))
        mine = StandardHighHand.from_game("".join(hole), "".join(board))
        deck = [c for c in cards.DECK if c not in dealt]
        total = 0.0
        for a, b in itertools.combinations(deck, 2):
            theirs = StandardHighHand.from_game(a + b, "".join(board))
            total += 1.0 if mine > theirs else 0.5 if mine == theirs else 0.0
        assert n == 990 and eq == pytest.approx(total / 990)


def test_monte_carlo_agrees_with_exact_turn_equity(loaded):
    cards, multiway, safeguards, *_ = parts(loaded)
    hole, board = ["Jh", "Td"], ["9c", "8s", "2h", "Kd"]  # open-ended draw
    deck = [c for c in cards.DECK if c not in hole + board]
    total = count = 0
    for a, b in itertools.combinations(deck, 2):
        for river in deck:
            if river in (a, b):
                continue
            full = board + [river]
            total += multiway.pot_share(
                cards.evaluate(hole + full), (cards.evaluate([a, b] + full),)
            )
            count += 1
    exact = total / count
    eq, n = multiway.showdown_equity(
        hole, board, 1, "mc", safeguards.Budget(INF), max_draws=20000
    )
    assert n == 20000 and abs(eq - exact) < 0.015


@pytest.mark.parametrize("opponents", [1, 2, 3, 5])
def test_board_only_hands_split_the_pot(loaded, opponents):
    _, multiway, safeguards, *_ = parts(loaded)
    royal = ["As", "Ks", "Qs", "Js", "Ts"]  # everyone plays the board
    eq, _ = multiway.showdown_equity(
        ["2c", "3d"], royal, opponents, "board", safeguards.Budget(INF)
    )
    assert eq == pytest.approx(1 / (opponents + 1))


@pytest.mark.parametrize("opponents", [1, 2, 4, 8])
def test_an_unbeatable_hand_has_full_equity(loaded, opponents):
    _, multiway, safeguards, *_ = parts(loaded)
    eq, _ = multiway.showdown_equity(
        ["Ah", "Ad"], ["As", "Ac", "2d", "7h", "9c"], opponents, "quads",
        safeguards.Budget(INF),
    )
    assert eq == 1.0


def test_equity_is_reproducible_and_bounded(loaded):
    _, multiway, safeguards, *_ = parts(loaded)
    args = (["Qh", "Qd"], ["2c", "7s", "Jd"], 3, "same-seed")
    first = multiway.showdown_equity(*args, safeguards.Budget(INF))
    second = multiway.showdown_equity(*args, safeguards.Budget(INF))
    assert first == second and first[1] == multiway.MAX_DRAWS


def test_a_slow_clock_returns_no_estimate(loaded, monkeypatch):
    _, multiway, safeguards, *_ = parts(loaded)
    ticks = itertools.count()
    monkeypatch.setattr(safeguards, "clock", lambda: 1.0 * next(ticks))
    eq, draws = multiway.showdown_equity(
        ["Qh", "Qd"], ["2c", "7s", "Jd"], 2, "slow", safeguards.Budget()
    )
    assert eq is None and draws == 0


# ---- the seed-1194 nut straight ---------------------------------------------------
def test_seed_1194_fixture_is_the_reported_spot():
    o, _ = decision(seed_1194_river())
    assert o.private_cards == ("Ah", "Kc")
    assert o.board_cards == ("9d", "6h", "Qs", "Tc", "Jc")
    assert (o.pot, o.amount_to_call) == (23, 9)


def test_ring_never_folds_the_seed_1194_nut_straight(loaded):
    _, multiway, safeguards, _, team = parts(loaded)
    hand = seed_1194_river()
    o, legal = decision(hand)
    team.ring.budget = safeguards.Budget()
    uniform, _ = multiway.showdown_equity(
        o.private_cards, o.board_cards, 1, "u", safeguards.Budget()
    )
    assert uniform == pytest.approx(985.5 / 990)  # only A-K ties: 9 of 990 hands
    assert team.ring.equity(o) > 0.99  # conditioned: A-K is a likely raiser
    assert multiway.closes_betting(o)
    assert multiway.call_ev(0.5, o.pot, multiway.call_cost(o)) == 7  # worst case
    action = team.act(o, legal)
    assert not isinstance(action, Fold) and is_legal(hand, action)


def test_ring_never_folds_the_nut_straight_multiway(loaded):
    _, multiway, _, _, team = parts(loaded)
    hand = seed_1194_river(keep_seat_2=True)
    o, legal = decision(hand)
    assert len(multiway.live_opponents(o)) == 2
    assert not multiway.closes_betting(o)  # seat 2 still acts after us
    action = team.act(o, legal)
    assert not isinstance(action, Fold) and is_legal(hand, action)


# ---- who counts, and when a call ends the betting --------------------------------
def short_stack_flop():
    """Three players; the short stack is all-in, hero (big blind) acts first."""
    hand = HoldemHand(
        ["short", "hero", "villain"],
        seed=21,
        hand_id="all-in",
        starting_stacks=(40, 200, 200),
    )
    play(hand, Call(), RaiseTo(40), Call(), Call())  # preflop
    assert hand.current_player == 1
    return hand


def test_equity_counts_live_opponents_including_all_ins(loaded, monkeypatch):
    _, multiway, _, ring_module, team = parts(loaded)
    hand = short_stack_flop()
    o, legal = decision(hand)
    seen = {}

    def spy(hole, board, opponents, seed, budget, **kwargs):
        seen["opponents"] = opponents
        return 0.5, 0

    monkeypatch.setattr(ring_module, "showdown_equity", spy)
    team.act(o, legal)
    assert seen["opponents"] == 2  # the all-in player and the villain
    assert not multiway.closes_betting(o)


def test_opponent_count_is_live_players_not_table_size(loaded, monkeypatch):
    _, _, _, ring_module, team = parts(loaded)
    o, legal = decision(seed_1194_river(keep_seat_2=True))
    seen = {}

    def spy(hole, board, opponents, seed, budget, **kwargs):
        seen["opponents"] = opponents
        return 0.5, 0

    monkeypatch.setattr(ring_module, "showdown_equity", spy)
    team.act(o, legal)
    assert len(o.players) == 6 and seen["opponents"] == 2


def test_closes_betting_when_every_opponent_is_all_in(loaded):
    _, multiway, *_ = parts(loaded)
    hand = HoldemHand(
        ["hero", "short"], seed=4, hand_id="hu-all-in", starting_stacks=(200, 30)
    )
    play(hand, RaiseTo(30))  # the short small blind moves all-in
    o, _ = decision(hand)
    assert o.amount_to_call > 0 and multiway.closes_betting(o)


def test_call_ev_formula(loaded):
    _, multiway, *_ = parts(loaded)
    assert multiway.call_ev(0.5, 23, 9) == 7
    assert multiway.call_ev(0.25, 30, 10) == 0
    assert multiway.call_ev(0.0, 30, 10) == -10


def test_nine_seat_postflop_decision_is_legal(loaded):
    *_, team = parts(loaded)
    try:
        hand = HoldemHand([f"p{i}" for i in range(9)], seed=9, hand_id="nine")
    except ValueError:
        pytest.skip("this arena seats at most six players")
    play(hand, *[Call()] * 8, Check())  # everyone limps, big blind checks
    o, legal = decision(hand)
    action = team.act(o, legal)
    assert is_legal(hand, action)
