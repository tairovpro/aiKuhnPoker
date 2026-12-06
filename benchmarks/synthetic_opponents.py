"""Synthetic Hold'em opponents for benchmarks; not part of the submission.

The benchmark stages each profile as its own submission: this file is copied as
``agent.py`` with a ``PROFILE = "<name>"`` line appended, next to a generated
``metadata.json``. Every policy is simple and deterministic for a given
observation. It sees only its own hole cards and public information, and its
random choices come from a generator seeded with the profile, hand id, seat and
history length. Hand categories come from PokerKit (installed with the arena),
so these agents share no code with ours.

Profiles:

- ``station``: calls almost any bet, raises only very strong hands, never bluffs.
- ``bluffer``: bets and raises often with any two cards.
- ``tag``: tight-aggressive; raises a narrow range preflop, bets and raises made
  hands, folds weak hands to bets.
- ``maniac``: raises or moves all-in very often, preflop and after the flop.
- ``nit``: plays only premium hands; bets big when strong, otherwise check-folds.
"""

from __future__ import annotations

import random

from arena import Call, Check, Fold, RaiseTo
from pokerkit import StandardHighHand

PROFILE = "station"  # the benchmark appends a line that overrides this

RANKS = "23456789TJQKA"


def preflop_strength(cards):
    """Rough 0-1 preflop strength: pairs first, then high cards, suits, gaps."""
    high, low = sorted((RANKS.index(c[0]) for c in cards), reverse=True)
    if high == low:
        return 0.5 + 0.5 * high / 12  # 22 = 0.50, AA = 1.00
    score = 0.7 * (high + low) / 24 - 0.03 * min(high - low - 1, 4)
    if cards[0][1] == cards[1][1]:
        score += 0.08
    return max(0.0, min(0.95, score))


def board_category(board):
    """Category the board makes on its own (pairs only; 0 = high card)."""
    counts = sorted((board.count(r) for r in {c[0] for c in board}), reverse=True)
    counts += [0, 0]
    if counts[0] >= 4:
        return 7
    if counts[0] == 3:
        return 6 if counts[1] >= 2 else 3
    if counts[0] == 2:
        return 2 if counts[1] == 2 else 1
    return 0


def made_hand(hole, board):
    """(category 0-8, uses_hole): uses_hole means the hole cards improve on the
    board's own category."""
    hand = StandardHighHand.from_game("".join(hole), "".join(board))
    labels = list(type(hand.entry.label))
    category = labels.index(hand.entry.label)
    return category, category > board_category([c[0] for c in board])


def pick(legal, *types):
    for kind in types:
        for action in legal:
            if isinstance(action, kind):
                return action
    return None


def raise_to(o, legal, target):
    lo, hi = o.min_raise_to, o.max_raise_to
    if lo is None or hi is None or pick(legal, RaiseTo) is None:
        return None
    return RaiseTo(int(min(max(round(target), lo), hi)))


class SyntheticAgent:
    def __init__(self, profile):
        self.profile = profile

    def act(self, o, legal):
        try:
            action = self.decide(o, legal)
        except Exception:
            action = None
        return action or pick(legal, Check, Fold) or legal[0]

    def decide(self, o, legal):
        rng = random.Random(
            f"{self.profile}:{o.hand_id}:{o.seat}:{len(o.action_history)}"
        )
        draw = rng.random()
        to, pot, bb = o.amount_to_call, o.pot, o.big_blind
        passive = pick(legal, Check, Fold)
        call = pick(legal, Call, Check)
        pot_raise = o.current_bet + pot + to
        jam = o.max_raise_to

        if o.street == "preflop":
            s = preflop_strength(o.private_cards)
            opened = o.current_bet > bb
            return getattr(self, f"pre_{self.profile}")(
                o, legal, s, opened, draw, passive, call, jam
            )

        category, uses_hole = made_hand(o.private_cards, o.board_cards)
        strong = uses_hole and category >= 2  # two pair or better, using a hole card
        pair = uses_hole and category == 1
        top = max(RANKS.index(c[0]) for c in o.board_cards)
        hole = [RANKS.index(c[0]) for c in o.private_cards]
        overpair = hole[0] == hole[1] and hole[0] > top
        good_pair = pair and (overpair or top in hole)
        return getattr(self, f"post_{self.profile}")(
            o, legal, to, pot, draw, strong, pair, good_pair, passive, call,
            pot_raise, jam,
        )

    # ---- preflop ---------------------------------------------------------------
    def pre_station(self, o, legal, s, opened, draw, passive, call, jam):
        if s >= 0.9 and draw < 0.5:
            return raise_to(o, legal, 3 * max(o.current_bet, o.big_blind)) or call
        if o.amount_to_call > 30 * o.big_blind and s < 0.6:
            return passive
        return call

    def pre_bluffer(self, o, legal, s, opened, draw, passive, call, jam):
        if s >= 0.85 or (not opened and draw < 0.55) or (opened and draw < 0.2):
            return raise_to(o, legal, 3 * max(o.current_bet, o.big_blind)) or call
        if (not opened and draw < 0.8) or (
            opened and draw < 0.65 and o.amount_to_call <= 15 * o.big_blind
        ):
            return call
        return passive

    def pre_tag(self, o, legal, s, opened, draw, passive, call, jam):
        if not opened:
            if s >= 0.6:
                return raise_to(o, legal, 3 * o.big_blind) or call
            return passive
        if s >= 0.85:
            return raise_to(o, legal, 3 * o.current_bet) or call
        if s >= 0.7 and o.amount_to_call <= 10 * o.big_blind:
            return call
        return passive

    def pre_maniac(self, o, legal, s, opened, draw, passive, call, jam):
        if draw < 0.15 or s >= 0.9:
            return raise_to(o, legal, jam or 0) or call
        if draw < (0.75 if not opened else 0.45):
            return raise_to(o, legal, (5 if not opened else 3) * o.current_bet) or call
        if draw < 0.92:
            return call
        return passive

    def pre_nit(self, o, legal, s, opened, draw, passive, call, jam):
        ranks = sorted(RANKS.index(c[0]) for c in o.private_cards)
        pair = ranks[0] == ranks[1]
        ak = ranks == [11, 12]
        suited = o.private_cards[0][1] == o.private_cards[1][1]
        premium = (pair and ranks[0] >= 8) or ak  # TT+ or AK
        if not opened:
            return (raise_to(o, legal, 3 * o.big_blind) or call) if premium else passive
        if (pair and ranks[0] >= 10) or (ak and suited):  # QQ+ or AKs
            return raise_to(o, legal, 3 * o.current_bet) or call
        if premium and o.amount_to_call <= 12 * o.big_blind:
            return call
        return passive

    # ---- after the flop -----------------------------------------------------------
    def post_station(self, o, legal, to, pot, draw, strong, pair, good_pair,
                     passive, call, pot_raise, jam):
        if not to:
            if strong and draw < 0.6:
                return raise_to(o, legal, o.current_bet + 0.5 * pot) or passive
            return passive
        if strong and draw < 0.4:
            return raise_to(o, legal, pot_raise) or call
        if to <= pot or pair or strong:
            return call
        return passive

    def post_bluffer(self, o, legal, to, pot, draw, strong, pair, good_pair,
                     passive, call, pot_raise, jam):
        if not to:
            if strong or draw < 0.65:
                return raise_to(o, legal, o.current_bet + 0.75 * pot) or passive
            return passive
        if strong or draw < 0.25:
            return raise_to(o, legal, pot_raise) or call
        if draw < 0.6 and to <= pot:
            return call
        return passive

    def post_tag(self, o, legal, to, pot, draw, strong, pair, good_pair,
                 passive, call, pot_raise, jam):
        if not to:
            if strong:
                return raise_to(o, legal, o.current_bet + 0.75 * pot) or passive
            if good_pair and draw < 0.7:
                return raise_to(o, legal, o.current_bet + 0.5 * pot) or passive
            return passive
        if strong:
            return (raise_to(o, legal, pot_raise) if draw < 0.6 else None) or call
        if good_pair and to <= 0.6 * pot:
            return call
        return passive

    def post_maniac(self, o, legal, to, pot, draw, strong, pair, good_pair,
                    passive, call, pot_raise, jam):
        if strong:
            return raise_to(o, legal, jam or 0) or call
        if not to:
            if draw < 0.8:
                return raise_to(o, legal, o.current_bet + pot) or passive
            return passive
        if draw < 0.4:
            return raise_to(o, legal, pot_raise) or call
        if draw < 0.85:
            return call
        return passive

    def post_nit(self, o, legal, to, pot, draw, strong, pair, good_pair,
                 passive, call, pot_raise, jam):
        if strong:
            return raise_to(o, legal, pot_raise) or call
        if not to:
            if good_pair and draw < 0.5:
                return raise_to(o, legal, o.current_bet + 0.5 * pot) or passive
            return passive
        if good_pair and to <= 0.5 * pot:
            return call
        return passive


def create_agent():
    return SyntheticAgent(PROFILE)
