"""Call classification from public state (Mission 03A.1).

Each spot is built by the arena's own engine (HoldemHand), so the observation
is exactly what the agent sees. Unequal starting stacks are used where the
case cannot arise with the tournament's equal 200-chip stacks (partial calls,
side pots); the classification must still be right there.
"""

from arena import Call, Check, Fold, RaiseTo
from arena.games.holdem import HoldemHand
from conftest import decision, play


def classify(loaded, hand):
    module, _ = loaded
    o, _ = decision(hand)
    return o, module._MODULES["multiway"].classify_call(o)


def test_all_in_call_with_an_opponent_still_to_act_is_not_terminal(loaded):
    # Seat 2 shoves; we (small blind) can call all-in, the big blind acts after.
    hand = HoldemHand(["sb", "bb", "utg"], seed=1, hand_id="allin-pending")
    play(hand, RaiseTo(200))
    o, c = classify(loaded, hand)
    assert c.hero_all_in and not c.partial and c.cost == 199
    assert c.pending == ("bb",) and not c.round_closes
    assert not c.terminal  # the big blind can still call into our pot


def test_river_call_that_closes_the_betting_is_terminal(loaded):
    hand = HoldemHand([f"p{i}" for i in range(6)], seed=1194, hand_id="river")
    play(hand, Call(), Fold(), Fold(), Fold(), Call(), Check())  # preflop
    play(hand, Check(), Check(), Check())  # flop
    play(hand, Check(), RaiseTo(4), Fold(), Call())  # turn
    play(hand, Check(), RaiseTo(9))  # river: seat 1 bets 9 into 14
    o, c = classify(loaded, hand)
    assert (o.pot, o.amount_to_call) == (23, 9)
    assert c.terminal and c.round_closes and not c.hero_all_in
    assert (c.cost, c.eligible_pot) == (9, 32)


def test_river_call_with_a_player_behind_is_not_terminal(loaded):
    hand = HoldemHand([f"p{i}" for i in range(6)], seed=1194, hand_id="river3")
    play(hand, Call(), Fold(), Fold(), Fold(), Call(), Check())
    play(hand, Check(), Check(), Check())
    play(hand, Check(), RaiseTo(4), Call(), Call())  # three see the river
    play(hand, Check(), Check(), RaiseTo(9))  # seat 2 bets; seat 1 still acts
    _, c = classify(loaded, hand)
    assert c.pending == ("p1",) and not c.terminal


def test_every_opponent_all_in_is_terminal(loaded):
    hand = HoldemHand(["hero", "short"], seed=4, hand_id="opp-all-in",
                      starting_stacks=(200, 30))
    play(hand, RaiseTo(30))  # the short small blind moves all-in
    o, c = classify(loaded, hand)
    assert c.terminal and not c.hero_all_in and not c.partial
    assert c.eligible_pot == o.pot + c.cost == 60


def test_partial_all_in_call_counts_only_the_pot_we_can_win(loaded):
    # We hold 30 in the big blind; the small blind raises to 100.
    hand = HoldemHand(["hero", "big"], seed=4, hand_id="partial",
                      starting_stacks=(30, 200))
    play(hand, RaiseTo(100))
    o, c = classify(loaded, hand)
    assert c.partial and c.hero_all_in and c.cost == 28
    assert c.eligible_pot == 60  # 30 from each of us; their other 70 is not ours
    assert o.pot + c.cost == 130
    assert c.terminal  # all-in, and nobody else can act


def test_side_pots_we_cover_are_all_eligible(loaded):
    # Stacks 50 and 120 move all-in over our raise; we can cover both.
    hand = HoldemHand(["a", "b", "hero"], seed=6, hand_id="side-pots",
                      starting_stacks=(50, 120, 200))
    play(hand, RaiseTo(6), RaiseTo(50), RaiseTo(120))
    o, c = classify(loaded, hand)
    assert (c.cost, c.eligible_pot) == (114, 290)
    assert c.eligible_pot == o.pot + c.cost and c.terminal


def test_folded_chips_count_and_folded_players_do_not_compete(loaded):
    module, _ = loaded
    multiway = module._MODULES["multiway"]
    hand = HoldemHand(["p0", "p1", "p2", "hero"], seed=9, hand_id="dead-money")
    play(hand, RaiseTo(20), Call(), RaiseTo(200), Fold(), Fold())
    o, c = classify(loaded, hand)
    live = multiway.live_opponents(o)
    assert [p.player_id for p in live] == ["p0"]  # all-in opponent only
    assert c.eligible_pot == 200 + 2 + 20 + 200  # dead blind and dead raise
    assert c.terminal


def test_big_blind_option_keeps_a_limped_pot_open(loaded):
    hand = HoldemHand(["sb", "bb", "utg"], seed=2, hand_id="option")
    play(hand, Call())  # seat 2 limps; we complete from the small blind
    _, c = classify(loaded, hand)
    assert c.pending == ("bb",) and not c.terminal


def test_flop_call_that_closes_the_round_is_not_terminal(loaded):
    hand = HoldemHand(["hero", "villain"], seed=7, hand_id="flop-bet")
    play(hand, Call(), Check(), Check(), RaiseTo(4))  # villain bets the flop
    _, c = classify(loaded, hand)
    assert c.round_closes and not c.terminal
    assert c.reason == "later streets can still be bet"
