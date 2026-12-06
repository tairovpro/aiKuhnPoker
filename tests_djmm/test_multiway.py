"""Equity engine tests against independent oracles (PokerKit, enumeration)."""

import itertools
import random

import pytest
from pokerkit import StandardHighHand

INF = float("inf")


def parts(loaded):
    module, team = loaded
    m = module._MODULES
    return m["cards"], m["multiway"], m["safeguards"], team


def pk(hand, board):
    return StandardHighHand.from_game("".join(hand), "".join(board))


def pk_share(mine, theirs):
    """Pot share from PokerKit hands: an oracle independent of pot_share."""
    best = max([mine, *theirs])
    if mine < best:
        return 0.0
    return 1.0 / (1 + sum(t == mine for t in theirs))


# ---- the evaluator we reuse -----------------------------------------------------
def test_cards_evaluate_orders_hands_like_pokerkit(loaded):
    cards, *_ = parts(loaded)
    rng = random.Random(405)
    for _ in range(1500):
        dealt = rng.sample(cards.DECK, 9)
        a, b, board = dealt[:2], dealt[2:4], dealt[4:]
        mine, theirs = cards.evaluate(a + board), cards.evaluate(b + board)
        pa, pb = pk(a, board), pk(b, board)
        assert (mine > theirs, mine == theirs) == (pa > pb, pa == pb)


# ---- scoring ------------------------------------------------------------------------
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


# ---- exact heads-up river equity against a PokerKit enumeration ------------------
RIVER_SPOTS = {
    "random 1": None,
    "random 2": None,
    "nut flush, straight flush possible": (
        ["Ah", "3c"],
        ["2h", "7h", "9h", "Jh", "4c"],
    ),
    "wheel straight": (["Ad", "5c"], ["2h", "3s", "4d", "Kc", "9h"]),
    "full house vs board trips": (["Kd", "Ks"], ["9h", "9s", "9d", "Kc", "2h"]),
    "kicker decides": (["Ac", "Qd"], ["Ah", "8s", "5d", "3c", "2h"]),
    "nut straight, ties only": (["Ah", "Kc"], ["9d", "6h", "Qs", "Tc", "Jc"]),
}


@pytest.mark.parametrize("name", RIVER_SPOTS)
def test_exact_river_equity_matches_pokerkit_enumeration(loaded, name):
    cards, multiway, safeguards, _ = parts(loaded)
    spot = RIVER_SPOTS[name]
    if spot is None:
        dealt = random.Random(name).sample(cards.DECK, 7)
        spot = (dealt[:2], dealt[2:])
    hole, board = spot
    eq, n = multiway.showdown_equity(hole, board, 1, "x", safeguards.Budget(INF))
    mine = pk(hole, board)
    deck = [c for c in cards.DECK if c not in hole + board]  # card removal
    total = sum(
        pk_share(mine, [pk([a, b], board)]) for a, b in itertools.combinations(deck, 2)
    )
    assert n == 990 and eq == pytest.approx(total / 990)


def test_nut_straight_equity_is_exactly_one_minus_half_the_ties(loaded):
    _, multiway, safeguards, _ = parts(loaded)
    eq, _ = multiway.showdown_equity(
        ["Ah", "Kc"], ["9d", "6h", "Qs", "Tc", "Jc"], 1, "x", safeguards.Budget(INF)
    )
    assert eq == pytest.approx(1 - 9 / 990 / 2)  # 9 A-K combos tie, none win


# ---- Monte Carlo against independent references ------------------------------------
def test_monte_carlo_agrees_with_exact_turn_equity(loaded):
    cards, multiway, safeguards, _ = parts(loaded)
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
    eq, n = multiway.showdown_equity(
        hole, board, 1, "mc", safeguards.Budget(INF), max_draws=20000
    )
    assert n == 20000 and abs(eq - total / count) < 0.015


@pytest.mark.parametrize(
    "hole, board, opponents",
    [
        (["Qh", "Qd"], ["2c", "7s", "Jd", "Kh", "3s"], 2),  # river, two opponents
        (["8c", "7c"], ["9c", "6d", "2c"], 3),  # flop draw, three opponents
        (["As", "Ad"], ["Kh", "Kd", "4c", "4s"], 4),  # turn, paired board
    ],
)
def test_multiway_monte_carlo_matches_a_pokerkit_simulation(
    loaded, hole, board, opponents
):
    cards, multiway, safeguards, _ = parts(loaded)
    eq, _ = multiway.showdown_equity(
        hole, board, opponents, "mw", safeguards.Budget(INF), max_draws=12000
    )
    rng = random.Random(97)
    deck = [c for c in cards.DECK if c not in hole + board]
    need, draws, total = 5 - len(board), 4000, 0.0
    for _ in range(draws):
        s = rng.sample(deck, 2 * opponents + need)
        full = board + s[2 * opponents :]
        theirs = [pk(s[i : i + 2], full) for i in range(0, 2 * opponents, 2)]
        total += pk_share(pk(hole, full), theirs)
    # SE of the difference is below 0.009 for these spots; 0.03 is > 3 SE.
    assert abs(eq - total / draws) < 0.03


def test_sampling_never_reuses_a_card(loaded, monkeypatch):
    _, multiway, safeguards, _ = parts(loaded)
    hole, board = ["Ah", "Kh"], ["Qh", "Jh", "2c"]
    draws = []

    class Recording(random.Random):
        def sample(self, population, k):
            out = super().sample(population, k)
            draws.append((set(population), out))
            return out

    monkeypatch.setattr(multiway.random, "Random", Recording)
    multiway.showdown_equity(hole, board, 3, "spy", safeguards.Budget(INF), 200)
    assert len(draws) == 200
    for population, out in draws:
        assert len(out) == 3 * 2 + 2  # three hands and the turn and river
        assert len(set(out)) == len(out)  # no card dealt twice
        assert not population & set(hole + board)  # known cards removed

@pytest.mark.parametrize("opponents", [1, 2, 3, 5])
def test_board_only_hands_split_the_pot(loaded, opponents):
    _, multiway, safeguards, _ = parts(loaded)
    royal = ["As", "Ks", "Qs", "Js", "Ts"]  # everyone plays the board
    eq, _ = multiway.showdown_equity(
        ["2c", "3d"], royal, opponents, "board", safeguards.Budget(INF)
    )
    assert eq == pytest.approx(1 / (opponents + 1))


@pytest.mark.parametrize("opponents", [1, 2, 4, 8])
def test_an_unbeatable_hand_has_full_equity(loaded, opponents):
    _, multiway, safeguards, _ = parts(loaded)
    eq, _ = multiway.showdown_equity(
        ["Ah", "Ad"], ["As", "Ac", "2d", "7h", "9c"], opponents, "quads",
        safeguards.Budget(INF),
    )
    assert eq == 1.0


def test_equity_is_reproducible_and_bounded(loaded):
    _, multiway, safeguards, _ = parts(loaded)
    args = (["Qh", "Qd"], ["2c", "7s", "Jd"], 3, "same-seed")
    first = multiway.showdown_equity(*args, safeguards.Budget(INF))
    second = multiway.showdown_equity(*args, safeguards.Budget(INF))
    assert first == second and first[1] == multiway.MAX_DRAWS


def test_a_slow_clock_returns_no_estimate(loaded, monkeypatch):
    _, multiway, safeguards, _ = parts(loaded)
    ticks = itertools.count()
    monkeypatch.setattr(safeguards, "clock", lambda: 1.0 * next(ticks))
    eq, draws = multiway.showdown_equity(
        ["Qh", "Qd"], ["2c", "7s", "Jd"], 2, "slow", safeguards.Budget()
    )
    assert eq is None and draws == 0
