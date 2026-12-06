"""Regression tests for Phase 2C: ring opponent statistics keyed by player id."""

from arena import Call, Fold, RaiseTo
from arena.games.holdem import HoldemHand
from arena.match.runner import run_match
from conftest import CallingAgent, decision, play

PLAYERS = [f"p{i}" for i in range(6)]


def three_bet_pot(players, seed=8):
    """Seat 2 raises, seats 3-5 fold, seat 0 (hero) decides; then hero
    3-bets, seat 1 folds, seat 2 4-bets and hero decides again."""
    hand = HoldemHand(players, seed=seed, hand_id=f"id-{seed}")
    play(hand, RaiseTo(6), Fold(), Fold(), Fold())
    first = decision(hand)
    play(hand, RaiseTo(20), Fold(), RaiseTo(50))
    second = decision(hand)
    return first, second


def test_stats_are_keyed_by_player_and_counted_once_per_hand(loaded):
    _, team = loaded
    ring = team.ring
    (o1, l1), (o2, l2) = three_bet_pot(PLAYERS)
    ring.new_hand(o1)
    ring.pre(o1, l1)
    ring.pre(o2, l2)  # same hand, two more public actions
    assert dict(ring.st) == {
        "p1": [1, 0],  # seen once (it folded after our first decision)
        "p2": [1, 1],  # raised twice in the hand, counted once
        "p3": [1, 0],
        "p4": [1, 0],
        "p5": [1, 0],
    }


def test_stats_follow_a_player_across_seats(loaded):
    _, team = loaded
    ring = team.ring
    (o1, l1), _ = three_bet_pot(PLAYERS)  # hero p0 in seat 0, p2 raises
    ring.new_hand(o1)
    ring.pre(o1, l1)
    # Next hand everyone moves one seat: hero p0 is the big blind (seat 1),
    # p1 raises from seat 2 and p2 (now seat 3) folds.
    hand = HoldemHand(PLAYERS[-1:] + PLAYERS[:-1], seed=9, hand_id="moved")
    play(hand, RaiseTo(6), Fold(), Fold(), Fold(), Fold())
    o2, l2 = decision(hand)
    assert (o2.player_id, o2.seat) == ("p0", 1)
    ring.new_hand(o2)
    ring.pre(o2, l2)
    assert ring.st["p2"] == [2, 1]  # one raise in two hands, from two seats
    assert ring.st["p1"] == [1, 1]
    assert ring.st["p5"] == [2, 0]


def test_raiser_history_is_looked_up_by_player_id(loaded, monkeypatch):
    _, team = loaded
    ring = team.ring
    (o1, l1), _ = three_bet_pot(PLAYERS)
    asked = []
    original = ring.pfr

    def spy(player_id):
        asked.append(player_id)
        return original(player_id)

    monkeypatch.setattr(ring, "pfr", spy)
    ring.new_hand(o1)
    ring.pre(o1, l1)
    assert asked and set(asked) == {"p2"}


class Raiser(CallingAgent):
    def act(self, observation, legal_actions):
        if observation.street == "preflop":
            for action in legal_actions:
                if isinstance(action, RaiseTo):
                    return action
        return super().act(observation, legal_actions)


def test_a_real_match_leaves_no_seat_keys(loaded):
    _, team = loaded
    agents = {"hero": team, "raiser": Raiser(), **{f"c{i}": CallingAgent()
                                                   for i in range(4)}}
    run_match(agents, game="holdem", hands=40, seed=3, action_timeout_seconds=0.5)
    stats = dict(team.ring.st)
    assert stats and set(stats) <= set(agents) - {"hero"}
    assert all(0 <= raised <= seen <= 40 for seen, raised in stats.values())
    seen, raised = stats["raiser"]
    assert raised >= 0.8 * seen > 0


def test_check_and_call_actions_do_not_count_as_raises(loaded):
    _, team = loaded
    ring = team.ring
    hand = HoldemHand(PLAYERS, seed=12, hand_id="limps")
    play(hand, Call(), Call(), Call(), Call())  # seats 2-5 limp
    o, legal = decision(hand)  # hero, small blind
    ring.new_hand(o)
    ring.pre(o, legal)
    assert set(ring.st) == {"p2", "p3", "p4", "p5"}
    assert all(raised == 0 for _, raised in ring.st.values())
