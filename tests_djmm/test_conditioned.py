"""Tests for the experimental action-conditioned opponent ranges."""

import itertools

import pytest
from conftest import decision
from test_multiway import seed_1194_river

INF = float("inf")


def parts(loaded):
    module, team = loaded
    m = module._MODULES
    return m["cards"], m["multiway"], m["safeguards"], m["6to9table"], team


def test_made_or_draw(loaded):
    _, multiway, *_ = parts(loaded)
    board = ["9c", "8s", "2h"]
    assert multiway.made_or_draw(["9d", "4c"], board)  # pair with a hole card
    assert multiway.made_or_draw(["Jh", "Td"], board)  # open-ended straight draw
    assert multiway.made_or_draw(["Ac", "5c"], ["9c", "8c", "2h"])  # flush draw
    assert not multiway.made_or_draw(["Ad", "3c"], board)  # air
    assert not multiway.made_or_draw(["Jh", "Td"], board + ["Kd", "4s"])  # river
    assert not multiway.made_or_draw(["4c", "5d"], ["Kh", "Kd", "Qs"])  # board pair


def test_weighted_exact_river_equity(loaded):
    cards, multiway, safeguards, *_ = parts(loaded)
    hole, board = ["Qh", "Jd"], ["Qs", "7c", "2d", "9h", "4s"]  # top pair

    def stronger(hand):
        return 1.0 if any(c[0] in "AKQ" for c in hand) else 0.1

    eq, n = multiway.showdown_equity(
        hole, board, 1, "w", safeguards.Budget(INF), weights=[stronger]
    )
    deck = [c for c in cards.DECK if c not in hole + board]
    mine = cards.evaluate(hole + board)
    num = den = 0.0
    for a, b in itertools.combinations(deck, 2):
        w = stronger([a, b])
        num += w * multiway.pot_share(mine, (cards.evaluate([a, b] + board),))
        den += w
    assert n == 990 and eq == pytest.approx(num / den)
    uniform, _ = multiway.showdown_equity(hole, board, 1, "u", safeguards.Budget(INF))
    assert eq < uniform


def test_raisers_and_bettors_lower_a_marginal_hand(loaded):
    _, multiway, safeguards, ring_module, _ = parts(loaded)
    hole, board = ["8d", "7c"], ["8s", "Kh", "3c"]  # second pair on the flop
    budget = safeguards.Budget(INF)
    uniform, _ = multiway.showdown_equity(hole, board, 1, "s", budget)
    raiser = ring_module.range_weight(ring_module.RAISER_WIDTH, False, board)
    bettor = ring_module.range_weight(ring_module.RAISER_WIDTH, True, board)
    vs_raiser, _ = multiway.showdown_equity(
        hole, board, 1, "s", budget, weights=[raiser]
    )
    vs_bettor, _ = multiway.showdown_equity(
        hole, board, 1, "s", budget, weights=[bettor]
    )
    assert vs_bettor < vs_raiser < uniform


def test_conditioned_ring_still_never_folds_the_nut_straight(loaded):
    *_, team = parts(loaded)
    hand = seed_1194_river()
    o, legal = decision(hand)
    action = team.act(o, legal)
    assert type(action).__name__ != "Fold" and hand.is_legal_action(action)

def test_bettor_weights_made_hands_draws_and_air(loaded):
    *_, ring_module, _ = parts(loaded)
    board = ["9c", "8s", "2h"]
    weigh = ring_module.range_weight(1.0, True, board)  # everyone in range
    assert weigh(["9d", "4c"]) == 1.0  # a pair
    assert weigh(["Jh", "Td"]) == pytest.approx(ring_module.DRAW_WEIGHT)
    assert weigh(["Ad", "3c"]) == pytest.approx(ring_module.AIR_WEIGHT)