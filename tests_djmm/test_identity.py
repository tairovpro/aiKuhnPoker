"""Ring opponent statistics: stable player ids and the complete public history
of every finished hand (Mission 03A.2)."""

from arena import Call, Check, Fold, RaiseTo
from arena.games.holdem import HoldemHand
from arena.match.runner import run_match
from conftest import CallingAgent, decision, play

PLAYERS = [f"p{i}" for i in range(6)]


def finish(hand):
    """Check or call down to the end of the hand."""
    while not hand.finished:
        legal = hand.legal_actions(hand.current_player)
        hand.apply_action(
            hand.current_player, next(a for a in legal if isinstance(a, Check | Call))
        )
    return hand.result()


def observed_hand(ring, players, seed, hand_id, hero):
    hand = HoldemHand(players, seed=seed, hand_id=hand_id)
    ring.new_hand(hand.observe(players.index(hero)))
    return hand


def test_actions_after_our_fold_are_counted(loaded):
    _, team = loaded
    ring = team.ring
    hand = observed_hand(ring, PLAYERS, 3, "after-fold", hero="p2")
    play(hand, Fold(), Call(), RaiseTo(8), Call(), Fold(), Call(), Call())
    ring.hand_finished(finish(hand))
    # We (p2) folded first; p4's raise came after and is still counted.
    # [hands seen, raised preflop, entered preflop]; p0 only posted the blind.
    assert dict(ring.st) == {
        "p0": [1, 0, 0], "p1": [1, 0, 1], "p3": [1, 0, 1], "p4": [1, 1, 1],
        "p5": [1, 0, 1],
    }


def test_blinds_and_postflop_raises_are_not_preflop_raises(loaded):
    _, team = loaded
    ring = team.ring
    hand = observed_hand(ring, PLAYERS, 4, "limped", hero="p0")
    play(hand, Call(), Call(), Call(), Call(), Call(), Check())  # all limp
    play(hand, Check(), RaiseTo(6))  # flop: p1 bets
    ring.hand_finished(finish(hand))
    assert all(raised == 0 for _, raised, _ in ring.st.values())
    assert all(seen == 1 for seen, _, _ in ring.st.values())
    # the big blind's check is not a voluntary entry; the limps are
    assert ring.st["p1"][2] == 0 and ring.st["p2"][2] == 1


def test_each_hand_is_counted_once(loaded):
    _, team = loaded
    ring = team.ring
    hand = observed_hand(ring, PLAYERS, 5, "once", hero="p0")
    play(hand, RaiseTo(6), Fold(), Fold(), Fold(), Fold(), Fold())
    result = hand.result()
    ring.hand_finished(result)
    ring.hand_finished(result)  # a repeated callback must not count again
    assert ring.st["p2"] == [1, 1, 1]


def test_statistics_follow_a_player_across_seats(loaded):
    _, team = loaded
    ring = team.ring
    hand = observed_hand(ring, PLAYERS, 6, "first", hero="p0")
    play(hand, RaiseTo(6), Fold(), Fold(), Fold(), Fold(), Fold())  # p2 raises
    ring.hand_finished(hand.result())
    moved = PLAYERS[-1:] + PLAYERS[:-1]  # everyone one seat on; p2 in seat 3
    hand = observed_hand(ring, moved, 7, "second", hero="p0")
    play(hand, RaiseTo(6), Fold(), Fold(), Fold(), Fold(), Fold())  # p1 raises
    ring.hand_finished(hand.result())
    assert ring.st["p2"] == [2, 1, 1] and ring.st["p1"] == [2, 1, 1]
    assert ring.st["p5"] == [2, 0, 0]


def test_raiser_history_is_looked_up_by_player_id(loaded, monkeypatch):
    _, team = loaded
    ring = team.ring
    hand = HoldemHand(PLAYERS, seed=8, hand_id="lookup")
    play(hand, RaiseTo(6), Fold(), Fold(), Fold())
    o, legal = decision(hand)  # hero p0 faces p2's raise
    asked = []
    original = ring.pfr

    def spy(player_id):
        asked.append(player_id)
        return original(player_id)

    monkeypatch.setattr(ring, "pfr", spy)
    ring.new_hand(o)
    ring.pre(o, legal)
    assert asked and set(asked) == {"p2"}


class Raiser(CallingAgent):
    def act(self, observation, legal_actions):
        if observation.street == "preflop":
            for action in legal_actions:
                if isinstance(action, RaiseTo):
                    return action
        return super().act(observation, legal_actions)


def test_a_real_match_counts_every_hand_of_every_opponent(loaded):
    _, team = loaded
    opponents = {"raiser": Raiser(), **{f"c{i}": CallingAgent() for i in range(4)}}
    run_match({"hero": team, **opponents}, game="holdem", hands=40, seed=3,
              action_timeout_seconds=0.5)
    stats = dict(team.ring.st)
    assert set(stats) == set(opponents)
    assert all(seen == 40 for seen, _, _ in stats.values())  # complete counting
    assert stats["raiser"][1] == 40  # it raises preflop in every hand
    assert all(stats[c][1] == 0 for c in opponents if c != "raiser")
