"""Opponent ranges in the equity simulation (Mission 04, RANGE_MODEL)."""

from itertools import combinations

from arena import Call, Check, Fold, RaiseTo
from arena.games.holdem import HoldemHand
from conftest import decision, is_legal, play


def modules(loaded):
    module, team = loaded
    return module._MODULES["multiway"], module._MODULES["6to9table"], module, team


def mechanism(monkeypatch, ring_mod):
    """Pin the range parameters these mechanism tests were written for
    (P4-001: priors 0.40 / 0.17, no loose cutoffs), whatever the defaults."""
    for name, value in (
        ("VPIP_PRIOR", 0.40),
        ("PFR_PRIOR", 0.17),
        ("LOOSE_CUTOFF", None),
        ("LOOSE_VPIP", None),
    ):
        monkeypatch.setattr(ring_mod, name, value)


class Budget:  # never expires
    fired = False

    def expired(self):
        return False


def test_range_hands_are_the_best_share_and_skip_known_cards(loaded):
    mw, *_ = modules(loaded)
    top = mw.range_hands(0.05)
    assert len(top) == round(0.05 * 1326)
    pairs = {tuple(sorted(h)) for h in top}
    for rank in "AKQ":  # every combination of AA, KK and QQ is in the top 5%
        assert all(
            tuple(sorted(h)) in pairs
            for h in combinations([rank + s for s in "cdhs"], 2)
        )
    blocked = mw.range_hands(0.05, known={"As"})
    assert blocked and all("As" not in h for h in blocked)
    assert len(blocked) < len(top)


def test_full_width_is_exactly_the_uniform_estimate(loaded):
    mw, *_ = modules(loaded)
    args = (["9c", "9d"], ["2h", "7s", "Jd"], 2, "seed", Budget())
    assert mw.showdown_equity(*args) == mw.showdown_equity(*args, widths=[1.0, 1.0])


def test_a_tight_range_lowers_a_middle_pair(loaded):
    mw, *_ = modules(loaded)
    hole, board = ["9c", "9d"], ["2h", "7s", "Jd"]
    uniform, _ = mw.showdown_equity(hole, board, 1, "s", Budget())
    tight, _ = mw.showdown_equity(hole, board, 1, "s", Budget(), widths=[0.05])
    assert uniform > 0.6 and tight < uniform - 0.25


def test_river_against_a_range_is_exact(loaded):
    mw, *_ = modules(loaded)
    cards = __import__("cards")
    hole, board = ["2c", "2d"], ["Ah", "Kh", "Qd", "7s", "3c"]
    eq, n = mw.showdown_equity(hole, board, 1, "s", Budget(), widths=[0.10])
    hands = mw.range_hands(0.10, known=set(hole + board))
    mine = cards.evaluate(hole + board)
    expect = sum(
        mw.pot_share(mine, (cards.evaluate(list(h) + board),)) for h in hands
    ) / len(hands)
    assert n == len(hands) and abs(eq - expect) < 1e-12


def test_widths_follow_each_players_preflop_action(loaded, monkeypatch):
    _, ring_mod, _, team = modules(loaded)
    mechanism(monkeypatch, ring_mod)
    ring = team.ring
    players = [f"p{i}" for i in range(6)]  # p5 is the button, p0 SB, p1 BB
    hand = HoldemHand(players, seed=31, hand_id="widths")
    ring.new_hand(hand.observe(5))
    # p2 raises, p3 calls, p4 folds, p5 (us) calls, p0 folds, p1 calls
    play(hand, RaiseTo(6), Call(), Fold(), Call(), Fold(), Call())
    play(hand, Check(), Check(), Check())  # flop: p1, p2, p3 check to us
    o, _ = decision(hand)
    assert o.player_id == "p5" and o.street == "flop"
    widths = dict(zip(["p1", "p2", "p3"], ring.widths(o), strict=True))
    pfr = ring_mod.PFR_PRIOR  # no history yet: the priors
    vpip = ring_mod.VPIP_PRIOR
    assert widths == {"p1": vpip, "p2": pfr, "p3": vpip}


def test_a_big_blind_check_keeps_a_random_hand(loaded, monkeypatch):
    _, ring_mod, _, team = modules(loaded)
    mechanism(monkeypatch, ring_mod)
    ring = team.ring
    players = [f"p{i}" for i in range(6)]
    hand = HoldemHand(players, seed=32, hand_id="bb-check")
    ring.new_hand(hand.observe(5))
    # p2..p5 limp, p0 completes, p1 (big blind) checks its option
    play(hand, Call(), Call(), Call(), Call(), Call(), Check())
    play(hand, Check(), Check(), Check(), Check(), Check())  # to us on the flop
    o, _ = decision(hand)
    assert o.player_id == "p5"
    widths = dict(
        zip(
            [p.player_id for p in o.players if p.seat != o.seat],
            ring.widths(o),
            strict=True,
        )
    )
    assert widths["p1"] == 1.0 and widths["p0"] < 1.0 and widths["p2"] < 1.0


def test_range_model_acts_legally_and_in_time(loaded, monkeypatch):
    _, ring_mod, _, team = modules(loaded)
    monkeypatch.setattr(ring_mod, "RANGE_MODEL", True)
    players = [f"p{i}" for i in range(9)]
    for seed in range(40, 52):
        hand = HoldemHand(players, seed=seed, hand_id=f"legal-{seed}")
        team.new_hand(hand.observe(0))
        while not hand.finished:
            seat = hand.current_player
            o, legal = hand.observe(seat), hand.legal_actions(seat)
            if o.player_id == "p0":
                action = team.act(o, legal)
            else:
                action = next(a for a in legal if isinstance(a, Check | Call))
            assert is_legal(hand, action)
            hand.apply_action(seat, action)
        team.hand_finished(hand.result())


def test_raise_defence_switch(loaded, monkeypatch):
    """DEFEND_FACTOR 0 (H2) folds AJo to an early 3bb raise; with the switch on
    the hand is inside 0.8 x the raiser's PFR (prior 0.17) and is called."""
    _, ring_mod, _, team = modules(loaded)
    ring = team.ring
    players = [f"p{i}" for i in range(6)]  # p2 UTG raises, p3 (us) to act
    hand = HoldemHand(players, seed=33, hand_id="defend")
    play(hand, RaiseTo(6))
    o, legal = decision(hand)
    assert o.player_id == "p3"
    monkeypatch.setattr(ring_mod, "hc", lambda cards: "AJo")
    ring.new_hand(o)
    assert isinstance(ring.pre(o, legal), Fold)
    monkeypatch.setattr(ring_mod, "DEFEND_FACTOR", 0.8)
    assert isinstance(ring.pre(o, legal), Call)
    monkeypatch.setattr(ring_mod, "DEFEND_MAX_BB", 2.5)  # a 3bb raise is too big
    assert isinstance(ring.pre(o, legal), Fold)


def test_facing_only_keeps_uniform_equity_for_bets(loaded, monkeypatch):
    _, ring_mod, _, team = modules(loaded)
    ring = team.ring
    calls = []

    def spy(*args, **kwargs):
        calls.append(kwargs.get("widths"))
        return 0.5, 0

    monkeypatch.setattr(ring_mod, "showdown_equity", spy)
    monkeypatch.setattr(ring_mod, "RANGE_MODEL", True)
    monkeypatch.setattr(ring_mod, "RANGE_FACING_ONLY", True)
    players = [f"p{i}" for i in range(6)]
    hand = HoldemHand(players, seed=31, hand_id="facing-only")
    ring.new_hand(hand.observe(5))
    play(hand, RaiseTo(6), Call(), Fold(), Call(), Fold(), Call())
    play(hand, Check(), Check(), Check())
    o, legal = decision(hand)  # nobody has bet: uniform equity
    ring.post(o, legal)
    play(hand, Check())
    play(hand, RaiseTo(10), Fold(), Fold())  # turn: p1 bets, p2 and p3 fold
    o, legal = decision(hand)  # we face a bet: narrowed ranges
    assert o.amount_to_call > 0
    ring.post(o, legal)
    assert calls[0] is None and calls[1] is not None


def test_loose_cutoff_keeps_frequent_raisers_random(loaded, monkeypatch):
    _, ring_mod, _, team = modules(loaded)
    mechanism(monkeypatch, ring_mod)
    ring = team.ring
    players = [f"p{i}" for i in range(6)]
    hand = HoldemHand(players, seed=31, hand_id="loose")
    ring.new_hand(hand.observe(5))
    play(hand, RaiseTo(6), Call(), Fold(), Call(), Fold(), Call())
    play(hand, Check(), Check(), Check())
    o, _ = decision(hand)
    ring.st["p2"] = [40, 30, 32]  # p2 raised 30 of 40 hands
    narrowed = dict(zip(["p1", "p2", "p3"], ring.widths(o), strict=True))
    assert narrowed["p2"] < 0.7
    monkeypatch.setattr(ring_mod, "LOOSE_CUTOFF", 0.5)
    widths = dict(zip(["p1", "p2", "p3"], ring.widths(o), strict=True))
    assert widths["p2"] == 1.0 and widths["p1"] == narrowed["p1"]


def test_separate_cutoff_for_callers(loaded, monkeypatch):
    _, ring_mod, _, team = modules(loaded)
    mechanism(monkeypatch, ring_mod)
    ring = team.ring
    players = [f"p{i}" for i in range(6)]
    hand = HoldemHand(players, seed=31, hand_id="loose-callers")
    ring.new_hand(hand.observe(5))
    play(hand, RaiseTo(6), Call(), Fold(), Call(), Fold(), Call())
    play(hand, Check(), Check(), Check())
    o, _ = decision(hand)
    ring.st["p2"] = [40, 20, 22]  # raiser: PFR about 0.4
    ring.st["p3"] = [40, 2, 22]  # caller: VPIP about 0.5
    monkeypatch.setattr(ring_mod, "LOOSE_CUTOFF", 0.35)
    monkeypatch.setattr(ring_mod, "LOOSE_VPIP", 0.7)
    widths = dict(zip(["p1", "p2", "p3"], ring.widths(o), strict=True))
    assert widths["p2"] == 1.0  # frequent raiser: random
    assert widths["p3"] < 0.6  # caller below 0.7 VPIP: still narrowed


def test_default_ranges_start_near_random(loaded):
    """P4-002 defaults: with no history a preflop caller keeps a random hand
    (VPIP prior 0.70 reaches the 0.70 caller cutoff) and a raiser is narrowed
    to the PFR prior 0.30 (below the 0.35 raiser cutoff); a caller observed
    to be tight is narrowed."""
    _, ring_mod, _, team = modules(loaded)
    ring = team.ring
    players = [f"p{i}" for i in range(6)]
    hand = HoldemHand(players, seed=31, hand_id="defaults")
    ring.new_hand(hand.observe(5))
    play(hand, RaiseTo(6), Call(), Fold(), Call(), Fold(), Call())
    play(hand, Check(), Check(), Check())
    o, _ = decision(hand)
    widths = dict(zip(["p1", "p2", "p3"], ring.widths(o), strict=True))
    assert widths == {"p1": 1.0, "p2": ring_mod.PFR_PRIOR, "p3": 1.0}
    ring.st["p3"] = [60, 3, 12]  # entered 12 of 60 hands
    widths = dict(zip(["p1", "p2", "p3"], ring.widths(o), strict=True))
    assert widths["p3"] == (12 + 0.70 * 20) / (60 + 20)
